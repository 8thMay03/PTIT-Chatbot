"""Đo câu trả lời về chương trình đào tạo (pha 1 của đồ thị tri thức), tắt và bật đồ thị.

Khác các bộ đo sẵn có, đáp án ở đây là **danh sách phải đủ và không thừa** nên chấm theo phần tử:

- đúng hoàn toàn: không thiếu, không thừa phần tử nào, và có đủ các giá trị phải nêu;
- số phần tử thiếu, số phần tử thừa;
- với câu bật đồ thị: chọn đúng mẫu, sai mẫu, bỏ sót.

Chạy::

    python -m evaluation.curriculum --graph both --split dev
    python -m evaluation.curriculum --routing-only --dataset tests/fixtures/ptit_d26_v2.json

``--routing-only`` chỉ chạy bước nhận câu của đồ thị (không truy xuất, không sinh câu trả lời), để
kiểm tra câu của bộ khác không bị nhận nhầm. Chấm được cả câu LLM viết: mỗi gạch đầu dòng là một
phần tử, phần sau dấu ":" hoặc "(" là chi tiết.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from evaluation.benchmark import (
    latency_stats,
    load_runtime_like_backend,
    rate,
    report_header,
    select_cases,
    write_report,
)
from evaluation.dataset import SPLITS, EvalCase, normalize_text
from evaluation.paths import DEFAULT_REPORTS_DIR, FIXTURES

DEFAULT_DATASET = FIXTURES / "ptit_ctdt_v1.json"
_LEADING_WORDS = ("chương trình đào tạo ", "chương trình ", "ngành ", "học phần ", "môn học ", "môn ")


# ---------------------------------------------------------------------------
# Chấm (thuần, không cần DB)
# ---------------------------------------------------------------------------
def _key(text: str) -> str:
    """Bỏ dấu câu và markdown để so tên: "Tiếng Anh (Course 1)" và "Tiếng Anh Course 1" là một."""
    words = "".join(ch if ch.isalnum() or ch in "+#" else " " for ch in normalize_text(text)).split()
    key = " ".join(words)
    for word in _LEADING_WORDS:
        if key.startswith(word):
            return key[len(word) :]
    return key


def answer_items(answer: str) -> list[str]:
    """Phần đầu của từng gạch đầu dòng hoặc mục đánh số; bỏ phần lưu ý và dòng tiêu đề."""
    body = answer.split("**Lưu ý**")[0]
    items = []
    for line in body.splitlines():
        match = re.match(r"\s*(?:[-*•]|\d+[.)])\s+(.+)", line)
        if match is None:
            continue
        text = re.sub(r"\s*(?:\[\d+\])+", "", match.group(1)).strip()
        if text.endswith(":") or re.match(r"\*{0,2}(?:học kỳ|kỳ|chuyên ngành|tổng)\b[^:]*:?", text, re.IGNORECASE):
            continue
        items.append(text)
    return items


def _item_name(item: str) -> str:
    """"Giải tích 1 (3 tín chỉ)" → "Giải tích 1"; giữ ngoặc là một phần của tên."""
    name = re.split(r":\s", item, maxsplit=1)[0]
    if _key(name) == "chuyên đề":  # "Chuyên đề: ..." là tên học phần
        name = item
    name = re.sub(r"\s*\((?:có thể là học phần|\d+(?:[.,]\d+)? tín chỉ).*$", "", name)
    return re.sub(r"\s+-\s+\d+(?:[.,]\d+)? tín chỉ.*$", "", name)


def score_items(answer: str, expected: list[list[str]], optional: list[list[str]] | None = None) -> dict[str, list[str]]:
    """Phần tử thiếu và thừa. Khớp đúng tên trước, rồi mới tới tên nằm trong dòng (câu LLM viết)."""
    names = list(dict.fromkeys(_item_name(item) for item in answer_items(answer)))
    keys = {name: _key(name) for name in names}
    groups = [({_key(option) for option in options}, options[0], True) for options in expected]
    groups += [({_key(option) for option in options}, options[0], False) for options in optional or []]
    found: set[int] = set()
    extra: list[str] = []
    for name in names:
        exact = [i for i, (options, _, _) in enumerate(groups) if keys[name] in options]
        if exact:
            found.update(exact)
            continue
        inside = [
            (len(option), i)
            for i, (options, _, _) in enumerate(groups)
            for option in options
            if option and f" {option} " in f" {keys[name]} "
        ]
        if inside:
            found.add(max(inside)[1])
        else:
            extra.append(name)
    missing = [label for i, (_, label, required) in enumerate(groups) if required and i not in found]
    return {"missing": missing, "extra": extra}


def missing_values(answer: str, values: list[list[str]]) -> list[str]:
    text = normalize_text(answer.split("**Lưu ý**")[0]) + " " + normalize_text(answer)
    return [options[0] for options in values if not any(normalize_text(option) in text for option in options)]


def score_case(case: EvalCase, outcome: dict[str, Any]) -> dict[str, Any]:
    """``outcome``: ``answer``, ``answered`` (có trả lời, không phải từ chối) và ``graph`` (gỡ lỗi đồ thị)."""
    meta = case.metadata
    graph = outcome.get("graph") or {}
    matched = bool(graph.get("matched"))
    result: dict[str, Any] = {"routing": _routing(meta, graph, matched)}
    if not case.answerable:
        # Câu không có dữ liệu: đồ thị không được trả lời. Câu của luồng thường do người đọc kiểm.
        result["correct"] = not matched
        result["graph_answered"] = matched
        return result
    items = {"missing": [], "extra": []}
    if "expected_items" in meta:
        items = score_items(outcome["answer"] if outcome["answered"] else "", meta["expected_items"], meta.get("optional_items"))
    values = missing_values(outcome["answer"], meta.get("expected_values", [])) if outcome["answered"] else ["(từ chối)"]
    result.update(
        correct=outcome["answered"] and not items["missing"] and not items["extra"] and not values,
        missing=items["missing"],
        extra=items["extra"],
        missing_values=values,
    )
    if matched and meta.get("programmes"):
        result["programmes_correct"] = graph.get("programmes") == meta["programmes"]
    return result


def _routing(meta: dict, graph: dict, matched: bool) -> str:
    if not graph:
        return "off"
    if meta.get("expect") != "graph":
        return "false_match" if matched else "correct"
    if not matched:
        return "missed"
    return "correct" if (graph.get("route") or {}).get("template") == meta.get("template") else "wrong_template"


def summarize(records: list[dict]) -> dict[str, Any]:
    def block(rows: list[dict]) -> dict[str, Any]:
        answerable = [r for r in rows if r["answerable"]]
        listed = [r for r in answerable if r["has_items"]]
        return {
            "cases": len(rows),
            "correct": sum(r["score"]["correct"] for r in answerable),
            "answerable": len(answerable),
            "correct_rate": rate([r["score"]["correct"] for r in answerable]),
            "expected_items": sum(r["has_items"] for r in listed),
            "missing_items": sum(len(r["score"]["missing"]) for r in listed),
            "extra_items": sum(len(r["score"]["extra"]) for r in listed),
            # Luồng thường vẫn trả lời một câu không có dữ liệu: gần như chắc chắn là bịa, cần đọc.
            "unanswerable_answered": sum(r["answered"] for r in rows if not r["answerable"]),
            "unanswerable_ok": f"{sum(r['score']['correct'] for r in rows if not r['answerable'])}/{len(rows) - len(answerable)}",
            "routing": {
                name: sum(r["score"]["routing"] == name for r in rows)
                for name in ("correct", "wrong_template", "missed", "false_match")
            },
        }

    by_template = {t: block([r for r in records if r["template"] == t]) for t in dict.fromkeys(r["template"] for r in records)}
    return {
        "all": block(records),
        "by_split": {s: block([r for r in records if r["split"] == s]) for s in SPLITS if any(r["split"] == s for r in records)},
        "correct_by_template": {t: f"{b['correct']}/{b['answerable']}" for t, b in by_template.items() if b["answerable"]},
        "latency_ms": latency_stats([r["latency_ms"] for r in records]),
        "graph_step_ms": latency_stats([r["graph_step_ms"] for r in records]),
    }


# ---------------------------------------------------------------------------
# Chạy
# ---------------------------------------------------------------------------
def _run_case(chain: Any, case: EvalCase, top_k: int) -> dict[str, Any]:
    from app.db.session import SessionLocal
    from app.generation.rag_chain import ANSWERED
    from app.retrieval.audience import UserContext
    from app.suggestions.answering import answer_once

    cohort = case.metadata.get("profile_cohort")
    started = time.perf_counter()
    outcome = answer_once(
        case.query,
        chain=chain,
        session_factory=SessionLocal,
        top_k=top_k,
        user_context=UserContext(cohort=cohort) if cohort else None,
    )
    elapsed = round((time.perf_counter() - started) * 1000)
    graph = (outcome.retrieval_debug.get("graph") or {}).get("curriculum") or {}
    return _record(case, outcome.answer, outcome.answer_status == ANSWERED, graph, elapsed)


def _route_case(answerer: Any, case: EvalCase) -> dict[str, Any]:
    started = time.perf_counter()
    outcome = answerer.try_answer(case.query, profile_cohort=case.metadata.get("profile_cohort"))
    elapsed = round((time.perf_counter() - started) * 1000)
    graph = {**outcome.debug, "matched": outcome.answer is not None}
    return _record(case, outcome.answer or "", outcome.answer is not None, graph, elapsed)


def _record(case: EvalCase, answer: str, answered: bool, graph: dict, elapsed: int) -> dict[str, Any]:
    return {
        "id": case.id,
        "question": case.query,
        "split": case.split,
        "answerable": case.answerable,
        "template": case.metadata.get("template"),
        "has_items": len(case.metadata.get("expected_items") or []),
        "answered": answered,
        "answer": answer,
        "graph": graph,
        "latency_ms": elapsed,
        "graph_step_ms": elapsed if graph else None,
        "score": score_case(case, {"answer": answer, "answered": answered, "graph": graph}),
    }


def run(cases: list[EvalCase], *, graph: bool, top_k: int, routing_only: bool, workers: int) -> list[dict]:
    from app.core.config import settings
    from app.db.session import SessionLocal
    from app.generation.rag_chain import RagChain
    from app.graph.curriculum_answer import CurriculumAnswerer

    settings.graph_curriculum_enabled = graph
    answerer = CurriculumAnswerer(SessionLocal)
    if graph:
        answerer.warm_up()
    if routing_only:
        with ThreadPoolExecutor(workers) as pool:
            return list(pool.map(lambda case: _route_case(answerer, case), cases))
    chain = RagChain(curriculum_answerer=answerer)
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(lambda case: _run_case(chain, case, top_k), cases))


def _print(name: str, summary: dict) -> None:
    for scope, block in (("tất cả", summary["all"]), *summary["by_split"].items()):
        print(
            f"{name:4} {scope:7} đúng {block['correct']}/{block['answerable']}, "
            f"thiếu {block['missing_items']}/{block['expected_items']}, thừa {block['extra_items']}, "
            f"không có dữ liệu {block['unanswerable_ok']} (vẫn trả lời {block['unanswerable_answered']}), định tuyến {block['routing']}"
        )
    print(f"{name:4} theo mẫu {summary['correct_by_template']}")
    print(f"{name:4} độ trễ {summary['latency_ms']}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--split", choices=SPLITS)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--graph", choices=("on", "off", "both"), default="both")
    parser.add_argument("--routing-only", action="store_true", help="Chỉ chạy bước đồ thị.")
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    load_runtime_like_backend(embedding=not args.routing_only)
    cases, info = select_cases(args.dataset, args.split, args.limit)
    modes = [True] if args.routing_only else {"on": [True], "off": [False], "both": [False, True]}[args.graph]
    report = report_header("curriculum", info, {"top_k": args.top_k, "routing_only": args.routing_only})
    for graph in modes:
        name = "bật" if graph else "tắt"
        records = run(cases, graph=graph, top_k=args.top_k, routing_only=args.routing_only, workers=args.workers)
        report["graph_on" if graph else "graph_off"] = {"summary": summarize(records), "cases": records}
        _print(name, report["graph_on" if graph else "graph_off"]["summary"])
        for record in records:
            if not record["score"]["correct"] or record["score"]["routing"] in ("wrong_template", "missed", "false_match"):
                score = {k: v for k, v in record["score"].items() if v not in ([], None)}
                print(f"  - {record['id']} [{record['split']}] {record['graph'].get('reason', '')} {score}"[:600])
    output = args.output or DEFAULT_REPORTS_DIR / f"curriculum_{time.strftime('%Y%m%d-%H%M%S')}.json"
    write_report(report, output)
    print(f"Báo cáo: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
