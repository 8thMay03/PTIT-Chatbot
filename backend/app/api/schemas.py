from datetime import date, datetime
from typing import Literal

from pydantic import (
    BaseModel,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    field_validator,
)
from pydantic_core import PydanticCustomError

from app.core import user_auth
from app.core.config import settings


class SourceAudience(BaseModel):
    cohort: str | None = None
    major: str | None = None


class Source(BaseModel):
    citation_id: int
    chunk_id: str | None = None
    document_id: str | None = None
    # Tên văn bản, ngày ban hành lấy từ documents (Bảng 3); đoạn trích để xem đoạn gốc (CN03).
    document_title: str | None = None
    issued_date: str | None = None
    is_official: bool | None = None
    audiences: list[SourceAudience] = Field(default_factory=list)
    excerpt: str | None = None
    source_name: str
    heading: str | None = None
    section_path: str | None = None
    article: str | None = None
    clauses: list[str] = Field(default_factory=list)
    points: list[str] = Field(default_factory=list)
    locator: str | None = None


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None
    user_id: str | None = None
    top_k: int | None = None
    # Mức suy luận khi sinh câu trả lời (`app.llm.REASONING_EFFORTS`); bỏ trống thì model tự quyết.
    reasoning_effort: Literal["low", "medium", "high"] | None = None

    @field_validator("message")
    @classmethod
    def validate_message_length(cls, value: str) -> str:
        # Đếm nguyên chuỗi gửi lên (cả khoảng trắng) để chặn cả payload toàn khoảng trắng.
        max_chars = settings.chat_message_max_chars
        if len(value) > max_chars:
            raise PydanticCustomError(
                "message_too_long",
                "Câu hỏi quá dài (tối đa {max} ký tự).",
                {"max": max_chars},
            )
        return value

    @field_validator("top_k")
    @classmethod
    def validate_top_k(cls, value: int | None) -> int | None:
        if value is not None:
            max_limit = getattr(settings, "retrieval_max_top_k", 10)
            if value < 1 or value > max_limit:
                raise ValueError(f"top_k must be between 1 and {max_limit}")
        return value

    @property
    def effective_top_k(self) -> int:
        if self.top_k is not None:
            return self.top_k
        return getattr(settings, "retrieval_default_top_k", 4)


class ChatResponse(BaseModel):
    conversation_id: str
    answer: str
    sources: list[Source]


class RetrievalTestRequest(BaseModel):
    query: str
    top_k: int | None = None
    similarity_threshold: float | None = None
    vector_similarity_weight: float | None = None
    rerank_model: str | None = None
    use_knowledge_graph: bool = False
    cross_language_search: str | None = None
    meta_data: str | None = None
    dataset_ids: list[str] | None = None
    # Màn Thử câu hỏi: chạy RAG cải tiến (cấu hình đã lưu) hoặc RAG cơ bản (chỉ vector) để so sánh.
    pipeline: Literal["improved", "basic"] = "improved"
    # Gọi LLM sinh câu trả lời để xem nguồn trích dẫn và thời gian phản hồi trọn lượt.
    generate_answer: bool = False


class IngestResponse(BaseModel):
    documents: int
    chunks: int
    collection: str


class ChunkAllResponse(IngestResponse):
    # Documents without a stored parse result (indexed before parse/chunk were split).
    skipped: int = 0


class DocumentItem(BaseModel):
    id: str
    dataset_id: str | None = None
    title: str
    file_name: str
    source_path: str
    file_type: str | None = None
    status: str = "active"
    markdown_edited: bool = False
    parsed_at: datetime | None = None
    chunk_count: int = 0
    # Đoạn chưa có vector của mô hình nhúng đang chạy: chỉ tìm được bằng BM25 tới khi nhúng lại.
    stale_chunk_count: int = 0
    size_bytes: int | None = None
    # Metadata nghiệp vụ mục 2.6 (bảng documents, audiences) cho danh sách tài liệu UC07.
    source: str | None = None
    is_official: bool = False
    is_scanned: bool = False
    issued_date: date | None = None
    expiry_date: date | None = None
    version: int = 1
    supersedes_id: str | None = None
    audiences: list[dict] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DocumentDetail(DocumentItem):
    preview: str | None = None
    full_text: str | None = None


class EmbedJobResult(BaseModel):
    """Kết quả job nhúng lại: số tài liệu/đoạn đã ghi vector, số đoạn bỏ qua (đã đổi nội dung)."""

    documents: int = 0
    chunks: int = 0
    skipped: int = 0


class GraphJobResult(BaseModel):
    """Kết quả job cập nhật đồ thị: số quan hệ đã ghi cho tài liệu."""

    relations: int = 0


class ParseJobItem(BaseModel):
    """Progress and result of a background parse, embed or graph run (see ``kind``)."""

    id: str
    kind: str
    status: str
    document_id: str | None = None
    dataset_id: str | None = None
    file_name: str | None = None
    parser_name: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    result: DocumentItem | EmbedJobResult | GraphJobResult | None = None
    progress: int = 0
    progress_message: str | None = None


class ParseJobListResponse(BaseModel):
    jobs: list[ParseJobItem]


# Large handbooks parse to a few hundred thousand characters; the cap only rejects abuse.
MAX_MARKDOWN_CHARS = 5_000_000


class DocumentMarkdown(BaseModel):
    document_id: str
    text: str
    content_hash: str
    status: str
    parsed_at: datetime | None = None
    markdown_edited: bool = False


class UpdateMarkdownRequest(BaseModel):
    text: str = Field(max_length=MAX_MARKDOWN_CHARS)
    # content_hash the editor started from; a mismatch means someone else changed it.
    base_hash: str | None = None

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Markdown không được để trống.")
        return value


class ChunkItem(BaseModel):
    id: str
    document_id: str
    chunk_index: int
    text: str
    token_count: int | None = None
    chunk_metadata: dict | None = None
    # Cột chunks mục 2.6 cho màn các đoạn đã chia (UC07 b7).
    chunk_strategy: str | None = None
    # Vị trí [start, end) trong văn bản đã trích xuất (documents.extracted_text).
    start_offset: int | None = None
    end_offset: int | None = None
    section_path: str | None = None
    academic_year: str | None = None
    expiry_date: date | None = None
    created_at: datetime | None = None


class DocumentChunksResponse(BaseModel):
    total: int
    chunks: list[ChunkItem]
    # Số đoạn theo cách chia (legal / fixed), UC07 b4.
    strategy_counts: dict[str, int] = Field(default_factory=dict)


class DocumentListResponse(BaseModel):
    documents: list[DocumentItem]


class DocumentDeleteResponse(BaseModel):
    id: str
    deleted: bool = True


class DatasetItem(BaseModel):
    id: str
    name: str
    description: str | None = None
    enabled: bool = True
    # Phòng ban phụ trách, liên hệ, nhóm mặc định (QT2); "" khi dữ liệu cũ chưa nhập phòng ban.
    department: str = ""
    contact: str | None = None
    is_default: bool = False
    document_count: int = 0
    # Số đoạn bộ ``legal``.
    chunk_count: int = 0
    pending_count: int = 0
    # Tài liệu/đoạn chưa có vector của mô hình nhúng đang chạy.
    stale_document_count: int = 0
    stale_chunk_count: int = 0
    size_bytes: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DatasetListResponse(BaseModel):
    datasets: list[DatasetItem]


def _required_department(value: str) -> str:
    from app.db.repositories import validate_group_department

    cleaned = validate_group_department(value)
    if not cleaned:
        raise ValueError("Phòng ban phụ trách không được để trống.")
    return cleaned


def _group_contact(value: str | None) -> str | None:
    from app.db.repositories import validate_group_contact

    return validate_group_contact(value)


class DatasetCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    # Bắt buộc ở `/datasets`; `PATCH /knowledge-groups/{id}` vẫn cho phép rỗng như cũ.
    department: str = Field(min_length=1, max_length=150)
    contact: str | None = Field(default=None, max_length=255)
    enabled: bool = True
    # True: thành nhóm mặc định duy nhất (bỏ cờ nhóm cũ trong cùng transaction).
    is_default: bool = False

    @field_validator("department")
    @classmethod
    def validate_department(cls, value: str) -> str:
        return _required_department(value)

    @field_validator("contact")
    @classmethod
    def validate_contact(cls, value: str | None) -> str | None:
        return _group_contact(value)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        from app.db.repositories import validate_dataset_name

        try:
            return validate_dataset_name(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        from app.db.repositories import validate_dataset_description

        try:
            return validate_dataset_description(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc


class DatasetUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    enabled: bool | None = None
    # True: xóa mô tả (đặt null). False/None: giữ hoặc cập nhật theo description.
    clear_description: bool = False
    department: str | None = Field(default=None, min_length=1, max_length=150)
    contact: str | None = Field(default=None, max_length=255)
    # True: xóa liên hệ (đặt null), như clear_description.
    clear_contact: bool = False
    # True: thành nhóm mặc định duy nhất; False: chỉ bỏ cờ nhóm này.
    is_default: bool | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        from app.db.repositories import validate_dataset_name

        try:
            return validate_dataset_name(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("department")
    @classmethod
    def validate_department(cls, value: str | None) -> str | None:
        return None if value is None else _required_department(value)

    @field_validator("contact")
    @classmethod
    def validate_contact(cls, value: str | None) -> str | None:
        return None if value is None else _group_contact(value)


class DatasetDeleteResponse(BaseModel):
    id: str
    deleted: bool = True
    documents: int = 0
    # Số đoạn bộ ``legal`` đã xóa, khớp ``DatasetItem.chunk_count`` trước khi xóa.
    chunks: int = 0


class MoveDocumentsRequest(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=500)
    dataset_id: str = Field(min_length=1)


class MoveDocumentsResponse(BaseModel):
    moved: int
    dataset_id: str


class DatasetParseResponse(BaseModel):
    jobs: list[ParseJobItem] = Field(default_factory=list)
    skipped_edited: int = 0
    skipped_busy: int = 0


# ==========================================
# Thao tác hàng loạt trên danh sách tài liệu (một nhóm tri thức)
# ==========================================
# Một lô lớn hơn chạy lâu và dễ vượt timeout proxy; admin chọn lại phần còn lại.
MAX_BULK_DOCUMENTS = 200


class BulkDocumentsRequest(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=MAX_BULK_DOCUMENTS)


class SkippedDocument(BaseModel):
    """Tài liệu không xử lý được trong lô, kèm lý do hiển thị cho admin."""

    id: str
    title: str | None = None
    reason: str


class BulkDeleteResponse(BaseModel):
    """`deleted` bị xóa hẳn khỏi kho cùng đoạn và tệp nguồn; `skipped` kèm lý do giữ lại."""

    deleted: list[str] = Field(default_factory=list)
    skipped: list[SkippedDocument] = Field(default_factory=list)


class BulkParseRequest(BulkDocumentsRequest):
    """`parser_name` trống: dùng bộ trích xuất đã lưu của từng tài liệu, thiếu thì mặc định."""

    parser_name: str | None = Field(default=None, min_length=1, max_length=100)


class BulkParseResponse(BaseModel):
    jobs: list[ParseJobItem] = Field(default_factory=list)
    skipped: list[SkippedDocument] = Field(default_factory=list)


class BulkEmbedRequest(BulkDocumentsRequest):
    include_current: bool = Field(default=False, alias="all")

    model_config = {"populate_by_name": True}


class BulkEmbedResponse(BaseModel):
    """Job nhúng chung cho lô; tài liệu chưa có đoạn hoặc không tồn tại nằm ở ``skipped``."""

    job: ParseJobItem
    skipped: list[SkippedDocument] = Field(default_factory=list)


class BulkDownloadRequest(BulkDocumentsRequest):
    """`markdown`: bản Markdown đã trích xuất; `original`: tệp người dùng đã tải lên."""

    kind: Literal["markdown", "original"] = "markdown"


# ==========================================
# Configuration Schemas
# ==========================================

class LLMConfigPayload(BaseModel):
    provider: str = "openai"
    model: str = "gpt-4.1-mini"
    temperature: float = 0.0
    timeout: float = 30.0
    max_retries: int = 2
    has_api_key: bool = False
    base_url: str | None = None
    openai_model: str | None = None
    openai_has_key: bool = False
    gemini_model: str | None = None
    gemini_has_key: bool = False
    azure_openai_endpoint: str | None = None
    azure_openai_deployment_name: str | None = None
    azure_openai_api_version: str | None = None
    azure_has_key: bool = False
    openai_compatible_base_url: str | None = None
    openai_compatible_model: str | None = None
    openai_compatible_has_key: bool = False


class RetrievalConfigPayload(BaseModel):
    multi_query_enabled: bool = True
    multi_query_use_llm: bool = False
    multi_query_count: int = 3
    query_rewrite_use_llm: bool = False
    query_correction_enabled: bool = False
    query_decomposition_enabled: bool = False
    query_decomposition_max_queries: int = 3
    top_k: int = 4
    max_top_k: int = 10
    hybrid_vector_weight: float = 0.5
    # None = câu gõ thiếu dấu cũng dùng hybrid_vector_weight.
    hybrid_folded_vector_weight: float | None = 0.3
    hybrid_candidate_multiplier: int = 4
    hybrid_rrf_k: int = 60
    # A1: tách từ tiếng Việt cho BM25; ưu tiên đoạn từ văn bản chính thức.
    bm25_segmentation_enabled: bool = True
    official_priority_enabled: bool = True
    # A1 (QT4): nêu đối tượng áp dụng, tên văn bản, ngày ban hành trong prompt.
    audience_context_enabled: bool = True


class RerankerConfigPayload(BaseModel):
    enabled: bool = True
    # A1 (CN12): cross-encoder là bộ xếp hạng lại mặc định; model đã có ngưỡng hiệu chỉnh.
    provider: str = "cross-encoder"
    model: str = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
    candidate_multiplier: int = 3
    vector_weight: float = 0.45
    bm25_weight: float = 0.35
    lexical_weight: float = 0.20


class GuardrailsConfigPayload(BaseModel):
    scope_enabled: bool = True
    # Ngưỡng hiệu lực của confidence gate (RAG-18); None khi model chưa hiệu chỉnh.
    min_vector_score: float | None = None
    # QT2: ngưỡng chọn nhóm cho câu không đủ căn cứ; luôn thấp hơn ngưỡng căn cứ.
    min_group_vector_score: float = 0.36
    # Deprecated: gate không còn dùng BM25 thô, giữ cho client cũ.
    min_bm25_score: float = 2.0
    min_bm25_norm_score: float = 0.25
    # Ngưỡng BM25 chỉ mục bỏ dấu cho câu gõ thiếu dấu; None khi tắt.
    min_bm25_folded_norm_score: float | None = 0.40
    min_rerank_score: float | None = None
    vector_threshold_source: str = "calibrated"
    calibrated_min_vector_score: float | None = None
    rerank_threshold_source: str = "not_applicable"
    calibrated_min_rerank_score: float | None = None


class ConversationConfigPayload(BaseModel):
    memory_enabled: bool = True
    max_messages: int = 6
    max_chars: int = 6000


class AnswerConfigPayload(BaseModel):
    turn_deadline_seconds: float = 60.0
    reasoning_stream_enabled: bool = True
    related_questions_count: int = 3
    # Chạy thử câu hỏi liên quan trước khi hiện; tắt = không hiện câu hỏi liên quan.
    related_check_enabled: bool = True
    cache_ttl_days: int = 7
    # A1 (QT5): nối khuyến cáo đối chiếu văn bản gốc cho chủ đề quan trọng.
    advisory_enabled: bool = True


class ChunkingConfigPayload(BaseModel):
    """Tham số chia đoạn: kích thước chỉ đọc (`.env`); chiến lược, bộ cố định và nhận diện bản scan chỉnh ở tab Tham số."""

    chunk_size: int = 2048
    chunk_overlap: int = 256
    parent_child_enabled: bool = True
    child_chunk_size: int = 1024
    child_chunk_overlap: int = 128
    min_child_chunk_chars: int = 120
    chunk_strategy: Literal["fixed", "legal"] = "legal"
    # Tắt thì chỉ có bộ đoạn legal và chunk_strategy chỉ nhận legal (ADR 0002).
    fixed_chunks_enabled: bool = False
    # A1 (ticket 12): tự nhận diện bản scan.
    scan_detection_enabled: bool = True
    applies: Literal["next_chunk"] = "next_chunk"


class EmbeddingConfigPayload(BaseModel):
    provider: str = "openai"
    model: str = "text-embedding-3-small"


class AvailableProviders(BaseModel):
    llm: list[str] = ["openai", "gemini", "azure", "openai_compatible", "anthropic", "deepseek", "cohere", "qwen"]
    embedding: list[str] = [
        "openai",
        "sentence-transformers",
        "voyage",
        "cohere",
        "gemini",
        "jina",
        "openai_compatible",
    ]
    reranker: list[str] = ["heuristic", "cross-encoder", "rerank_api", "cohere", "jina", "voyage", "pinecone", "tei", "qwen"]


class ConfigPersistenceInfo(BaseModel):
    # false: thiếu/sai CONFIG_ENCRYPTION_KEY, PUT /config từ chối mọi thay đổi API key.
    secret_encryption_enabled: bool = False


class ExperimentConfigPayload(BaseModel):
    """Cờ cấu hình thực nghiệm, Bảng 2.25."""

    normalization_enabled: bool = True
    follow_up_rewrite_enabled: bool = True
    query_correction_enabled: bool = False
    query_rewrite_use_llm: bool = False
    multi_query_enabled: bool = True
    multi_query_use_llm: bool = False
    query_decomposition_enabled: bool = False
    retrieval_mode: Literal["vector", "bm25", "hybrid"] = "hybrid"
    reranker_enabled: bool = True
    cache_enabled: bool = True
    # QT4: ưu tiên đoạn đúng khóa, ngành (không lọc cứng).
    audience_priority_enabled: bool = True
    # A1 (QT4): nêu đối tượng áp dụng, tên văn bản, ngày ban hành và hồ sơ sinh viên trong prompt.
    audience_context_enabled: bool = True
    # A1: đưa đoạn từ văn bản chính thức lên trước (sắp xếp ổn định, không lọc).
    official_priority_enabled: bool = True
    # Đồ thị tri thức (Neo4j), mỗi nhóm câu hỏi một cờ.
    graph_curriculum_enabled: bool = False
    graph_regulation_enabled: bool = False
    graph_aggregate_enabled: bool = False


class UpdateExperimentConfig(BaseModel):
    normalization_enabled: bool | None = None
    follow_up_rewrite_enabled: bool | None = None
    query_correction_enabled: bool | None = None
    query_rewrite_use_llm: bool | None = None
    multi_query_enabled: bool | None = None
    multi_query_use_llm: bool | None = None
    query_decomposition_enabled: bool | None = None
    retrieval_mode: Literal["vector", "bm25", "hybrid"] | None = None
    reranker_enabled: bool | None = None
    cache_enabled: bool | None = None
    audience_priority_enabled: bool | None = None
    audience_context_enabled: bool | None = None
    official_priority_enabled: bool | None = None
    graph_curriculum_enabled: bool | None = None
    graph_regulation_enabled: bool | None = None
    graph_aggregate_enabled: bool | None = None
    chunk_strategy: Literal["fixed", "legal"] | None = None
    fixed_chunks_enabled: bool | None = None


class FullConfigResponse(BaseModel):
    llm: LLMConfigPayload
    retrieval: RetrievalConfigPayload
    reranker: RerankerConfigPayload
    guardrails: GuardrailsConfigPayload
    conversation: ConversationConfigPayload = Field(default_factory=ConversationConfigPayload)
    answer: AnswerConfigPayload = Field(default_factory=AnswerConfigPayload)
    chunking: ChunkingConfigPayload = Field(default_factory=ChunkingConfigPayload)
    embedding: EmbeddingConfigPayload = Field(default_factory=EmbeddingConfigPayload)
    experiment: ExperimentConfigPayload = Field(default_factory=ExperimentConfigPayload)
    # Mặc định code của các trường tab Tham số, khoá "<khối>.<khóa>" (nút "Mặc định").
    tuning_defaults: dict[str, str | bool | int | float | None] = Field(default_factory=dict)
    available_providers: AvailableProviders
    persistence: ConfigPersistenceInfo = Field(default_factory=ConfigPersistenceInfo)
    # Lần lưu/khôi phục mặc định gần nhất (None: chưa từng lưu). Múi giờ do backend ghi.
    updated_at: datetime | None = None


class UpdateLLMConfig(BaseModel):
    provider: str | None = None
    model: str | None = None
    api_key: str | None = None
    base_url: str | None = None
    temperature: float | None = None
    timeout: float | None = None
    max_retries: int | None = None
    openai_model: str | None = None
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    gemini_model: str | None = None
    gemini_api_key: str | None = None
    azure_openai_api_key: str | None = None
    azure_openai_endpoint: str | None = None
    azure_openai_deployment_name: str | None = None
    azure_openai_api_version: str | None = None
    openai_compatible_base_url: str | None = None
    openai_compatible_api_key: str | None = None
    openai_compatible_model: str | None = None


class UpdateEmbeddingConfig(BaseModel):
    provider: str | None = None
    model: str | None = None


class UpdateRetrievalConfig(BaseModel):
    multi_query_enabled: bool | None = None
    multi_query_use_llm: bool | None = None
    multi_query_count: int | None = None
    query_rewrite_use_llm: bool | None = None
    query_correction_enabled: bool | None = None
    query_decomposition_enabled: bool | None = None
    # Giới hạn 2..5; giá trị ngoài khoảng bị kẹp về biên (như MULTI_QUERY_COUNT).
    query_decomposition_max_queries: int | None = None
    top_k: int | None = None
    hybrid_vector_weight: float | None = None
    # Trường mới (tab Tham số): kiểu chặt, `true` không được coi là số. Miền giá trị kiểm ở
    # app.core.config.TUNABLE_RANGES; gửi `null` tường minh bị từ chối, trừ
    # hybrid_folded_vector_weight (null = dùng hybrid_vector_weight).
    hybrid_folded_vector_weight: StrictFloat | None = None
    hybrid_candidate_multiplier: StrictInt | None = None
    hybrid_rrf_k: StrictInt | None = None
    # A1: cờ cải tiến (tab Tham số), kiểu chặt để `1` không lọt thành `true`.
    bm25_segmentation_enabled: StrictBool | None = None
    official_priority_enabled: StrictBool | None = None
    audience_context_enabled: StrictBool | None = None


class UpdateRerankerConfig(BaseModel):
    enabled: bool | None = None
    provider: str | None = None
    model: str | None = None
    candidate_multiplier: int | None = None
    # Trọng số reranker heuristic.
    vector_weight: StrictFloat | None = None
    bm25_weight: StrictFloat | None = None
    lexical_weight: StrictFloat | None = None


class UpdateConversationConfig(BaseModel):
    memory_enabled: StrictBool | None = None
    max_messages: StrictInt | None = None
    max_chars: StrictInt | None = None


class UpdateAnswerConfig(BaseModel):
    turn_deadline_seconds: StrictFloat | None = None
    reasoning_stream_enabled: StrictBool | None = None
    related_questions_count: StrictInt | None = None
    related_check_enabled: StrictBool | None = None
    cache_ttl_days: StrictInt | None = None
    # A1 (QT5): cờ nối khuyến cáo đối chiếu văn bản gốc.
    advisory_enabled: StrictBool | None = None


class UpdateGuardrailsConfig(BaseModel):
    scope_enabled: bool | None = None
    min_vector_score: float | None = None
    # QT2: ngưỡng chọn nhóm (tab Tham số), kiểu chặt để `true` không lọt thành số.
    min_group_vector_score: StrictFloat | None = None
    min_bm25_score: float | None = None
    min_bm25_norm_score: float | None = None
    # null = tắt tín hiệu bỏ dấu; bỏ trường = giữ nguyên.
    min_bm25_folded_norm_score: float | None = None
    min_rerank_score: float | None = None


class UpdateChunkingConfig(BaseModel):
    """Các trường chỉnh được của khối chia đoạn (tab Tham số); kích thước đoạn vẫn chỉ đọc."""

    chunk_strategy: Literal["fixed", "legal"] | None = None
    fixed_chunks_enabled: StrictBool | None = None
    scan_detection_enabled: StrictBool | None = None


class UpdateConfigRequest(BaseModel):
    llm: UpdateLLMConfig | None = None
    embedding: UpdateEmbeddingConfig | None = None
    retrieval: UpdateRetrievalConfig | None = None
    reranker: UpdateRerankerConfig | None = None
    guardrails: UpdateGuardrailsConfig | None = None
    experiment: UpdateExperimentConfig | None = None
    conversation: UpdateConversationConfig | None = None
    answer: UpdateAnswerConfig | None = None
    chunking: UpdateChunkingConfig | None = None


class TestLLMRequest(BaseModel):
    provider: str
    model: str | None = None
    api_key: str | None = None
    base_url: str | None = None
    endpoint: str | None = None
    deployment_name: str | None = None
    api_version: str | None = None


class TestLLMResponse(BaseModel):
    success: bool
    message: str
    latency_ms: float | None = None
    sample_output: str | None = None


# ==========================================
# Kho mô hình (model-registry)
# ==========================================
ModelKind = Literal["llm", "embedding", "reranker"]


class ModelProfileFields(BaseModel):
    """Trường chung khi tạo/sửa; trường thừa với nhà cung cấp được bỏ qua khi lưu."""

    name: str = Field(max_length=200)
    provider: str = Field(max_length=50)
    model: str | None = Field(default=None, max_length=255)
    base_url: str | None = Field(default=None, max_length=2048)
    endpoint: str | None = Field(default=None, max_length=2048)
    deployment_name: str | None = Field(default=None, max_length=255)
    api_version: str | None = Field(default=None, max_length=50)
    dimension: int | None = None
    # Không bao giờ trả về client; trống/không gửi khi sửa = giữ khoá cũ.
    api_key: str | None = Field(default=None, max_length=4096)


class CreateModelProfileRequest(ModelProfileFields):
    kind: ModelKind


class UpdateModelProfileRequest(ModelProfileFields):
    clear_api_key: bool = False


class ActivateModelProfileRequest(BaseModel):
    kind: ModelKind
    # None: LLM/embedding về cấu hình `.env`, reranker về heuristic.
    profile_id: str | None = None


QueryReasoningEffort = Literal["none", "low", "medium", "high"]


class SelectQueryLLMRequest(BaseModel):
    """Chọn mô hình cho các bước xử lý truy vấn; gửi đủ cả hai khoá."""

    # None: các bước truy vấn dùng model chat.
    profile_id: str | None
    # None: không gửi mức suy luận, model tự quyết.
    reasoning_effort: QueryReasoningEffort | None


class SelectGraphLLMRequest(BaseModel):
    """Chọn mô hình trích quan hệ quy chế; None: chưa chọn."""

    profile_id: str | None


class TestModelProfileLLMRequest(TestLLMRequest):
    # Không nhập api_key thì dùng khoá đã lưu của profile này.
    profile_id: str | None = None


class TestModelProfileRerankerRequest(BaseModel):
    provider: str = Field(max_length=50)
    model: str | None = Field(default=None, max_length=255)
    base_url: str | None = Field(default=None, max_length=2048)
    api_key: str | None = Field(default=None, max_length=4096)
    # Không nhập api_key thì dùng khoá đã lưu của profile reranker này.
    profile_id: str | None = None


class TestModelProfileEmbeddingRequest(BaseModel):
    provider: str = Field(max_length=50)
    model: str | None = Field(default=None, max_length=255)
    base_url: str | None = Field(default=None, max_length=2048)
    dimension: int | None = Field(default=None, ge=1)
    api_key: str | None = Field(default=None, max_length=4096)
    # Không nhập api_key thì dùng khoá đã lưu của profile embedding này.
    profile_id: str | None = None


class ListProviderModelsRequest(BaseModel):
    kind: ModelKind
    provider: str = Field(max_length=50)
    base_url: str | None = Field(default=None, max_length=2048)
    api_key: str | None = Field(default=None, max_length=4096)
    # Không nhập api_key thì dùng khoá đã lưu của profile này (cùng loại, cùng nhà cung cấp).
    profile_id: str | None = None


class ListProviderModelsResponse(BaseModel):
    success: bool
    message: str | None = None
    models: list[str] = Field(default_factory=list)


class ModelProfileItem(BaseModel):
    id: str
    kind: ModelKind
    name: str
    provider: str
    model: str | None = None
    base_url: str | None = None
    endpoint: str | None = None
    deployment_name: str | None = None
    api_version: str | None = None
    dimension: int | None = None
    has_api_key: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ActiveModelProfiles(BaseModel):
    llm: str | None = None
    embedding: str | None = None
    reranker: str | None = None


class EmbeddingRuntimeInfo(BaseModel):
    provider: str
    model: str
    # Profile mà embedder đang chạy được tạo từ đó (None = `.env`).
    profile_id: str | None = None
    vector_dim: int
    # Lựa chọn hiện tại khác embedder đang chạy → cần khởi động lại backend.
    restart_required: bool = False
    # Trạng thái embedder (BE-13): ready | not_configured | error.
    status: Literal["ready", "not_configured", "error"] = "ready"
    load_error: str | None = None


class EnvModelDefault(BaseModel):
    provider: str
    model: str | None = None


class EnvModelDefaults(BaseModel):
    llm: EnvModelDefault
    embedding: EnvModelDefault
    reranker: EnvModelDefault


class QueryLLMInfo(BaseModel):
    profile_id: str | None = None
    reasoning_effort: QueryReasoningEffort | None = None


class GraphLLMInfo(BaseModel):
    profile_id: str | None = None


class ModelRegistryResponse(BaseModel):
    profiles: list[ModelProfileItem]
    active: ActiveModelProfiles
    embedding_runtime: EmbeddingRuntimeInfo
    env_defaults: EnvModelDefaults
    query_llm: QueryLLMInfo = Field(default_factory=QueryLLMInfo)
    graph_llm: GraphLLMInfo = Field(default_factory=GraphLLMInfo)
    secret_encryption_enabled: bool = False


# ==========================================
# Admin session schemas (FE-06)
# ==========================================
class AdminLoginRequest(BaseModel):
    """Đăng nhập quản trị bằng ADMIN_EMAIL và ADMIN_PASSWORD."""

    email: str = Field(max_length=1024)
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _validate_email(value)


class AdminSessionResponse(BaseModel):
    """Trạng thái phiên admin; route session luôn trả 200, không bao giờ 401."""

    authenticated: bool = False
    expires_at: str | None = None
    configured: bool = False


# ==========================================
# Email và phiên người dùng
# ==========================================
# Lỗi 422 giữ định dạng mặc định FastAPI (detail[].loc/msg); msg tiếng Việt để
# frontend hiện thẳng cạnh ô tương ứng.
def _validate_email(value: str) -> str:
    email = user_auth.normalize_email(value)
    if not user_auth.is_valid_email(email):
        raise PydanticCustomError("email_format", "Email không đúng định dạng.")
    return email


class AuthUser(BaseModel):
    id: str
    # Tài khoản qua ứng dụng vỏ không có email (CN01).
    email: str | None = None
    full_name: str
    student_code: str | None = None
    cohort: str | None = None
    major: str | None = None
    role: str = "student"
    created_at: datetime | None = None


class AuthSessionResponse(BaseModel):
    """Trạng thái phiên người dùng; GET /auth/me luôn 200, không bao giờ 401."""

    authenticated: bool = False
    user: AuthUser | None = None


# ==========================================
# Conversation history schemas
# ==========================================
class ConversationItem(BaseModel):
    id: str
    title: str | None = None
    message_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # Owner key (conversations.user_id); chỉ điền ở route admin xem hội thoại.
    owner: str | None = None


class ConversationListResponse(BaseModel):
    total: int
    conversations: list[ConversationItem]


class ConversationMessageError(BaseModel):
    """Lỗi đã lưu của một câu trả lời (``metadata.error``), không gồm tên lớp exception."""

    type: str  # retrieval | answer | llm_stream | internal
    request_id: str | None = None


class ConversationMessage(BaseModel):
    id: str
    role: str
    content: str
    sources: list[Source] = Field(default_factory=list)
    # Reasoning/steps được lưu trong metadata lúc sinh câu trả lời; hội thoại
    # cũ (trước khi có trường này) sẽ trả về None/rỗng.
    reasoning: str | None = None
    steps: list[dict] = Field(default_factory=list)
    # Câu trả lời bị dừng khi client ngắt stream (``metadata.interrupted``).
    interrupted: bool = False
    error: ConversationMessageError | None = None
    # Cột messages theo mục 2.6 và đánh giá của sinh viên (CN06), để vẽ lại hội thoại cũ.
    answer_status: str | None = None
    from_cache: bool = False
    related_questions: list[str] = Field(default_factory=list)
    rating: str | None = None
    created_at: datetime | None = None


class ConversationDetail(ConversationItem):
    messages: list[ConversationMessage] = Field(default_factory=list)


class RenameConversationRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class EmbeddingStatusResponse(BaseModel):
    """Mô hình nhúng đang chạy và số đoạn còn vector của mô hình khác (cần nhúng lại)."""

    state: str
    provider: str | None = None
    model: str | None = None
    reason: str | None = None
    total_chunks: int = 0
    stale_chunks: int = 0
    stale_documents: int = 0
