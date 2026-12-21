import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from app.core.config import settings
from app.embeddings import EmbeddingModel, embed_signed, runtime_embedding_model
from app.retrieval.audience import (
    AudienceTarget,
    annotate,
    has_mismatch,
    make_audience_loader,
    prioritize,
    prioritized_cut,
)
from app.retrieval.bm25 import BM25Search
from app.retrieval.hybrid import reciprocal_rank_fusion
from app.retrieval.parent_child import collapse_parent_results
from app.retrieval.priority import official_loader
from app.vectordb import VectorStore, create_vector_store

logger = logging.getLogger(__name__)


class Retriever:
    def __init__(
        self,
        embedding_model: EmbeddingModel | None = None,
        vector_store: VectorStore | None = None,
        keyword_search: BM25Search | None = None,
        session_factory: Callable[[], object] | None = None,
        audience_loader: Callable[[list[dict]], dict[str, list[dict]]] | None = None,
        official_annotator: Callable[[list[dict]], list[dict]] | None = None,
    ) -> None:
        self.embedding_model = embedding_model or runtime_embedding_model
        self.vector_store = vector_store or create_vector_store()
        self.keyword_search = keyword_search or BM25Search()
        # QT4: nạp `audiences` cho tập ứng viên qua session của vector store (một truy vấn mỗi
        # lượt retrieve). Fake store trong test không có `session_factory` → không nạp.
        factory = session_factory or getattr(self.vector_store, "session_factory", None)
        self.audience_loader = audience_loader or (
            make_audience_loader(factory) if factory is not None else None
        )
        # A1: cờ văn bản chính thức gắn theo lô sau khi có kết quả, không join vào truy vấn vector.
        self.official_annotator = official_annotator or (
            _make_official_annotator(factory) if factory is not None else None
        )

    def retrieve(
        self,
        query: str,
        top_k: int = 4,
        dataset_ids: list[str] | None = None,
        audience: AudienceTarget | None = None,
        mode: str | None = None,
    ) -> list[dict]:
        candidate_count = max(top_k, top_k * settings.hybrid_candidate_multiplier)
        # RETRIEVAL_MODE (Bảng 2.25): vector | bm25 | hybrid; nhánh bị tắt trả rỗng. ``mode`` ghi
        # đè cho riêng lượt này (RAG cơ bản ở màn Thử câu hỏi), không đổi cấu hình dùng chung.
        mode = mode or settings.retrieval_mode
        vector_results: list[dict] = []
        keyword_results: list[dict] = []
        if mode == "vector":
            vector_results = self._vector_search(query, candidate_count, dataset_ids)
        elif mode == "bm25":
            keyword_results = self.keyword_search.search(query, top_k=candidate_count, dataset_ids=dataset_ids)
        elif settings.retrieval_parallel_enabled:
            # BM25 tính điểm trên CPU trong lúc nhánh vector chờ embedding và Postgres: thời gian
            # nhánh ngắn hơn bị nhánh dài hơn che đi. Lỗi của nhánh nào vẫn ném ra ở đây như cũ.
            with ThreadPoolExecutor(max_workers=1) as executor:
                keyword_future = executor.submit(
                    self.keyword_search.search, query, top_k=candidate_count, dataset_ids=dataset_ids
                )
                vector_results = self._vector_search(query, candidate_count, dataset_ids)
                keyword_results = keyword_future.result()
        else:
            vector_results = self._vector_search(query, candidate_count, dataset_ids)
            keyword_results = self.keyword_search.search(query, top_k=candidate_count, dataset_ids=dataset_ids)
        fused_children = reciprocal_rank_fusion(
            vector_results,
            keyword_results,
            top_k=candidate_count,
            vector_weight=_vector_weight(keyword_results),
            rank_constant=settings.hybrid_rrf_k,
        )
        # A1: gắn cờ văn bản chính thức bằng một truy vấn theo lô cho cả lượt (không join vào
        # truy vấn vector, để query plan HNSW của đường nhanh không đổi). Gắn trước khi cắt top_k
        # để ưu tiên còn kéo được đoạn chính thức từ hạng ngoài top_k vào.
        _annotate_official(fused_children, self.official_annotator)
        # Không có đích so khớp hoặc cờ tắt: không truy vấn `audiences` (AC-05), nhưng vẫn ưu tiên
        # văn bản chính thức. Cắt top_k **trước** rồi mới ưu tiên: ưu tiên chỉ đổi thứ tự, không
        # lọc (ticket 09 — đoạn không chính thức vẫn còn và vẫn được dùng khi không có đoạn chính
        # thức phù hợp). Làm ngược lại thì một đoạn không chính thức hạng 1 bị loại hẳn khỏi kết
        # quả, đúng cái spec cấm, và làm sai cả hit@k của bộ đánh giá truy xuất.
        if audience is None or not settings.audience_priority_enabled:
            collapsed = collapse_parent_results(fused_children, top_k=len(fused_children))
            return prioritize(collapsed[:top_k])

        # Có đích: gộp hết ứng viên trước, gắn mức khớp đối tượng rồi mới cắt top_k, để đoạn
        # đúng khóa/ngành ở hạng ngoài top_k vẫn được kéo vào khi có đoạn sai đối tượng.
        collapsed = collapse_parent_results(fused_children, top_k=len(fused_children))
        _annotate_audience(collapsed, self.audience_loader, audience)
        if has_mismatch(collapsed):
            # Đối tượng áp dụng được phép kéo đoạn đúng khóa từ ngoài top_k vào (Q-5, Q-8); văn
            # bản chính thức chỉ đổi thứ tự sau khi đã cắt.
            return prioritized_cut(collapsed, top_k)
        # Không có đoạn sai đối tượng: cắt top_k rồi ưu tiên, để tập đoạn không đổi.
        return prioritize(collapsed[:top_k])

    def _vector_search(self, query: str, top_k: int, dataset_ids: list[str] | None) -> list[dict]:
        vectors, signature = embed_signed(self.embedding_model, [query], query=True)
        # Chỉ so với vector của cùng mô hình (D-02): đoạn chưa nhúng lại sau khi đổi mô hình
        # chỉ còn được tìm bằng BM25. Mô hình không có chữ ký (fake trong test) thì không lọc.
        search_options = {"embedding_signature": signature} if signature is not None else {}
        return self.vector_store.search(vectors[0], top_k=top_k, dataset_ids=dataset_ids, **search_options)


def _annotate_official(
    contexts: list[dict],
    annotator: Callable[[list[dict]], list[dict]] | None,
) -> None:
    """Gắn ``is_official`` cho tập ứng viên; lỗi DB thì bỏ qua ưu tiên văn bản chính thức lượt này."""
    if not contexts or annotator is None:
        return
    try:
        annotator(contexts)
    except Exception:  # noqa: BLE001 - truy xuất vẫn phải chạy khi không đọc được cờ tài liệu
        logger.warning("Không đọc được cờ văn bản chính thức; bỏ qua ưu tiên văn bản lượt này.")


def _make_official_annotator(
    factory: Callable[[], object] | None,
) -> Callable[[list[dict]], list[dict]] | None:
    """Bộ gắn cờ chính thức mặc định: mở một session cho mỗi lượt truy xuất, một truy vấn."""
    if factory is None:
        return None

    def fetch(document_ids: list[str]) -> dict[str, bool]:
        from app.db.repositories import get_document_official_flags

        with factory() as session:  # type: ignore[union-attr]
            return get_document_official_flags(session, document_ids)

    return official_loader(fetch)


def _annotate_audience(
    contexts: list[dict],
    loader: Callable[[list[dict]], dict[str, list[dict]]] | None,
    target: AudienceTarget,
) -> None:
    """Gắn ``audience_match``/``audiences``; lỗi DB thì coi như kho chưa có dữ liệu đối tượng."""
    if not contexts:
        # Không có đoạn nào thì không có gì để gắn; đừng mượn kết nối DB cho một lượt rỗng.
        return
    rows_by_document: dict[str, list[dict]] = {}
    if loader is not None:
        try:
            rows_by_document = loader(contexts)
        except Exception:  # noqa: BLE001 - truy xuất vẫn phải chạy khi bảng audiences lỗi
            logger.warning("Không đọc được bảng audiences; bỏ qua ưu tiên khóa, ngành lượt này.")
            rows_by_document = {}
    annotate(contexts, rows_by_document, target)


def _vector_weight(keyword_results: list[dict]) -> float:
    """BM25 xếp theo chỉ mục bỏ dấu (câu thiếu dấu) thì dùng trọng số vector riêng nếu đặt."""
    folded = bool(keyword_results) and keyword_results[0].get("bm25_index") == "folded"
    if folded and settings.hybrid_folded_vector_weight is not None:
        return settings.hybrid_folded_vector_weight
    return settings.hybrid_vector_weight


retriever = Retriever()
