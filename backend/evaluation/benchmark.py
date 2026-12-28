"""Benchmark tách riêng retrieval và generation của pipeline RAG (chất lượng + độ trễ).

``evaluation.answers`` chấm retrieval và câu trả lời trong cùng một lượt nên câu trả lời sai không
cho biết lỗi nằm ở truy xuất hay ở LLM. Script này đo hai giai đoạn độc lập:

``retrieval``
    Chạy đúng ``RagChain.iter_retrieve_context`` như ``/chat`` (guardrail, sửa câu, rewrite,
    multi-query, hybrid, rerank, gate căn cứ) nhưng **không gọi LLM sinh câu trả lời**.
    Đo độ trễ từng bước (p50/p95), hit@k/MRR/coverage/all_groups theo nhóm bằng chứng, tỉ lệ
    gate cho qua với câu có đáp án và chặn với câu không có đáp án. Không cache embedding
    (khác ``evaluation.retrieval``) để độ trễ là độ trễ thật. Báo cáo lưu nguyên các context đã
    chọn để giai đoạn generation phát lại.

``generation``
    Gọi LLM trên **context cố định** nên kết quả không phụ thuộc retrieval:

    - ``--contexts <báo cáo retrieval>.json``: phát lại đúng context đã truy xuất — so sánh
      LLM/prompt/reasoning effort trên cùng đầu vào, đo LLM có từ chối khi context không đủ.
    - ``--contexts oracle``: context vàng lấy từ index theo nhóm bằng chứng của từng câu
      (mỗi nhóm một chunk đầu tiên thỏa, gộp về chunk cha như retrieval). Đo trần chất lượng
      generation khi retrieval hoàn hảo; chỉ chạy câu có đáp án.

    Đo TTFT/tổng thời gian, tỉ lệ trả lời, độ phủ slot từ khóa trong câu trả lời, citation
    hợp lệ, câu bị QT1 thay (không còn citation hợp lệ) và tỉ lệ từ chối đúng với câu không
    có đáp án.

``score``
    Chấm chuẩn Ragas (LLM judge, cùng metric/prompt với ``evaluation.ragas_eval``) cho một báo cáo
    đã chạy, không cần pipeline: báo cáo retrieval → ``context_precision``, ``context_recall``;
    báo cáo generation → ``faithfulness``, ``answer_relevancy``, ``answer_correctness``. Chỉ chấm
    câu có đáp án (Ragas cần ``reference`` = ``ground_truth``). Tách thành lệnh riêng để thời gian
    judge không lẫn vào độ trễ và để chấm ở máy có cài ragas (container backend không cài);
    ``--ragas`` chấm luôn sau khi đo.

Hai giai đoạn đo nạp cấu hình admin đã lưu và mô hình nhúng đã chọn như backend lúc khởi động;
``--set KEY=VALUE`` ghi đè settings chỉ cho phiên đo (ví dụ đổi ``llm_model``).

Ví dụ::

    python -m evaluation.benchmark retrieval --split test
    python -m evaluation.benchmark generation --contexts evaluation/reports/retrieval_<ts>.json
    python -m evaluation.benchmark generation --contexts oracle --set llm_model=gpt-4.1-mini
    python -m evaluation.benchmark score evaluation/reports/retrieval_<ts>.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean
from typing import Any

from evaluation.dataset import (
    SPLITS,
    UNKNOWN,
    EvalCase,
    all_groups_rank,
    coverage_by_k,
    first_hit,
    group_ranks,
    load_cases,
    slot_coverage,
)
from evaluation.paths import DEFAULT_BENCHMARK_DATASET as DEFAULT_DATASET
from evaluation.paths import DEFAULT_REPORTS_DIR as DEFAULT_OUTPUT_DIR
from evaluation.run_info import (
    dataset_sha256,
    git_info,
    llm_snapshot,
    snapshot_config,
    snapshot_corpus,
)

SCHEMA_VERSION = 1
RETRIEVAL_STEPS = (
    "guardrail",
    "query_rewrite",
    "query_decomposition",
    "multi_query",
    "retrieve",
    "rerank",
)
# Trường context cần để dựng lại prompt + citation khi phát lại (không lưu điểm debug).
REPLAY_FIELDS = (
    "chunk_id",
    "document_id",
    "parent_id",
    "source",
    "source_name",
    "heading",
    "section_path",
    "chunk_index",
    "text",
    "evidence_text",
    "score",
    "legal_article",
    "legal_clauses",
    "legal_points",
    # Dòng "Văn bản/Ngày ban hành/Đối tượng áp dụng" của prompt (QT4): thiếu thì LLM vẫn bị yêu
    # cầu nêu đối tượng áp dụng mà không có dữ liệu, nên tự bịa câu "áp dụng cho mọi sinh viên".
    "document_title",
    "issued_date",
    "audiences",
)
CITATION_RE = re.compile(r"\[(\d+)\]")
# Metric Ragas của từng giai đoạn; định nghĩa và prompt dùng chung với evaluation.ragas_eval.
RAGAS_METRICS = {
    "retrieval": ("context_precision", "context_recall"),
    "generation": ("faithfulness", "answer_relevancy", "answer_correctness"),
}


# ---------------------------------------------------------------------------
# Thống kê thuần (không cần DB/mạng)
# ---------------------------------------------------------------------------


def percentile(values: list[float], q: float) -> float | None:
    """Phân vị nội suy tuyến tính, ``q`` trong [0, 1]; None nếu rỗng."""

    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower, upper = math.floor(position), math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def latency_stats(values: list[float | None]) -> dict:
    """mean/p50/p95/max (ms) trên các giá trị đo được; bỏ None."""

    measured = [float(value) for value in values if value is not None]
    if not measured:
        return {"n": 0, "mean": None, "p50": None, "p95": None, "max": None}
    return {
        "n": len(measured),
        "mean": round(fmean(measured), 1),
        "p50": round(percentile(measured, 0.5), 1),
        "p95": round(percentile(measured, 0.95), 1),
        "max": round(max(measured), 1),
    }


def rate(flags: list[bool]) -> float | None:
    return round(sum(flags) / len(flags), 6) if flags else None


def mean_or_none(values: list[float]) -> float | None:
    return round(fmean(values), 6) if values else None


def metric_ks(top_k: int) -> tuple[int, ...]:
    return tuple(sorted({k for k in (1, 3, 5, 10) if k < top_k} | {top_k}))


def summarize_retrieval(records: list[dict], top_k: int) -> dict:
    """Độ trễ từng bước + chất lượng truy xuất + hành vi gate trên các bản ghi retrieval."""

    ks = metric_ks(top_k)
    latency = {"total": latency_stats([item["latency_ms"]["total"] for item in records])}
    for step in RETRIEVAL_STEPS:
        latency[step] = latency_stats([item["latency_ms"].get(step) for item in records])

    scored = [item for item in records if item.get("evidence_groups")]
    quality: dict[str, Any] = {"cases": len(scored)}
    for k in ks:
        quality[f"hit@{k}"] = rate([item["first_hit_rank"] is not None and item["first_hit_rank"] <= k for item in scored])
    quality["mrr"] = mean_or_none([1.0 / item["first_hit_rank"] if item["first_hit_rank"] else 0.0 for item in scored])
    quality[f"coverage@{top_k}"] = mean_or_none([item["coverage"][f"coverage@{top_k}"] for item in scored])
    quality[f"all_groups@{top_k}"] = rate([item["all_groups_rank"] is not None for item in scored])
    # Đồ thị quy chế thêm đoạn sau top_k: coverage@top_k không thấy các đoạn đó, coverage_all thì có.
    quality["coverage_all"] = mean_or_none([item["coverage"].get("coverage_all", item["coverage"][f"coverage@{top_k}"]) for item in scored])
    quality["mean_contexts"] = mean_or_none([float(len(item.get("contexts") or [])) for item in scored])

    answerable = [item for item in records if item["answerable"]]
    unanswerable = [item for item in records if not item["answerable"]]
    gate = {
        # Câu có đáp án được gate cho qua (sẽ gọi LLM) / câu không có đáp án bị chặn trước LLM.
        "answerable_pass_rate": rate([item["strong_context"] for item in answerable]),
        "unanswerable_block_rate": rate([not item["strong_context"] for item in unanswerable]),
        "guardrail_blocked": sum(not item["guardrail_allowed"] for item in records),
        # Gate cho qua nhưng top-k không phủ đủ bằng chứng: LLM sẽ nhận context thiếu.
        "passed_without_all_evidence": sum(
            item["strong_context"] and item["all_groups_rank"] is None for item in scored
        ),
    }
    return {
        "cases": len(records),
        "answerable": len(answerable),
        "unanswerable": len(unanswerable),
        "errors": sum(item.get("error") is not None for item in records),
        "latency_ms": latency,
        "quality": quality,
        "gate": gate,
        "decomposition": {
            # Số câu bộ phân rã tách được thành >= 2 ý (bỏ qua multi-query cho các câu đó).
            "cases": sum(bool(item.get("query_decomposed")) for item in records),
            # Số truy vấn con trung bình, chỉ tính các câu được tách.
            "mean_sub_queries": mean_or_none(
                [float(len(item.get("sub_queries") or [])) for item in records if item.get("query_decomposed")]
            ),
        },
        "by_query_type": {
            query_type: {
                "cases": len(items),
                f"hit@{top_k}": rate([item["first_hit_rank"] is not None for item in items]),
                f"all_groups@{top_k}": rate([item["all_groups_rank"] is not None for item in items]),
            }
            for query_type, items in sorted(_bucket(scored, "query_type").items())
        },
    }


def summarize_generation(records: list[dict]) -> dict:
    """Độ trễ + chất lượng câu trả lời, tách câu có đáp án / không có đáp án."""

    done = [item for item in records if item.get("error") is None]
    answerable = [item for item in done if item["answerable"]]
    unanswerable = [item for item in done if not item["answerable"]]
    return {
        "cases": len(records),
        "errors": len(records) - len(done),
        "latency_ms": {
            "ttft": latency_stats([item["latency_ms"].get("ttft") for item in done]),
            "total": latency_stats([item["latency_ms"]["total"] for item in done]),
        },
        "answer_chars": latency_stats([len(item["answer"]) for item in done]),
        "answerable": {
            "cases": len(answerable),
            # answered = có citation hợp lệ, không phải câu từ chối (đúng answer_status của /chat).
            "answered_rate": rate([item["answer_status"] == "answered" for item in answerable]),
            "refusal_rate": rate([item["refusal"] for item in answerable]),
            "replaced_rate": rate([item["replaced"] for item in answerable]),
            "slot_coverage": mean_or_none([item["slot_coverage"] for item in answerable if item["slot_coverage"] is not None]),
            "full_slot_rate": rate([item["slot_coverage"] == 1.0 for item in answerable if item["slot_coverage"] is not None]),
            "citation_valid_rate": rate([item["citation_valid"] for item in answerable if not item["refusal"]]),
        },
        "unanswerable": {
            "cases": len(unanswerable),
            "correct_refusal_rate": rate([item["refusal"] or item["replaced"] for item in unanswerable]),
        },
        "by_query_type": {
            query_type: {
                "cases": len(items),
                "answered_rate": rate([item["answer_status"] == "answered" for item in items]),
                "slot_coverage": mean_or_none([item["slot_coverage"] for item in items if item["slot_coverage"] is not None]),
            }
            for query_type, items in sorted(_bucket(answerable, "query_type").items())
        },
    }


def _bucket(items: list[dict], key: str) -> dict[str, list[dict]]:
    buckets: dict[str, list[dict]] = {}
    for item in items:
        buckets.setdefault(str(item.get(key) or UNKNOWN), []).append(item)
    return buckets


def replay_context(context: dict) -> dict:
    """Bản rút gọn JSON-safe của context đủ để dựng lại prompt và citation."""

    snapshot = {field: context[field] for field in REPLAY_FIELDS if context.get(field) is not None}
    if "score" in snapshot:
        snapshot["score"] = round(float(snapshot["score"]), 6)
    return snapshot


def cited_ids(answer: str) -> set[int]:
    return {int(value) for value in CITATION_RE.findall(answer)}


def ragas_context_text(context: dict, show_audience: bool = True) -> str:
    """Nội dung đoạn kèm các dòng văn bản/ngày ban hành/đối tượng áp dụng như khối ngữ cảnh của prompt.

    Judge phải thấy đúng những gì LLM thấy: câu trả lời nêu đối tượng áp dụng lấy từ dòng
    "Đối tượng áp dụng" sẽ bị tính là bịa nếu judge chỉ nhận ``text``. Context của báo cáo cũ
    không có các trường này thì chỉ còn ``text`` như trước.
    """

    from app.generation.prompts import _audience_line

    text = str(context["text"])
    if not show_audience:
        return text
    lines = []
    if context.get("document_title"):
        lines.append(f"Văn bản: {context['document_title']}")
    if context.get("issued_date"):
        lines.append(f"Ngày ban hành: {context['issued_date']}")
    audience = _audience_line(context)
    if audience is not None:
        lines.append(f"Đối tượng áp dụng: {audience}")
    if not lines:
        return text
    return "\n".join([*lines, f"Nội dung: {text}"])


def ragas_sample(record: dict, stage: str, show_audience: bool = True) -> dict | None:
    """Trường SingleTurnSample của một bản ghi; None nếu Ragas không chấm được.

    Metric Ragas của cả hai giai đoạn cần ``reference`` nên chỉ chấm câu có đáp án có
    ``ground_truth``; câu không có context (bị guardrail chặn) hoặc lỗi cũng bị bỏ.
    ``show_audience`` theo ``AUDIENCE_CONTEXT_ENABLED`` của lần chạy (prompt có các dòng đó không).
    """

    if not record.get("answerable") or record.get("error") or not record.get("ground_truth"):
        return None
    contexts = [
        ragas_context_text(context, show_audience)
        for context in record.get("contexts") or []
        if context.get("text")
    ]
    if not contexts:
        return None
    response = str(record.get("answer") or "")
    if stage == "generation" and not response:
        return None
    return {
        "id": record["id"],
        "user_input": record["question"],
        "reference": record["ground_truth"],
        "retrieved_contexts": contexts,
        "response": response,
    }


def summarize_ragas(records: list[dict], names: tuple[str, ...]) -> dict:
    """Trung bình từng metric Ragas trên các câu đã chấm (bỏ điểm lỗi), tổng và theo loại câu hỏi."""

    scored = [item for item in records if "ragas" in item]

    def means(items: list[dict]) -> dict:
        return {
            name: mean_or_none([item["ragas"][name] for item in items if item["ragas"].get(name) is not None])
            for name in names
        }

    return {
        "cases": len(scored),
        "errors": sum(bool(item.get("ragas_errors")) for item in scored),
        **means(scored),
        "by_query_type": {
            query_type: {"cases": len(items), **means(items)}
            for query_type, items in sorted(_bucket(scored, "query_type").items())
        },
    }


# ---------------------------------------------------------------------------
# Hạ tầng: dataset, cấu hình, báo cáo
# ---------------------------------------------------------------------------


def select_cases(path: Path, split: str | None, limit: int | None) -> tuple[list[EvalCase], dict]:
    dataset = load_cases(path)
    cases = [case for case in dataset.cases if not split or case.split == split]
    if limit:
        cases = cases[:limit]
    if not cases:
        raise SystemExit(f"{path} không có câu nào" + (f" thuộc split {split!r}" if split else ""))
    info = {
        "path": str(path),
        "name": dataset.name,
        "sha256": dataset_sha256(path),
        "split": split,
        "cases": len(cases),
    }
    return cases, info


def load_runtime_like_backend(*, embedding: bool) -> None:
    """Áp cấu hình admin đã lưu (+ mô hình nhúng đã chọn) như lifespan của backend."""

    from app.core.config_store import load_persisted_config

    load_persisted_config()
    if embedding:
        from app.core.model_profiles import load_selected_embedding_at_startup
        from app.embeddings import embedding_runtime

        load_selected_embedding_at_startup()
        embedding_runtime.warm_up()


def report_header(stage: str, dataset_info: dict, overrides: dict) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "stage": stage,
        "created_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "git": git_info(),
        "dataset": dataset_info,
        "corpus": snapshot_corpus(),
        "config": snapshot_config(),
        "overrides": overrides,
    }


def progress(index: int, total: int, case_id: str) -> None:
    print(f"\r[{index}/{total}] {case_id[:40]:<40}", end="", file=sys.stderr, flush=True)


def default_output(stage: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return DEFAULT_OUTPUT_DIR / f"{stage}_{stamp}.json"


def write_report(report: dict, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(json.dumps(report, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")


# ---------------------------------------------------------------------------
# Giai đoạn retrieval
# ---------------------------------------------------------------------------


def retrieve_case(chain: Any, case: EvalCase, top_k: int) -> dict:
    """Một lượt ``iter_retrieve_context``: thời gian từng bước, context và chấm bằng chứng."""

    latency: dict[str, float] = {}
    started = time.perf_counter()
    result: dict | None = None
    for event in chain.iter_retrieve_context(case.query, top_k=top_k):
        if "result" in event:
            result = event["result"]
        elif "step" in event:
            latency[event["step"]] = float(event["elapsed_ms"])
    latency["total"] = round((time.perf_counter() - started) * 1000, 1)
    assert result is not None  # iter_retrieve_context luôn kết thúc bằng event result

    contexts = result["contexts"]
    ranks = group_ranks(contexts, case.evidence) if case.evidence else []
    rank, matched = first_hit(ranks)
    debug = result.get("retrieval_debug") or {}
    return {
        "latency_ms": latency,
        "guardrail_allowed": result["guardrail_allowed"],
        "strong_context": result["strong_context"],
        "confidence_reason": (debug.get("confidence") or {}).get("reason"),
        "rewritten_query": result.get("rewritten_query") or "",
        "retrieval_queries": debug.get("retrieval_queries") or [],
        "query_decomposed": bool(debug.get("query_decomposed")),
        "sub_queries": debug.get("sub_queries") or [],
        "decomposition_reason": debug.get("decomposition_reason"),
        "first_hit_rank": rank,
        "matched_term": matched,
        "all_groups_rank": all_groups_rank(ranks) if ranks else None,
        "coverage": {
            **coverage_by_k(ranks, (top_k,)),
            "coverage_all": round(sum(rank is not None for rank, _ in ranks) / len(ranks), 6),
        } if ranks else {},
        "graph": debug.get("graph") or {},
        "contexts": [replay_context(context) for context in contexts],
    }


def run_retrieval(cases: list[EvalCase], top_k: int, warmup: int) -> list[dict]:
    from app.generation.rag_chain import rag_chain

    # Lượt khởi động: nạp index BM25, mở kết nối DB/HTTP — không tính vào độ trễ.
    for case in cases[:warmup]:
        rag_chain.retrieve_context(case.query, top_k=top_k)

    records: list[dict] = []
    for index, case in enumerate(cases, start=1):
        progress(index, len(cases), case.id)
        base = {
            "id": case.id,
            "question": case.query,
            "query_type": case.query_type,
            "answerable": case.answerable,
            "split": case.split,
            "ground_truth": case.ground_truth,
            "evidence_groups": len(case.evidence),
        }
        try:
            records.append({**base, **retrieve_case(rag_chain, case, top_k)})
        except Exception as exc:  # noqa: BLE001 - ghi lỗi từng câu, chạy tiếp
            records.append(
                {
                    **base,
                    "error": f"{type(exc).__name__}: {exc}",
                    "latency_ms": {"total": None},
                    "guardrail_allowed": False,
                    "strong_context": False,
                    "rewritten_query": "",
                    "retrieval_queries": [],
                    "query_decomposed": False,
                    "sub_queries": [],
                    "decomposition_reason": None,
                    "first_hit_rank": None,
                    "all_groups_rank": None,
                    "coverage": {f"coverage@{top_k}": 0.0, "coverage_all": 0.0},
                    "contexts": [],
                }
            )
    print(file=sys.stderr)
    return records


# ---------------------------------------------------------------------------
# Giai đoạn generation
# ---------------------------------------------------------------------------


def contexts_from_report(path: Path, cases: list[EvalCase], respect_gate: bool) -> tuple[dict[str, list[dict]], dict]:
    """Context của từng câu lấy từ báo cáo retrieval; câu không có context bị bỏ qua."""

    report = json.loads(path.read_text(encoding="utf-8"))
    if report.get("stage") != "retrieval":
        raise SystemExit(f"{path} không phải báo cáo retrieval của evaluation.benchmark")
    by_id = {record["id"]: record for record in report.get("cases") or []}
    selected: dict[str, list[dict]] = {}
    skipped: dict[str, list[str]] = {"missing": [], "no_context": [], "gated": []}
    for case in cases:
        record = by_id.get(case.id)
        if record is None:
            skipped["missing"].append(case.id)
        elif not record.get("contexts"):
            skipped["no_context"].append(case.id)
        elif respect_gate and not record.get("strong_context"):
            skipped["gated"].append(case.id)
        else:
            selected[case.id] = record["contexts"]
    source = {
        "kind": "replay",
        "path": str(path),
        "retrieval_created_at": report.get("created_at"),
        "retrieval_top_k": (report.get("eval") or {}).get("top_k"),
        "respect_gate": respect_gate,
        "skipped": skipped,
    }
    return selected, source


def load_index_contexts() -> list[dict]:
    """Mọi chunk của bộ đoạn đang chạy, ở dạng context retrieval (đã gộp về chunk cha)."""

    from sqlalchemy import select

    from app.core.config import settings
    from app.db.models import Chunk, Document
    from app.db.session import SessionLocal
    from app.retrieval.parent_child import collapse_parent_results
    from app.retrieval.validity import INACTIVE_DOCUMENT_STATUSES
    from app.vectordb.pgvector_store import _format_chunk_context

    with SessionLocal() as session:
        chunks = session.scalars(
            select(Chunk)
            .join(Document, Chunk.document_id == Document.id)
            .where(Chunk.chunk_strategy == settings.chunk_strategy)
            .where(Document.status.not_in(INACTIVE_DOCUMENT_STATUSES))
            .order_by(Chunk.document_id, Chunk.chunk_index)
        ).all()
        # Mỗi child gộp riêng: text = chunk cha, Điều/Khoản theo child — đúng thứ LLM nhận.
        return [collapse_parent_results([_format_chunk_context(chunk, 1.0)], top_k=1)[0] for chunk in chunks]


def oracle_contexts(cases: list[EvalCase], max_contexts: int) -> tuple[dict[str, list[dict]], dict]:
    """Mỗi nhóm bằng chứng lấy chunk đầu tiên thỏa trong index; trùng chunk cha thì gộp."""

    index = load_index_contexts()
    selected: dict[str, list[dict]] = {}
    skipped: dict[str, list[str]] = {"unanswerable": [], "no_evidence": [], "no_match": []}
    partial: dict[str, int] = {}
    for case in cases:
        if not case.answerable:
            skipped["unanswerable"].append(case.id)
            continue
        if not case.evidence:
            skipped["no_evidence"].append(case.id)
            continue
        chosen: list[dict] = []
        seen: set[str] = set()
        missing = 0
        for rank, _ in group_ranks(index, case.evidence):
            if rank is None:
                missing += 1
                continue
            context = index[rank - 1]
            key = str(context.get("parent_id") or context.get("chunk_id"))
            if key not in seen:
                seen.add(key)
                chosen.append(replay_context(context))
        if not chosen:
            skipped["no_match"].append(case.id)
            continue
        if missing:
            partial[case.id] = missing
        selected[case.id] = chosen[:max_contexts]
    source = {"kind": "oracle", "index_contexts": len(index), "skipped": skipped, "missing_groups": partial}
    return selected, source


def annotate_document_info(contexts_by_id: dict[str, list[dict]]) -> None:
    """Gắn tên văn bản, ngày ban hành và đối tượng áp dụng lên context như ``/chat`` (QT4).

    Context oracle lấy thẳng từ index và context của báo cáo retrieval cũ thiếu các trường này;
    không gắn thì prompt mất dòng "Đối tượng áp dụng" trong khi vẫn yêu cầu LLM nêu đối tượng.
    Đoạn đã có ``audiences`` (báo cáo retrieval mới) giữ nguyên nhãn.
    """

    from app.db.repositories import load_context_info
    from app.db.session import SessionLocal
    from app.generation.rag_chain import _annotate_context_info

    def loader(contexts: list[dict]) -> dict[str, dict]:
        with SessionLocal() as session:
            return load_context_info(session, contexts)

    for contexts in contexts_by_id.values():
        _annotate_context_info(contexts, loader)


def generate_case(question: str, contexts: list[dict], *, stream: bool, reasoning_effort: str | None) -> dict:
    """Sinh câu trả lời như ``/chat/stream`` rồi chuẩn hóa citation + phân loại như route."""

    from app.generation.answer_control import classify_answer, valid_citation_ids
    from app.generation.llm import (
        _normalize_answer_citations,
        answer_with_llm,
        stream_answer_deltas_with_llm,
    )
    from app.generation.refusal import is_refusal
    from app.llm import CONTENT_DELTA

    started = time.perf_counter()
    ttft: float | None = None
    reasoning_chars = 0
    if stream:
        parts: list[str] = []
        for delta in stream_answer_deltas_with_llm(question, contexts, reasoning_effort=reasoning_effort):
            if delta.kind != CONTENT_DELTA:
                reasoning_chars += len(delta.text)
                continue
            if ttft is None:
                ttft = round((time.perf_counter() - started) * 1000, 1)
            parts.append(delta.text)
        answer = _normalize_answer_citations("".join(parts), contexts)
    else:
        answer = answer_with_llm(question, contexts, reasoning_effort=reasoning_effort)
    total = round((time.perf_counter() - started) * 1000, 1)

    status, replaced = classify_answer(answer, contexts)
    refusal = is_refusal(answer)
    valid_ids = valid_citation_ids(contexts)
    cited = cited_ids(answer)
    return {
        "latency_ms": {"ttft": ttft, "total": total},
        "reasoning_chars": reasoning_chars,
        "answer": answer,
        "answer_status": status,
        # QT1: /chat thay câu này bằng câu "không đủ căn cứ" vì không còn citation hợp lệ.
        "replaced": replaced,
        "refusal": refusal,
        "cited_ids": sorted(cited),
        "citation_valid": bool(cited) and cited <= valid_ids,
    }


def run_generation(
    cases: list[EvalCase],
    contexts_by_id: dict[str, list[dict]],
    *,
    stream: bool,
    reasoning_effort: str | None,
    warmup: int,
) -> list[dict]:
    todo = [case for case in cases if case.id in contexts_by_id]
    for case in todo[:warmup]:
        generate_case(case.query, contexts_by_id[case.id], stream=stream, reasoning_effort=reasoning_effort)

    records: list[dict] = []
    for index, case in enumerate(todo, start=1):
        progress(index, len(todo), case.id)
        contexts = contexts_by_id[case.id]
        base = {
            "id": case.id,
            "question": case.query,
            "query_type": case.query_type,
            "answerable": case.answerable,
            "split": case.split,
            "ground_truth": case.ground_truth,
            "context_count": len(contexts),
            # Context đã đưa cho LLM: cần cho faithfulness khi chấm Ragas sau này.
            "contexts": contexts,
        }
        try:
            outcome = generate_case(case.query, contexts, stream=stream, reasoning_effort=reasoning_effort)
        except Exception as exc:  # noqa: BLE001 - ghi lỗi từng câu, chạy tiếp
            records.append({**base, "error": f"{type(exc).__name__}: {exc}", "latency_ms": {"total": None}})
            continue
        slots = case.answer_slots if case.answerable else ()
        records.append(
            {
                **base,
                **outcome,
                # Slot từ khóa của bằng chứng có trong câu trả lời (None nếu câu không có slot).
                "slot_coverage": slot_coverage(outcome["answer"], slots) if slots else None,
            }
        )
    print(file=sys.stderr)
    return records


# ---------------------------------------------------------------------------
# Chấm Ragas (LLM judge) trên báo cáo đã chạy
# ---------------------------------------------------------------------------


def judge_settings(args: argparse.Namespace) -> dict:
    """Judge/embedding của Ragas: tham số CLI, mặc định ``RAGAS_*`` như ``evaluation.ragas_eval``."""

    from app.core.config import settings

    return {
        "judge_model": args.judge_model or settings.ragas_judge_model,
        "judge_base_url": args.judge_base_url or settings.ragas_judge_base_url,
        "embedding_model": args.embedding_model or settings.ragas_embedding_model,
        "embedding_base_url": args.embedding_base_url or settings.ragas_embedding_base_url,
    }


def build_ragas_metrics(judge: dict) -> dict[str, Any]:
    from app.core.config import settings
    from evaluation.ragas_eval import create_metrics

    return create_metrics(
        judge["judge_model"],
        judge["embedding_model"],
        settings.openai_api_key,
        judge_base_url=judge["judge_base_url"],
        judge_api_key=settings.ragas_judge_api_key,
        judge_temperature=settings.ragas_judge_temperature,
        judge_top_p=settings.ragas_judge_top_p,
        judge_max_tokens=settings.ragas_judge_max_tokens,
        embedding_base_url=judge["embedding_base_url"],
        embedding_api_key=settings.ragas_embedding_api_key,
    )


def score_with_ragas(report: dict, judge: dict, concurrency: int) -> None:
    """Chấm metric Ragas của giai đoạn vào ``cases[].ragas`` và ``summary.ragas`` (ghi đè lần chấm cũ).

    Chạy sau khi đo xong nên thời gian gọi judge không lẫn vào độ trễ của pipeline.
    """

    from evaluation.ragas_eval import score_one_metric

    stage = report["stage"]
    names = RAGAS_METRICS[stage]
    metrics = build_ragas_metrics(judge)
    for record in report["cases"]:
        record.pop("ragas", None)
        record.pop("ragas_errors", None)
    # Báo cáo cũ không ghi cờ: coi như bật (context cũ không có trường đối tượng nên không đổi gì).
    show_audience = bool((report.get("config") or {}).get("audience_context_enabled", True))
    jobs = [
        (record, sample)
        for record in report["cases"]
        if (sample := ragas_sample(record, stage, show_audience))
    ]
    if not jobs:
        raise SystemExit("Không có câu nào chấm Ragas được (cần câu có đáp án, ground_truth và context)")

    async def score_all() -> None:
        semaphore = asyncio.Semaphore(max(1, concurrency))
        finished = 0

        async def score_one(record: dict, sample: dict) -> None:
            nonlocal finished
            async with semaphore:
                outcomes = await asyncio.gather(
                    *(score_one_metric(name, metrics[name], sample) for name in names)
                )
            record["ragas"] = {name: None if score is None else round(score, 6) for name, score, _ in outcomes}
            errors = {name: error for name, _, error in outcomes if error}
            if errors:
                record["ragas_errors"] = errors
            finished += 1
            progress(finished, len(jobs), record["id"])

        await asyncio.gather(*(score_one(record, sample) for record, sample in jobs))

    started = time.monotonic()
    asyncio.run(score_all())
    print(file=sys.stderr)
    report["ragas"] = {
        **judge,
        "metrics": list(names),
        "concurrency": concurrency,
        "scored_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }
    report["summary"]["ragas"] = summarize_ragas(report["cases"], names)


# ---------------------------------------------------------------------------
# In báo cáo
# ---------------------------------------------------------------------------


def _fmt(value: Any, spec: str = ".3f") -> str:
    return "—" if value is None else format(value, spec)


def print_latency(latency: dict) -> None:
    print(f"  {'bước':<14} {'n':>4} {'mean':>9} {'p50':>9} {'p95':>9} {'max':>9}  (ms)")
    for step, stats in latency.items():
        if not stats["n"]:
            continue
        print(
            f"  {step:<14} {stats['n']:>4} {_fmt(stats['mean'], '.1f'):>9} {_fmt(stats['p50'], '.1f'):>9} "
            f"{_fmt(stats['p95'], '.1f'):>9} {_fmt(stats['max'], '.1f'):>9}"
        )


def print_ragas(report: dict) -> None:
    summary = (report.get("summary") or {}).get("ragas")
    if not summary:
        return
    judge = report.get("ragas") or {}
    names = RAGAS_METRICS[report["stage"]]
    print(
        f"\nRagas (judge={judge.get('judge_model')}, {summary['cases']} câu có đáp án, "
        f"{summary['errors']} câu có metric lỗi)"
    )
    for name in names:
        print(f"  {name:<22} {_fmt(summary[name])}")
    if summary["by_query_type"]:
        print("  theo loại câu hỏi:")
        for query_type, metrics in summary["by_query_type"].items():
            values = "  ".join(f"{name} {_fmt(metrics[name])}" for name in names)
            print(f"    {query_type:<14} n={metrics['cases']:<4} {values}")


def print_retrieval(report: dict) -> None:
    summary = report["summary"]
    print(
        f"retrieval top_k={report['eval']['top_k']} cases={summary['cases']} "
        f"(có đáp án {summary['answerable']}, không có đáp án {summary['unanswerable']}) errors={summary['errors']}"
    )
    print(f"chunk_strategy={report['corpus']['chunk_strategy']} reranker={report['config']['reranker_enabled']}")
    print("\nĐộ trễ")
    print_latency(summary["latency_ms"])
    quality = summary["quality"]
    print(f"\nChất lượng ({quality['cases']} câu có bằng chứng)")
    print("  " + "  ".join(f"{name} {_fmt(value)}" for name, value in quality.items() if name != "cases"))
    gate = summary["gate"]
    print("\nGate căn cứ")
    print(f"  câu có đáp án được cho qua:       {_fmt(gate['answerable_pass_rate'])}")
    print(f"  câu không có đáp án bị chặn:      {_fmt(gate['unanswerable_block_rate'])}")
    print(f"  bị guardrail chặn:                {gate['guardrail_blocked']}")
    print(f"  cho qua nhưng thiếu bằng chứng:   {gate['passed_without_all_evidence']}")
    decomposition = summary.get("decomposition") or {}
    if decomposition.get("cases"):
        print("\nPhân rã câu hỏi")
        print(f"  câu được tách:                    {decomposition['cases']}")
        print(f"  số truy vấn con trung bình:       {_fmt(decomposition['mean_sub_queries'], '.2f')}")
    if summary["by_query_type"]:
        print("\nTheo loại câu hỏi")
        for query_type, metrics in summary["by_query_type"].items():
            values = "  ".join(f"{name} {_fmt(value)}" for name, value in metrics.items() if name != "cases")
            print(f"  {query_type:<14} n={metrics['cases']:<4} {values}")
    print_ragas(report)


def print_generation(report: dict) -> None:
    summary = report["summary"]
    llm = report["llm"]
    source = report["contexts"]
    print(
        f"generation contexts={source['kind']} cases={summary['cases']} errors={summary['errors']} "
        f"llm={llm['provider']}/{llm['model']} stream={report['eval']['stream']} "
        f"reasoning_effort={report['eval']['reasoning_effort']}"
    )
    skipped = {reason: len(ids) for reason, ids in source["skipped"].items() if ids}
    if skipped:
        print("bỏ qua: " + ", ".join(f"{reason}={count}" for reason, count in skipped.items()))
    if source.get("missing_groups"):
        print(f"oracle thiếu chunk cho một số nhóm bằng chứng ở {len(source['missing_groups'])} câu")
    print("\nĐộ trễ")
    print_latency(summary["latency_ms"])
    print(f"  độ dài câu trả lời (ký tự): mean {_fmt(summary['answer_chars']['mean'], '.0f')} p95 {_fmt(summary['answer_chars']['p95'], '.0f')}")
    answerable = summary["answerable"]
    print(f"\nCâu có đáp án ({answerable['cases']})")
    for name in ("answered_rate", "refusal_rate", "replaced_rate", "slot_coverage", "full_slot_rate", "citation_valid_rate"):
        print(f"  {name:<22} {_fmt(answerable[name])}")
    unanswerable = summary["unanswerable"]
    if unanswerable["cases"]:
        print(f"\nCâu không có đáp án ({unanswerable['cases']})")
        print(f"  {'correct_refusal_rate':<22} {_fmt(unanswerable['correct_refusal_rate'])}")
    if summary["by_query_type"]:
        print("\nTheo loại câu hỏi (câu có đáp án)")
        for query_type, metrics in summary["by_query_type"].items():
            print(
                f"  {query_type:<14} n={metrics['cases']:<4} answered {_fmt(metrics['answered_rate'])}  "
                f"slot_coverage {_fmt(metrics['slot_coverage'])}"
            )
    print_ragas(report)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--dataset", type=Path, default=DEFAULT_DATASET, help="Dataset schema v2.")
    common.add_argument("--split", choices=SPLITS, help="Chỉ chạy câu thuộc split này.")
    common.add_argument("--limit", type=int, help="Chỉ chạy N câu đầu.")
    common.add_argument("--warmup", type=int, default=1, help="Số lượt chạy khởi động không tính (mặc định 1).")
    common.add_argument("--set", dest="overrides", action="append", default=[], metavar="KEY=VALUE",
                        help="Ghi đè settings cho phiên đo (lặp được).")
    common.add_argument("--output", type=Path, help=f"File báo cáo JSON (mặc định {DEFAULT_OUTPUT_DIR}/<stage>_<thời gian>.json).")
    common.add_argument("--ragas", action="store_true",
                        help="Chấm Ragas ngay sau khi đo (cần cài ragas; hoặc chạy lệnh score sau).")
    judge = argparse.ArgumentParser(add_help=False)
    judge.add_argument("--judge-model", help="Judge LLM (mặc định RAGAS_JUDGE_MODEL).")
    judge.add_argument("--judge-base-url", help="Base URL OpenAI-compatible của judge (mặc định RAGAS_JUDGE_BASE_URL).")
    judge.add_argument("--embedding-model", help="Embedding cho answer_relevancy/answer_correctness (mặc định RAGAS_EMBEDDING_MODEL).")
    judge.add_argument("--embedding-base-url", help="Base URL embedding (mặc định RAGAS_EMBEDDING_BASE_URL).")
    judge.add_argument("--judge-concurrency", type=int, default=4, help="Số câu chấm song song (mặc định 4).")
    stages = parser.add_subparsers(dest="stage", required=True)

    retrieval = stages.add_parser("retrieval", parents=[common, judge], help="Chỉ đo retrieval (không gọi LLM sinh câu trả lời).")
    retrieval.add_argument("--top-k", type=int, help="Số context chọn (mặc định RETRIEVAL_DEFAULT_TOP_K như /chat).")

    generation = stages.add_parser("generation", parents=[common, judge], help="Chỉ đo generation trên context cố định.")
    generation.add_argument("--contexts", required=True,
                            help="'oracle' hoặc đường dẫn báo cáo của giai đoạn retrieval để phát lại.")
    generation.add_argument("--respect-gate", action="store_true",
                            help="Phát lại: bỏ câu bị gate căn cứ chặn (như /chat). Mặc định gửi mọi câu có context.")
    generation.add_argument("--max-contexts", type=int, default=8, help="Oracle: tối đa số context mỗi câu.")
    generation.add_argument("--reasoning-effort", help="Mức suy luận cho bước sinh câu trả lời.")
    generation.add_argument("--no-stream", action="store_true", help="Gọi LLM không stream (không đo được TTFT).")

    score = stages.add_parser(
        "score", parents=[judge], help="Chấm Ragas cho báo cáo retrieval/generation có sẵn (không chạy pipeline)."
    )
    score.add_argument("report", type=Path, help="Báo cáo JSON của lệnh retrieval hoặc generation.")
    score.add_argument("--output", type=Path, help="File ghi kết quả (mặc định ghi đè báo cáo đầu vào).")
    args = parser.parse_args(argv)
    if getattr(args, "warmup", 0) < 0:
        parser.error("--warmup phải >= 0")
    if args.judge_concurrency < 1:
        parser.error("--judge-concurrency phải >= 1")
    return args


def run_score(args: argparse.Namespace) -> int:
    report = json.loads(args.report.read_text(encoding="utf-8"))
    printer = {"retrieval": print_retrieval, "generation": print_generation}.get(report.get("stage"))
    if printer is None:
        raise SystemExit(f"{args.report} không phải báo cáo retrieval/generation của evaluation.benchmark")
    score_with_ragas(report, judge_settings(args), args.judge_concurrency)
    output = args.output or args.report
    write_report(report, output)
    printer(report)
    print(f"\nBáo cáo: {output}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.stage == "score":
        return run_score(args)

    from app.core.config import settings
    from evaluation.confidence import apply_overrides

    cases, dataset_info = select_cases(args.dataset, args.split, args.limit)
    replay = args.stage == "generation" and args.contexts != "oracle"
    load_runtime_like_backend(embedding=args.stage == "retrieval")
    # Ghi đè sau cấu hình đã lưu để --set thắng giá trị trong DB.
    overrides = apply_overrides(args.overrides)
    started = time.monotonic()

    if args.stage == "retrieval":
        top_k = args.top_k or settings.retrieval_default_top_k
        records = run_retrieval(cases, top_k, args.warmup)
        report = report_header("retrieval", dataset_info, overrides)
        report["eval"] = {"top_k": top_k, "warmup": args.warmup}
        report["summary"] = summarize_retrieval(records, top_k)
        report["cases"] = records
        printer = print_retrieval
    else:
        if replay:
            contexts_by_id, source = contexts_from_report(Path(args.contexts), cases, args.respect_gate)
        else:
            contexts_by_id, source = oracle_contexts(cases, args.max_contexts)
        if not contexts_by_id:
            raise SystemExit("Không có câu nào có context để sinh câu trả lời")
        annotate_document_info(contexts_by_id)
        llm = llm_snapshot()
        if not llm["configured"]:
            raise SystemExit("LLM chưa cấu hình: answer_with_llm sẽ trả đoạn trích dự phòng, không đo được generation")
        records = run_generation(
            cases,
            contexts_by_id,
            stream=not args.no_stream,
            reasoning_effort=args.reasoning_effort,
            warmup=args.warmup,
        )
        report = report_header("generation", dataset_info, overrides)
        report["llm"] = llm
        report["contexts"] = source
        report["eval"] = {
            "stream": not args.no_stream,
            "reasoning_effort": args.reasoning_effort,
            "temperature": settings.llm_temperature,
            "warmup": args.warmup,
        }
        report["summary"] = summarize_generation(records)
        report["cases"] = records
        printer = print_generation

    report["elapsed_seconds"] = round(time.monotonic() - started, 3)
    output = args.output or default_output(args.stage)
    # Ghi bản đo trước: judge lỗi giữa chừng vẫn còn báo cáo để chạy lại lệnh score.
    write_report(report, output)
    if args.ragas:
        score_with_ragas(report, judge_settings(args), args.judge_concurrency)
        write_report(report, output)
    printer(report)
    print(f"\nBáo cáo: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
