from __future__ import annotations

import logging
import math
from threading import RLock

from rank_bm25 import BM25Okapi
from sqlalchemy import select

from app.core.config import settings
from app.db.models import Chunk, Document
from app.db.session import SessionLocal
from app.guardrails.normalization import strip_accents
from app.ingestion.legal_units import copy_legal_metadata
from app.retrieval.tokenization import (
    accented_terms,
    accented_terms_from_tokenized,
    folded_terms,
    segmentation_enabled,
)
from app.retrieval.validity import (
    INACTIVE_DOCUMENT_STATUSES,
    is_document_valid,
    today_vn,
)

logger = logging.getLogger(__name__)

_cache_generation = 0
_generation_lock = RLock()


def invalidate_bm25_cache() -> None:
    """Mark all in-memory BM25 indexes stale after the knowledge base changes."""
    global _cache_generation
    with _generation_lock:
        _cache_generation += 1


class BM25Search:
    """Keyword retrieval backed by a lazily built, reusable in-memory index.

    Hai chỉ mục trên cùng snapshot: có dấu (token ``casefold``) và bỏ dấu (token qua
    ``strip_accents``). Câu được coi là thiếu dấu khi có chữ không dấu mà kho chỉ chứa ở
    dạng có dấu (``hoc``, ``phi``: có trong chỉ mục bỏ dấu, không có trong chỉ mục có dấu);
    câu thiếu dấu, kể cả thiếu một phần, xếp theo chỉ mục bỏ dấu, mọi câu khác xếp theo chỉ
    mục có dấu như trước. Không dùng một chỉ mục bỏ dấu duy nhất vì bỏ dấu gộp các từ khác
    nghĩa (``học viện``/``học viên``) và đổi điểm của mọi câu có dấu.

    Token của hai chỉ mục do ``app.retrieval.tokenization`` quyết định (A1): chỉ mục có dấu
    tách từ tiếng Việt và lưu **cả từ ghép lẫn âm tiết** của nó (``học phần`` →
    ``học_phần``, ``học``, ``phần``), nên "học phần" là một token riêng mà câu tách khác vẫn
    khớp nhờ âm tiết; chỉ mục bỏ dấu giữ cách tách theo âm tiết. Văn bản đã tách sẵn nằm ở
    cột ``chunks.tokenized_text``; đoạn chưa có giá trị (kho cũ) được tách lúc dựng chỉ mục.

    Mỗi kết quả có ``bm25_norm_score`` (luôn theo chỉ mục có dấu), ``bm25_folded_norm_score``
    (chỉ mục bỏ dấu, ``None`` khi không dùng) và ``bm25_index`` (chỉ mục quyết định thứ hạng,
    ``accented`` hoặc ``folded``); ``score`` là điểm thô của chỉ mục đó.
    """

    def __init__(self) -> None:
        self._lock = RLock()
        # Khoá riêng cho lần dựng lại chỉ mục, để chỉ một luồng đọc DB và token hoá cả kho.
        self._rebuild_lock = RLock()
        self._generation = -1
        # Chiến lược chia đoạn của snapshot; đổi CHUNK_STRATEGY lúc chạy thì dựng lại.
        self._strategy: str | None = None
        # Trạng thái cờ tách từ lúc dựng chỉ mục: bật/tắt không cần restart, lần tìm sau dựng lại.
        self._segmentation: bool | None = None
        self._chunks: list[dict] = []
        self._scorer: BM25Okapi | None = None
        self._folded_scorer: BM25Okapi | None = None

    def search(self, query: str, top_k: int, dataset_ids: list[str] | None = None) -> list[dict]:
        if top_k <= 0:
            return []

        query_terms = accented_terms(query)
        if not query_terms:
            return []

        # Dựng lại chỉ mục (nếu cần) trước, ngoài khóa đọc.
        self._ensure_index()
        # Chỉ chụp ảnh chỉ mục trong khóa rồi nhả khóa ngay: truy vấn DB trạng thái tài liệu và
        # tính điểm là việc của **riêng lượt này**, nếu giữ khóa suốt thì mọi lượt chat đồng thời
        # phải xếp hàng sau một truy vấn DB (một lượt chậm làm nghẽn cả tiến trình). Ảnh chụp là
        # danh sách bất biến và các scorer chỉ đọc, nên nhiều lượt tính điểm song song an toàn;
        # lượt dựng lại chỉ mục thay tham chiếu chứ không sửa danh sách đang được đọc.
        with self._lock:
            scorer, folded_scorer = self._scorer, self._folded_scorer
            chunks = self._chunks
        if scorer is None:
            return []

        # Lọc dataset trước khi cắt top_k; snapshot đã chỉ chứa dataset đang bật.
        # Trạng thái tài liệu xét lại lúc tìm (QT3): xóa mềm một tài liệu phải có hiệu lực
        # ngay, không chờ tới lần dựng lại chỉ mục kế tiếp (người dùng mở hội thoại cũ, hoặc
        # hỏi câu mới, ngay sau khi quản trị viên xóa). Hạn tài liệu cũng xét lúc tìm.
        today = today_vn()
        inactive = self._inactive_document_ids(chunks)
        candidates = [
            c
            for c in chunks
            if is_document_valid(c.get("document_status"), c.get("expiry_date"), today)
            and c.get("document_id") not in inactive
        ]
        if dataset_ids is not None:
            wanted = set(dataset_ids)
            candidates = [c for c in candidates if c.get("dataset_id") in wanted]
        if not candidates:
            return []
        # Tính điểm trên toàn index rồi lọc theo dataset để giữ IDF ổn định,
        # sau đó cắt top_k trong tập được phép.
        accented_scores, accented_bound = _score_all(scorer, chunks, query_terms)
        ranked = _rank(candidates, accented_scores)
        index = "accented"
        folded_scores: dict | None = None
        folded_bound = 0.0
        if _missing_accents(scorer, folded_scorer, query_terms):
            folded_scores, folded_bound = _score_all(folded_scorer, chunks, folded_terms(query))
            ranked = _rank(candidates, folded_scores)
            index = "folded"

        results: list[dict] = []
        for chunk, score in ranked[:top_k]:
            chunk_id = chunk.get("chunk_id")
            result = chunk.copy()
            result["score"] = score
            result["bm25_norm_score"] = normalize_bm25_score(
                accented_scores.get(chunk_id, 0.0), accented_bound
            )
            result["bm25_folded_norm_score"] = (
                normalize_bm25_score(folded_scores.get(chunk_id, 0.0), folded_bound)
                if folded_scores is not None
                else None
            )
            result["bm25_index"] = index
            results.append(result)
        return results

    def _inactive_document_ids(self, chunks: list[dict]) -> set[str]:
        """Tài liệu đã bị thay, đã xóa mềm hoặc đã quá hạn tính tới hôm nay.

        Đọc lại từ DB mỗi lượt tìm vì chỉ mục BM25 dựng từ ảnh chụp trong bộ nhớ: nếu chỉ lọc lúc
        dựng, tài liệu vừa xóa mềm vẫn được trích dẫn cho tới lần hủy chỉ mục kế tiếp. Chỉ hỏi trạng
        thái của tài liệu **có trong chỉ mục** (không quét cả bảng): tài liệu ngoài chỉ mục vốn
        không trả về được nên không cần biết trạng thái. Bỏ qua lỗi DB thì dùng ảnh chụp lúc dựng.

        Nhận ``chunks`` của lượt tìm (ảnh chụp lấy trong khóa, ngắn) để hàm này chạy **ngoài** khóa
        của ``search``: truy vấn DB không được giữ khóa chỉ mục.
        """
        document_ids = {str(chunk["document_id"]) for chunk in chunks if chunk.get("document_id")}
        if not document_ids:
            return set()
        today = today_vn()
        try:
            with SessionLocal() as session:
                rows = session.execute(
                    select(Document.id, Document.status, Document.expiry_date).where(
                        Document.id.in_(document_ids)
                    )
                ).all()
        except Exception:  # noqa: BLE001 - truy xuất vẫn phải chạy khi DB không đọc được
            logger.warning("Không đọc được trạng thái tài liệu; chỉ mục dùng ảnh chụp lúc dựng.")
            return set()
        return {
            str(document_id)
            for document_id, status, expiry_date in rows
            if not is_document_valid(status, expiry_date, today)
        }

    def _ensure_index(self) -> None:
        """Build once; rebuild after ingestion invalidates the cache, the chunk strategy or the
        segmentation flag changes.

        Dựng chỉ mục (đọc DB + token hoá cả kho) chạy dưới ``_rebuild_lock``, **không** dưới
        ``_lock``: chỉ một luồng dựng lại, nhưng các lượt tìm khác vẫn đọc được ảnh chụp cũ trong
        lúc chờ, thay vì xếp hàng sau một lần dựng chỉ mục. Kết quả công bố dưới ``_lock`` bằng
        một phép gán, nên lượt đọc luôn thấy ảnh chụp hoàn chỉnh.
        """
        strategy = settings.chunk_strategy
        segmentation = settings.bm25_segmentation_enabled
        if self._is_current(strategy, segmentation):
            return

        with self._rebuild_lock:
            # Luồng khác có thể vừa dựng xong trong lúc ta chờ khoá.
            if self._is_current(strategy, segmentation):
                return
            with _generation_lock:
                current_generation = _cache_generation

            chunks = self._load_chunks()
            documents = [chunk.get("search_text") or chunk["text"] for chunk in chunks]
            scorer = (
                BM25Okapi([self._accented_document_terms(chunk, text) for chunk, text in zip(chunks, documents)])
                if documents
                else None
            )
            folded_scorer = (
                BM25Okapi([folded_terms(text) for text in documents]) if documents else None
            )
            with self._lock:
                self._chunks = chunks
                self._scorer = scorer
                self._folded_scorer = folded_scorer
                self._generation = current_generation
                self._strategy = strategy
                self._segmentation = segmentation

    def _is_current(self, strategy: str, segmentation: bool) -> bool:
        with _generation_lock:
            current_generation = _cache_generation
        return (
            self._generation == current_generation
            and self._strategy == strategy
            and self._segmentation == segmentation
        )

    @staticmethod
    def _accented_document_terms(chunk: dict, search_text: str) -> list[str]:
        """Token chỉ mục có dấu của một đoạn: dùng ``tokenized_text`` đã lưu, trống thì tách tại chỗ.

        Tắt ``BM25_SEGMENTATION_ENABLED`` thì **bỏ qua** cột ``tokenized_text``: cột đó giữ kết
        quả tách từ của lần nạp trước, nên dùng nó lúc cờ tắt là dựng chỉ mục bằng token đã tách
        từ còn câu hỏi thì tách theo khoảng trắng — hai bên ở hai không gian token khác nhau.
        Bảng 3.5.3 đo "tắt" bằng đúng cách tách cũ, nên phải tách lại tại chỗ.
        """
        stored = chunk.get("tokenized_text")
        if segmentation_enabled() and stored and str(stored).strip():
            return accented_terms_from_tokenized(str(stored))
        return accented_terms(search_text)

    @staticmethod
    def _load_chunks(strategy: str | None = None) -> list[dict]:
        """Load detached snapshots of one chunk strategy so the cache does not retain a DB session.

        ``strategy`` mặc định là ``CHUNK_STRATEGY`` đang chạy.
        """
        strategy = strategy or settings.chunk_strategy
        with SessionLocal() as session:
            from app.db.models import Dataset, Document

            rows = session.execute(
                select(Chunk, Document.dataset_id, Document.expiry_date, Document.status)
                .join(Document, Chunk.document_id == Document.id)
                .join(Dataset, Document.dataset_id == Dataset.id)
                .where(Dataset.enabled.is_(True))
                .where(Document.status.not_in(INACTIVE_DOCUMENT_STATUSES))
                .where(Chunk.chunk_strategy == strategy)
                .order_by(Chunk.chunk_index)
            ).all()

        snapshots: list[dict] = []
        for chunk, dataset_id, expiry_date, status in rows:
            metadata = chunk.chunk_metadata or {}
            snapshot = {
                "source": metadata.get("source", ""),
                "source_name": metadata.get("source_name", ""),
                "document_id": chunk.document_id,
                "dataset_id": dataset_id,
                "expiry_date": expiry_date,
                # Trạng thái lúc dựng; ``search`` lọc lại theo DB để xóa mềm có hiệu lực ngay.
                "document_status": status,
                "chunk_id": chunk.id,
                "heading": metadata.get("heading", ""),
                "heading_level": metadata.get("heading_level"),
                "section_path": metadata.get("section_path", ""),
                "chunk_index": chunk.chunk_index,
                "text": chunk.text,
                "search_text": chunk.search_text or chunk.text,
                # Kết quả tách từ đã lưu lúc chia đoạn; rỗng với kho nạp trước A1.
                "tokenized_text": chunk.tokenized_text or "",
                "parent_id": metadata.get("parent_id", chunk.id),
                "parent_index": metadata.get("parent_index", chunk.chunk_index),
                "child_index": metadata.get("child_index", 0),
                "parent_text": metadata.get("parent_text", chunk.text),
                "chunk_type": metadata.get("chunk_type", "child"),
                "chunk_strategy": chunk.chunk_strategy,
                "start_offset": chunk.start_offset,
                "end_offset": chunk.end_offset,
            }
            snapshots.append(copy_legal_metadata(metadata, snapshot))
        return snapshots


def _missing_accents(
    scorer: BM25Okapi | None,
    folded_scorer: BM25Okapi | None,
    query_terms: list[str],
) -> bool:
    """Có chữ không dấu chỉ xuất hiện trong kho ở dạng có dấu (câu gõ thiếu dấu)."""
    if scorer is None or folded_scorer is None:
        return False
    accented_vocabulary = scorer.idf
    folded_vocabulary = folded_scorer.idf
    return any(
        term not in accented_vocabulary and term in folded_vocabulary and strip_accents(term) == term
        for term in query_terms
    )


def _score_all(
    scorer: BM25Okapi | None,
    chunks: list[dict],
    query_terms: list[str],
) -> tuple[dict, float]:
    """Điểm thô > 0 theo chunk_id trên toàn index và cận trên của query."""
    if scorer is None:
        return {}, 0.0
    scores = scorer.get_scores(query_terms)
    by_id = {chunks[i].get("chunk_id"): float(score) for i, score in enumerate(scores) if score > 0}
    return by_id, _score_upper_bound(scorer, query_terms)


def _rank(candidates: list[dict], scores: dict) -> list[tuple[dict, float]]:
    ranked = [
        (chunk, scores[chunk.get("chunk_id")])
        for chunk in candidates
        if chunk.get("chunk_id") in scores
    ]
    ranked.sort(key=lambda item: (-item[1], item[0].get("chunk_index", 0)))
    return ranked


def rank_bm25(query: str, documents: list[str], top_k: int) -> list[tuple[int, float]]:
    """Rank document indexes with rank-bm25's Okapi BM25 implementation.

    Dùng đúng hàm tách từ của chỉ mục có dấu để kết quả so sánh được với ``BM25Search``.
    """
    query_terms = accented_terms(query)
    tokenized_documents = [accented_terms(document) for document in documents]
    if not query_terms or not tokenized_documents or top_k <= 0:
        return []

    scorer = BM25Okapi(tokenized_documents)
    scores = scorer.get_scores(query_terms)
    ranked = [(index, float(score)) for index, score in enumerate(scores) if score > 0]
    ranked.sort(key=lambda item: (-item[1], item[0]))
    return ranked[:top_k]


def normalize_bm25_score(score: float, upper_bound: float) -> float:
    """Đưa điểm BM25 thô về [0, 1] bằng cận trên lý thuyết của chính query."""
    if upper_bound <= 0:
        return 0.0
    return max(0.0, min(1.0, float(score) / upper_bound))


def _score_upper_bound(scorer: BM25Okapi, query_terms: list[str]) -> float:
    """Cận trên BM25 Okapi của query: Σ idf(t)·(k1 + 1) khi tf → ∞ ở mọi term.

    Cộng theo từng token kể cả token lặp, đúng như ``BM25Okapi.get_scores``, nên
    điểm thô không bao giờ vượt cận này. Term không có trong kho được tính với
    idf của df = 1: query nhắc tới thứ kho không có thì điểm chuẩn hóa thấp, thay
    vì được bỏ qua như trong điểm thô. Điểm chuẩn hóa vì vậy chủ yếu đo mức độ chunk
    phủ các term của query (có trọng số idf); độ dài query và kích thước kho vẫn ảnh
    hưởng qua tỉ lệ idf giữa các term nhưng ít hơn nhiều so với điểm thô.
    """
    # Cùng công thức và sàn epsilon như BM25Okapi._calc_idf để kho rất nhỏ không ra idf âm.
    unseen_idf = max(
        math.log(scorer.corpus_size - 1 + 0.5) - math.log(1 + 0.5),
        scorer.epsilon * scorer.average_idf,
    )
    total_idf = sum(scorer.idf.get(term, unseen_idf) for term in query_terms)
    return total_idf * (scorer.k1 + 1)
