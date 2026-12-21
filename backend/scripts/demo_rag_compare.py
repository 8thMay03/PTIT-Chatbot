"""Demo phản biện: cùng một câu hỏi chạy qua RAG cơ bản và RAG cải tiến trên cùng chỉ mục.

    python -m scripts.demo_rag_compare "hoc phi mot tin chi nganh cntt la bao nhieu"
    python -m scripts.demo_rag_compare "<câu hỏi>" --mode improved --no-llm

- **Cơ bản**: câu hỏi giữ nguyên → nhúng → top-k cosine (``RETRIEVAL_MODE=vector``) → LLM.
  Không chuẩn hóa/viết lại, không BM25, không xếp hạng lại, không cổng đủ căn cứ.
- **Cải tiến**: cấu hình đang lưu ở trang admin (``load_persisted_config``): chuẩn hóa không
  dấu/viết tắt, sửa câu và viết lại, truy xuất lai BM25 (có chỉ mục bỏ dấu) + vector bằng RRF,
  xếp hạng lại, cổng đủ căn cứ, kiểm trích dẫn sau khi sinh.

In đoạn truy xuất trước và sau xếp hạng lại, quyết định của cổng, câu trả lời, nguồn và thời
gian từng bước. Chỉ đọc kho, không ghi hội thoại.
"""

from __future__ import annotations

import argparse
import time
from contextlib import contextmanager

from app.core.config import settings
from app.core.config_store import load_persisted_config
from app.core.model_profiles import load_selected_embedding_at_startup
from app.embeddings import embedding_runtime

BASIC_OVERRIDES = {
    "normalization_enabled": False,
    "query_correction_enabled": False,
    "query_rewrite_use_llm": False,
    "follow_up_rewrite_enabled": False,
    "multi_query_enabled": False,
    "query_decomposition_enabled": False,
    "retrieval_mode": "vector",
    "reranker_enabled": False,
    "audience_priority_enabled": False,
    "official_priority_enabled": False,
}

STEP_LABELS = {
    "guardrail": "Kiểm tra phạm vi",
    "query_rewrite": "Chuẩn hóa + viết lại",
    "query_decomposition": "Tách ý",
    "multi_query": "Tạo truy vấn",
    "retrieve": "Truy xuất",
    "rerank": "Xếp hạng lại",
}

WIDTH = 100


@contextmanager
def overridden(values: dict):
    saved = {key: getattr(settings, key) for key in values}
    for key, value in values.items():
        setattr(settings, key, value)
    try:
        yield
    finally:
        for key, value in saved.items():
            setattr(settings, key, value)


def _score(value: object) -> str:
    return f"{float(value):.3f}" if isinstance(value, (int, float)) else "  -  "


def _key(chunk: dict) -> str:
    return str(chunk.get("parent_id") or chunk.get("chunk_id"))


def _excerpt(chunk: dict, size: int = 150) -> str:
    text = " ".join(str(chunk.get("evidence_text") or chunk.get("text") or "").split())
    return text[:size] + ("…" if len(text) > size else "")


def _where(chunk: dict) -> str:
    name = str(chunk.get("source_name") or chunk.get("source") or "?")
    section = str(chunk.get("section_path") or chunk.get("heading") or "")
    return f"{name[:60]} › {section[:60]}" if section else name[:60]


def _print_chunks(title: str, chunks: list[dict], limit: int, before_rank: dict[str, int] | None = None) -> None:
    print(f"\n  {title}")
    if not chunks:
        print("    (không có đoạn nào)")
        return
    for chunk in chunks[:limit]:
        moved = ""
        if before_rank is not None:
            old = before_rank.get(_key(chunk))
            moved = f" (trước: #{old})" if old else " (mới)"
        print(
            f"    #{chunk['rank']:<2}{moved:<13} vector {_score(chunk.get('vector_score'))}"
            f"  bm25 {_score(chunk.get('bm25_norm_score'))}"
            f"  bỏ dấu {_score(chunk.get('bm25_folded_norm_score'))}"
            f"  rerank {_score(chunk.get('rerank_score'))}"
        )
        print(f"        {_where(chunk)}")
        print(f"        \"{_excerpt(chunk)}\"")
    if len(chunks) > limit:
        print(f"    … còn {len(chunks) - limit} đoạn")


def run_mode(name: str, question: str, *, top_k: int, show: int, use_llm: bool, dataset_ids: list[str] | None) -> None:
    from app.generation.answer_control import classify_answer, no_context_answer
    from app.generation.citations import public_citations
    from app.generation.llm import answer_with_llm
    from app.generation.rag_chain import RagChain

    basic = name == "basic"
    print("=" * WIDTH)
    print(f"RAG {'CƠ BẢN' if basic else 'CẢI TIẾN'}  |  câu hỏi: {question}")
    print("=" * WIDTH)
    chain = RagChain()
    started = time.perf_counter()
    timings: list[tuple[str, int]] = []
    result: dict = {}
    for event in chain.iter_retrieve_context(question, top_k=top_k, dataset_ids=dataset_ids):
        if "result" in event:
            result = event["result"]
        else:
            timings.append((STEP_LABELS.get(event["step"], event["step"]), event["elapsed_ms"]))
    debug = result.get("retrieval_debug", {})
    if not result.get("guardrail_allowed", True):
        print(f"\n  Bị chặn ở guardrail: {(debug.get('guardrail') or {}).get('reason')}")
    else:
        if not basic:
            print(f"\n  Câu đã viết lại : {debug.get('rewritten_query')}")
            if debug.get("query_corrected"):
                print(f"  Câu LLM sửa     : {debug.get('corrected_query')}")
            queries = debug.get("retrieval_queries") or []
            if len(queries) > 1:
                print(f"  Truy vấn tạo ra : {queries}")
        retrieved = debug.get("retrieved_chunks") or []
        selected = debug.get("selected_chunks") or []
        if basic:
            _print_chunks(f"Đoạn truy xuất (top-{top_k} cosine, đưa thẳng cho LLM)", selected, show)
        else:
            before = {_key(chunk): chunk["rank"] for chunk in retrieved}
            _print_chunks(f"TRƯỚC xếp hạng lại: {len(retrieved)} ứng viên (RRF BM25 + vector)", retrieved, show)
            _print_chunks(f"SAU xếp hạng lại: top-{len(selected)} đưa cho LLM", selected, show, before)
            confidence = debug.get("confidence") or {}
            thresholds = confidence.get("thresholds") or {}
            signals = confidence.get("signals") or {}
            print("\n  Cổng đủ căn cứ:", "ĐẠT" if result.get("strong_context") else "KHÔNG ĐẠT", f"({confidence.get('reason')})")
            for signal, limit in (
                ("bm25_norm", "min_bm25_norm_score"),
                ("bm25_folded_norm", "min_bm25_folded_norm_score"),
                ("vector", "min_vector_score"),
                ("rerank", "min_rerank_score"),
            ):
                print(f"    {signal:<17} cao nhất {_score(signals.get(signal))}   ngưỡng {_score(thresholds.get(limit))}")

    retrieval_ms = round((time.perf_counter() - started) * 1000)
    answer, sources, status, llm_ms = "", [], "", 0
    contexts = result.get("contexts") or []
    if not result.get("guardrail_allowed", True):
        status = "blocked"
    elif not use_llm:
        status = "(bỏ qua LLM)"
    elif basic or result.get("strong_context"):
        llm_started = time.perf_counter()
        answer = answer_with_llm(question, contexts)
        llm_ms = round((time.perf_counter() - llm_started) * 1000)
        if basic:
            status, sources = "answered (không kiểm)", public_citations(contexts)
        else:
            status, replace = classify_answer(answer, contexts)
            if replace:
                answer = no_context_answer()
            sources = public_citations(contexts) if status == "answered" else []
    else:
        answer, status = no_context_answer(), "no_context (cổng chặn, không gọi LLM)"

    if use_llm or answer:
        print(f"\n  Trạng thái: {status}")
        print("  Câu trả lời:")
        for line in (answer or "").splitlines():
            print(f"    {line}")
        if sources:
            print("  Nguồn trích dẫn:")
            for source in sources:
                print(f"    [{source['citation_id']}] {source['source_name']} — {source.get('locator') or source.get('section_path') or ''}")
    print("\n  Thời gian:")
    for label, elapsed in timings:
        print(f"    {label:<22} {elapsed:>6} ms")
    print(f"    {'Tổng truy xuất':<22} {retrieval_ms:>6} ms")
    if llm_ms:
        print(f"    {'Sinh câu trả lời (LLM)':<22} {llm_ms:>6} ms")
    print(f"    {'TỔNG':<22} {retrieval_ms + llm_ms:>6} ms\n")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="So sánh RAG cơ bản và RAG cải tiến trên cùng chỉ mục.")
    parser.add_argument("question")
    parser.add_argument("--mode", choices=["both", "basic", "improved"], default="both")
    parser.add_argument("--top-k", type=int, default=None, help="Mặc định RETRIEVAL_DEFAULT_TOP_K đang lưu.")
    parser.add_argument("--show", type=int, default=6, help="Số đoạn in ra mỗi danh sách.")
    parser.add_argument("--no-llm", action="store_true", help="Chỉ truy xuất, không gọi LLM sinh câu trả lời.")
    parser.add_argument("--dataset", action="append", default=None, help="Giới hạn theo id nhóm tri thức.")
    parser.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Ghi đè cấu hình của RAG cải tiến trong phiên này, ví dụ --set query_correction_enabled=false.",
    )
    args = parser.parse_args(argv)

    from evaluation.confidence import apply_overrides

    from app.retrieval import retriever

    # Như lifespan của app: cấu hình admin đã lưu, rồi profile embedding đang chọn.
    load_persisted_config()
    load_selected_embedding_at_startup()
    embedding_runtime.warm_up()
    # Dựng chỉ mục BM25 trước khi đo, như backend đang chạy đã có sẵn chỉ mục trong bộ nhớ.
    retriever.keyword_search.search("khởi động", top_k=1)
    top_k = args.top_k or settings.retrieval_default_top_k
    options = {"top_k": top_k, "show": args.show, "use_llm": not args.no_llm, "dataset_ids": args.dataset}
    if args.mode in ("both", "basic"):
        with overridden(BASIC_OVERRIDES):
            run_mode("basic", args.question, **options)
    if args.mode in ("both", "improved"):
        if args.set:
            print(f"Ghi đè cấu hình RAG cải tiến: {apply_overrides(args.set)}")
        run_mode("improved", args.question, **options)


if __name__ == "__main__":
    main()
