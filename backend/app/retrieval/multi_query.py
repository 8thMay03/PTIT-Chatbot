def fuse_multi_query_results(
    result_sets: list[list[dict]],
    top_k: int,
    rank_constant: int = 60,
) -> list[dict]:
    """Fuse rankings from query variants and reward chunks found by multiple queries."""
    fused: dict[str, dict] = {}

    for results in result_sets:
        for rank, result in enumerate(results, start=1):
            key = str(
                result.get("parent_id")
                or result.get("chunk_id")
                or f"{result.get('document_id', '')}:{result.get('chunk_index', '')}"
            )
            entry = fused.setdefault(
                key,
                {
                    "result": result.copy(),
                    "score": 0.0,
                    "query_hits": 0,
                    "vector_score": None,
                    "bm25_score": None,
                    "bm25_norm_score": None,
                    "bm25_folded_norm_score": None,
                },
            )
            entry["score"] += 1.0 / (rank_constant + rank)
            entry["query_hits"] += 1
            entry["vector_score"] = _maximum(entry["vector_score"], result.get("vector_score"))
            entry["bm25_score"] = _maximum(entry["bm25_score"], result.get("bm25_score"))
            entry["bm25_norm_score"] = _maximum(
                entry["bm25_norm_score"], result.get("bm25_norm_score")
            )
            entry["bm25_folded_norm_score"] = _maximum(
                entry["bm25_folded_norm_score"], result.get("bm25_folded_norm_score")
            )
            if float(result.get("score") or 0) > float(entry["result"].get("score") or 0):
                entry["result"] = result.copy()

    ordered = sorted(fused.values(), key=lambda entry: (-entry["score"], -entry["query_hits"]))
    output: list[dict] = []
    for entry in ordered[:top_k]:
        result = entry["result"]
        result["hybrid_score"] = result.get("score")
        result["score"] = entry["score"]
        result["multi_query_score"] = entry["score"]
        result["query_hits"] = entry["query_hits"]
        result["vector_score"] = entry["vector_score"]
        result["bm25_score"] = entry["bm25_score"]
        result["bm25_norm_score"] = entry["bm25_norm_score"]
        result["bm25_folded_norm_score"] = entry["bm25_folded_norm_score"]
        output.append(result)
    return output


def _maximum(current: object, candidate: object) -> float | None:
    values = [float(value) for value in (current, candidate) if value is not None]
    return max(values) if values else None


# Điểm phải bảo toàn khi gộp chunk trùng: confidence gate (app.generation.confidence) đọc
# tín hiệu mạnh nhất nên gộp phải giữ max, không được hạ thấp.
_MERGED_SCORE_FIELDS = (
    "score",
    "vector_score",
    "bm25_score",
    "bm25_norm_score",
    "bm25_folded_norm_score",
    "rrf_score",
    "rerank_score",
)


def merge_decomposed_results(result_sets: list[list[dict]], top_k: int) -> list[dict]:
    """Trộn kết quả đã xếp hạng của từng truy vấn con theo round-robin, khử trùng lặp.

    Lấy lần lượt hạng 1 của mọi truy vấn con, rồi hạng 2, ... cho tới khi đủ ``top_k``: mỗi ý
    có suất như nhau nên một ý không chiếm hết ``top_k``. Chunk xuất hiện ở nhiều truy vấn con
    chỉ vào một lần, giữ giá trị ``max`` của mọi loại điểm (và cộng ``query_hits``) để
    ``assess_context`` nhận đúng tín hiệu mạnh nhất.
    """

    merged: dict[str, dict] = {}
    order: list[str] = []
    for depth in range(max((len(results) for results in result_sets), default=0)):
        for results in result_sets:
            if depth >= len(results):
                continue
            result = results[depth]
            key = str(
                result.get("parent_id")
                or result.get("chunk_id")
                or f"{result.get('document_id', '')}:{result.get('chunk_index', '')}"
            )
            entry = merged.get(key)
            if entry is None:
                merged[key] = {"result": result.copy(), "query_hits": 1}
                order.append(key)
                continue
            entry["query_hits"] += 1
            for field_name in _MERGED_SCORE_FIELDS:
                entry["result"][field_name] = _maximum(
                    entry["result"].get(field_name), result.get(field_name)
                )
            # Bản sao đại diện cho chunk: giữ text/metadata của truy vấn con xếp nó cao nhất.
            if float(result.get("score") or 0) > float(entry["result"].get("score") or 0):
                best_score = entry["result"].get("score")
                entry["result"].update(result.copy())
                entry["result"]["score"] = _maximum(best_score, result.get("score"))

    output = []
    for key in order[: max(int(top_k), 0)]:
        entry = merged[key]
        entry["result"]["query_hits"] = entry["query_hits"]
        output.append(entry["result"])
    return output
