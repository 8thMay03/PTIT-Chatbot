from __future__ import annotations

import logging
import math
import re
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.core.config import ConfigValidationError, settings, validate_llm_url
from app.guardrails.normalization import has_accents
from app.retrieval.tokenization import accented_terms, folded_terms

logger = logging.getLogger(__name__)

# Thời gian chờ tối đa của một lần gọi /rerank; quá hạn thì câu hỏi dùng heuristic (D-04).
RERANK_API_TIMEOUT_SECONDS = 8.0

# Reranker gọi dịch vụ ngoài: điểm tuyệt đối (dùng được cho confidence gate) và gửi nội dung
# đoạn tài liệu ra ngoài. ``rerank_api`` là endpoint chuẩn Cohere bất kỳ do admin nhập.
API_RERANK_PROVIDERS = ("rerank_api", "cohere", "jina", "voyage", "pinecone", "tei", "qwen")
RERANK_PROVIDER_LABELS = {
    "rerank_api": "Rerank API",
    "cohere": "Cohere",
    "jina": "Jina AI",
    "voyage": "Voyage AI",
    "pinecone": "Pinecone",
    "tei": "HF TEI",
    "qwen": "Qwen (DashScope)",
}
# Dịch vụ của từng hãng: URL cố định trong code (không qua allowlist) và bắt buộc API key.
FIXED_RERANK_URLS = {
    "cohere": "https://api.cohere.com/v2/rerank",
    "jina": "https://api.jina.ai/v1/rerank",
    "voyage": "https://api.voyageai.com/v1/rerank",
    "pinecone": "https://api.pinecone.io/rerank",
}
# Qwen: domain theo vùng (và workspace) nên admin nhập Base URL, nhưng vẫn bắt buộc khoá.
KEY_REQUIRED_RERANK_PROVIDERS = frozenset({*FIXED_RERANK_URLS, "qwen"})
# Base URL do admin nhập, kiểm qua allowlist mỗi lần gọi. ``rerank_api``/``tei``: tới trước
# ``/rerank``; ``qwen``: tới ``/api/v1`` (xem ``qwen_rerank_url``).
BASE_URL_RERANK_PROVIDERS = frozenset({"rerank_api", "tei", "qwen"})
# Pinecone bắt buộc chọn phiên bản API; thiếu header thì dùng bản cũ nhất còn hỗ trợ.
PINECONE_API_VERSION = "2026-07"
# API native của DashScope (Model Studio/Qwen Cloud), nối sau ``{base}/api/v1``.
QWEN_RERANK_PATH = "/services/rerank/text-rerank/text-rerank"


class RerankAPIError(Exception):
    """Gọi /rerank thất bại. ``reason`` chỉ gồm loại lỗi/mã HTTP: an toàn để ghi log
    (không chứa khoá, câu hỏi hay nội dung đoạn)."""

    def __init__(self, reason: str, status_code: int | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.status_code = status_code


class Reranker:
    """Rerank hybrid candidates with a local heuristic, a CrossEncoder or a rerank API."""

    def __init__(self) -> None:
        self._cross_encoder: Any | None = None
        self._loaded_model_name: str | None = None

    def rerank(self, query: str, contexts: list[dict], top_k: int) -> list[dict]:
        if not contexts or top_k <= 0:
            return []

        provider = settings.reranker_provider
        if provider == "cross-encoder" or provider in API_RERANK_PROVIDERS:
            # Chỉ mô hình mới cần tên đầy đủ; heuristic chấm độ phủ từ nên giữ câu gốc.
            model_query = expand_institution_alias(query)
            try:
                if provider == "cross-encoder":
                    return self._cross_encoder_rerank(model_query, contexts, top_k)
                return self._api_rerank(model_query, contexts, top_k)
            except Exception as exc:
                _log_fallback(provider, exc)

        return heuristic_rerank(query, contexts, top_k)

    def _api_rerank(self, query: str, contexts: list[dict], top_k: int) -> list[dict]:
        ranked = call_rerank_api(
            provider=settings.reranker_provider,
            base_url=settings.reranker_base_url,
            model=settings.reranker_model,
            api_key=settings.reranker_api_key,
            query=query,
            documents=[rerank_document(context) for context in contexts],
            top_n=min(top_k, len(contexts)),
        )
        reranked = []
        for index, score in ranked:
            item = contexts[index].copy()
            item["rrf_score"] = contexts[index].get("score")
            item["rerank_score"] = score
            item["score"] = score
            reranked.append(item)
        reranked.sort(key=lambda item: -item["rerank_score"])
        return reranked[:top_k]

    def _cross_encoder_rerank(
        self,
        query: str,
        contexts: list[dict],
        top_k: int,
    ) -> list[dict]:
        if self._cross_encoder is None or self._loaded_model_name != settings.reranker_model:
            from sentence_transformers import CrossEncoder

            self._cross_encoder = CrossEncoder(settings.reranker_model)
            self._loaded_model_name = settings.reranker_model

        pairs = [(query, rerank_document(context)) for context in contexts]
        scores = self._cross_encoder.predict(pairs)
        reranked = []
        for context, score in zip(contexts, scores):
            item = context.copy()
            item["rrf_score"] = context.get("score")
            item["rerank_score"] = float(score)
            item["score"] = float(score)
            reranked.append(item)
        reranked.sort(key=lambda item: -item["rerank_score"])
        return reranked[:top_k]


INSTITUTION_FULL_NAME = "Học viện Công nghệ Bưu chính Viễn thông"
# "PTIT" đứng riêng (kèm "Học viện" phía trước nếu có); không khớp trong "ptit.edu.vn" hay mã dài hơn.
_INSTITUTION_ALIAS_RE = re.compile(r"(?:\bhọc viện\s+)?(?<![\w@.])ptit(?![\w@]|\.\w)", re.IGNORECASE)


def expand_institution_alias(query: str) -> str:
    """Thay "PTIT" bằng "Học viện Công nghệ Bưu chính Viễn thông (PTIT)" trước khi reranker chấm.

    Qwen3-Reranker coi "PTIT" là từ khóa phải khớp: đoạn Sổ tay chỉ ghi "Học viện" được 0.05
    với "Học viện PTIT có đào tạo tiến sĩ không?" nhưng 0.99 khi bỏ chữ PTIT.
    """
    if INSTITUTION_FULL_NAME.casefold() in query.casefold():
        return query
    return _INSTITUTION_ALIAS_RE.sub(f"{INSTITUTION_FULL_NAME} (PTIT)", query)


def rerank_document(context: dict) -> str:
    """Văn bản đưa reranker chấm: ``search_text`` (tiêu đề > mục + bảng làm phẳng), như BM25.

    ``text`` thô thiếu ngữ cảnh: bảng "Thông tin chung" của một CTĐT không nhắc tên ngành nên bị
    chấm thấp hơn các đoạn chỉ có tiêu đề. ``text`` vẫn là thứ hiển thị và đưa vào prompt.
    """
    return str(context.get("search_text") or context.get("text") or "")


def call_rerank_api(
    *,
    provider: str = "rerank_api",
    base_url: str | None,
    model: str | None,
    api_key: str | None,
    query: str,
    documents: list[str],
    top_n: int,
    timeout: float = RERANK_API_TIMEOUT_SECONDS,
) -> list[tuple[int, float]]:
    """Xếp hạng lại ``documents`` qua dịch vụ ``provider``; trả về ``[(index, điểm)]``.

    Lỗi bất kỳ (thiếu cấu hình, URL ngoài allowlist, timeout, mạng, HTTP không thành công,
    response sai định dạng, ``index`` ngoài phạm vi) raise ``RerankAPIError``.
    """
    url, headers, body = build_rerank_request(
        provider=provider,
        base_url=base_url,
        model=model,
        api_key=api_key,
        query=query,
        documents=documents,
        top_n=top_n,
    )
    try:
        # Không theo redirect: đích chuyển hướng không qua allowlist.
        response = httpx.post(url, json=body, headers=headers, timeout=timeout)
    except httpx.TimeoutException:
        raise RerankAPIError("timeout") from None
    except httpx.HTTPError as exc:
        raise RerankAPIError(type(exc).__name__) from None

    if not response.is_success:
        raise RerankAPIError(f"HTTP {response.status_code}", status_code=response.status_code)
    try:
        payload = response.json()
    except ValueError:
        raise RerankAPIError("invalid_json") from None
    ranked = parse_rerank_response(provider, payload, len(documents))
    # TEI không nhận top_n và trả điểm của mọi đoạn.
    return sorted(ranked, key=lambda item: -item[1])[:top_n] if provider == "tei" else ranked


def build_rerank_request(
    *,
    provider: str,
    base_url: str | None,
    model: str | None,
    api_key: str | None,
    query: str,
    documents: list[str],
    top_n: int,
) -> tuple[str, dict, dict]:
    """(url, headers, body) theo định dạng của từng dịch vụ; cấu hình thiếu/sai thì ``RerankAPIError``."""
    if provider not in API_RERANK_PROVIDERS:
        raise RerankAPIError("unsupported_provider")
    if not model:
        raise RerankAPIError("missing_config")
    if provider in KEY_REQUIRED_RERANK_PROVIDERS and not api_key:
        raise RerankAPIError("missing_api_key")
    if provider in FIXED_RERANK_URLS:
        url = FIXED_RERANK_URLS[provider]
    else:
        if not base_url:
            raise RerankAPIError("missing_config")
        try:
            # Kiểm lại mỗi lần gọi: allowlist có thể đã bị thu hẹp sau khi lưu cấu hình.
            validate_llm_url(base_url)
        except ConfigValidationError:
            raise RerankAPIError("url_not_allowed") from None
        url = qwen_rerank_url(base_url) if provider == "qwen" else f"{base_url.rstrip('/')}/rerank"

    headers = {"Content-Type": "application/json"}
    if provider == "pinecone":
        headers["Api-Key"] = api_key
        headers["X-Pinecone-Api-Version"] = PINECONE_API_VERSION
    elif api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    if provider == "tei":
        body: dict[str, Any] = {"query": query, "texts": documents}
    elif provider == "voyage":
        body = {"model": model, "query": query, "documents": documents, "top_k": top_n}
    elif provider == "pinecone":
        body = {
            "model": model,
            "query": query,
            "documents": [{"text": text} for text in documents],
            "top_n": top_n,
            "return_documents": False,
        }
    elif provider == "qwen":
        body = {
            "model": model,
            "input": {"query": query, "documents": documents},
            "parameters": {"top_n": top_n, "return_documents": False},
        }
    else:
        body = {"model": model, "query": query, "documents": documents, "top_n": top_n}
        if provider == "jina":
            body["return_documents"] = False
    return url, headers, body


def qwen_rerank_url(base_url: str) -> str:
    """URL rerank native của DashScope từ Base URL admin nhập.

    Nhận ``https://<host>/api/v1`` (dạng Base URL trong tài liệu Model Studio), chỉ origin
    (tự thêm ``/api/v1``) hoặc URL đầy đủ đã chép từ tài liệu.
    """
    base = base_url.strip().rstrip("/")
    if base.endswith(QWEN_RERANK_PATH):
        return base
    if not urlsplit(base).path:
        base = f"{base}/api/v1"
    return f"{base}{QWEN_RERANK_PATH}"


def parse_rerank_response(provider: str, payload: Any, count: int) -> list[tuple[int, float]]:
    """``[(index, điểm)]`` từ response; sai định dạng thì ``RerankAPIError``.

    Cohere, Jina, ``rerank_api``: ``results[].relevance_score``; Voyage: ``data[].relevance_score``;
    Pinecone: ``data[].score``; TEI: mảng ``[{index, score}]``; Qwen: ``output.results[].relevance_score``.
    """
    if provider == "tei":
        results = payload
    elif provider == "qwen":
        output = payload.get("output") if isinstance(payload, dict) else None
        results = output.get("results") if isinstance(output, dict) else None
    elif isinstance(payload, dict):
        results = payload.get("data" if provider in ("voyage", "pinecone") else "results")
    else:
        results = None
    if not isinstance(results, list) or not results:
        raise RerankAPIError("invalid_response")
    score_field = "score" if provider in ("pinecone", "tei") else "relevance_score"
    ranked: list[tuple[int, float]] = []
    seen: set[int] = set()
    for result in results:
        index = result.get("index") if isinstance(result, dict) else None
        score = result.get(score_field) if isinstance(result, dict) else None
        if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < count or index in seen:
            raise RerankAPIError("invalid_index")
        if not isinstance(score, (int, float)) or isinstance(score, bool) or not math.isfinite(score):
            raise RerankAPIError("invalid_score")
        seen.add(index)
        ranked.append((index, float(score)))
    return ranked


def _log_fallback(provider: str, exc: Exception) -> None:
    """Cảnh báo khi quay về heuristic (D-04/D-05): chỉ provider, mô hình, host và loại lỗi."""
    reason = exc.reason if isinstance(exc, RerankAPIError) else type(exc).__name__
    host = None
    url = FIXED_RERANK_URLS.get(provider) or (
        settings.reranker_base_url if provider in BASE_URL_RERANK_PROVIDERS else None
    )
    if url:
        try:
            parts = urlsplit(url)
            host = parts.hostname
            if host and parts.port:
                host = f"{host}:{parts.port}"
        except ValueError:
            host = "invalid"
    logger.warning(
        "Reranker %s (model=%s, host=%s) lỗi: %s. Dùng heuristic cho câu hỏi này.",
        provider,
        settings.reranker_model,
        host or "-",
        reason,
    )


def heuristic_rerank(query: str, contexts: list[dict], top_k: int) -> list[dict]:
    """Rescore candidates from vector, BM25 and query-term coverage signals."""
    vector_scores = _normalize([context.get("vector_score") for context in contexts])
    bm25_scores = _normalize([context.get("bm25_score") for context in contexts])
    # Câu gõ thiếu dấu (BM25 đã xếp theo chỉ mục bỏ dấu, kể cả thiếu một phần) hoặc không dấu:
    # so term trên dạng bỏ dấu để "hoc phi" phủ được "học phí".
    # Cùng hàm tách từ với BM25 (app.retrieval.tokenization) nên "độ phủ từ khóa" đo đúng
    # không gian từ của chỉ mục: từ ghép được cộng điểm riêng.
    folded = not has_accents(query) or any(context.get("bm25_index") == "folded" for context in contexts)
    tokenize = folded_terms if folded else accented_terms
    query_terms = set(tokenize(query))
    reranked: list[dict] = []

    for index, context in enumerate(contexts):
        searchable_text = " ".join(
            str(context.get(field) or "")
            for field in ("heading", "section_path", "text")
        )
        document_terms = set(tokenize(searchable_text))
        term_coverage = len(query_terms & document_terms) / max(len(query_terms), 1)
        rerank_score = (
            settings.reranker_vector_weight * vector_scores[index]
            + settings.reranker_bm25_weight * bm25_scores[index]
            + settings.reranker_lexical_weight * term_coverage
        )
        item = context.copy()
        item["rrf_score"] = context.get("score")
        item["rerank_score"] = rerank_score
        item["score"] = rerank_score
        reranked.append(item)

    reranked.sort(key=lambda item: -item["rerank_score"])
    return reranked[:top_k]


def _normalize(values: list[object]) -> list[float]:
    numeric = [float(value) if value is not None else 0.0 for value in values]
    minimum = min(numeric, default=0.0)
    maximum = max(numeric, default=0.0)
    if maximum == minimum:
        return [1.0 if value > 0 else 0.0 for value in numeric]
    return [(value - minimum) / (maximum - minimum) for value in numeric]
