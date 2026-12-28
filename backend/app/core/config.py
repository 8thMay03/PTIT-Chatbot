import math
from functools import lru_cache
from pathlib import Path
from typing import Literal, NamedTuple
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class ConfigValidationError(ValueError):
    """Giá trị cấu hình không được phép (ví dụ URL LLM ngoài allowlist).

    Route bắt lỗi này và trả về 422 mà không ghi setting nào.
    """


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM Settings
    llm_provider: str = Field(default="openai", alias="LLM_PROVIDER")
    llm_timeout: float = Field(default=30.0, ge=1.0, alias="LLM_TIMEOUT")
    # Số lần thử lại của tầng retry duy nhất (SDK không tự retry): tối đa 1 + N lần thử.
    llm_max_retries: int = Field(default=2, ge=0, alias="LLM_MAX_RETRIES")
    # Deadline tổng cho phần LLM của một lượt chat (BE-12): viết lại câu hỏi + đa truy vấn +
    # sinh câu trả lời (tới chunk đầu tiên với stream). Phải nhỏ hơn proxy_read_timeout
    # của nginx (300s): PUT /config chỉ nhận 5..290 (TUNABLE_RANGES).
    llm_turn_deadline_seconds: float = Field(default=60.0, ge=5.0, alias="LLM_TURN_DEADLINE_SECONDS")
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0, alias="LLM_TEMPERATURE")
    # Phát reasoning (reasoning_content/thought tokens) lên /chat/stream. Tắt
    # khi dùng model cũ từ chối includeThoughts (ví dụ Gemini 1.5).
    llm_reasoning_stream_enabled: bool = Field(default=True, alias="LLM_REASONING_STREAM_ENABLED")

    # OpenAI Settings
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4.1-mini", alias="OPENAI_MODEL")
    openai_base_url: str | None = Field(default=None, alias="OPENAI_BASE_URL")

    # Google Gemini Settings
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")

    # Azure OpenAI Settings
    azure_openai_api_key: str | None = Field(default=None, alias="AZURE_OPENAI_API_KEY")
    azure_openai_endpoint: str | None = Field(default=None, alias="AZURE_OPENAI_ENDPOINT")
    azure_openai_deployment_name: str | None = Field(
        default=None,
        alias="AZURE_OPENAI_DEPLOYMENT_NAME",
    )
    azure_openai_api_version: str = Field(
        default="2024-02-15-preview",
        alias="AZURE_OPENAI_API_VERSION",
    )

    # OpenAI Compatible / Local Model Settings
    openai_compatible_base_url: str | None = Field(
        default=None,
        alias="OPENAI_COMPATIBLE_BASE_URL",
    )
    openai_compatible_api_key: str | None = Field(
        default=None,
        alias="OPENAI_COMPATIBLE_API_KEY",
    )
    openai_compatible_model: str = Field(
        default="default",
        alias="OPENAI_COMPATIBLE_MODEL",
    )
    # Máy chủ Ollama cho hồ sơ mô hình "Ollama (cục bộ)": admin không nhập URL/khoá, chỉ cấu hình qua env.
    ollama_base_url: str = Field(
        default="http://localhost:11434/v1",
        alias="OLLAMA_BASE_URL",
    )

    ragas_judge_model: str = Field(default="gpt-4.1-mini", alias="RAGAS_JUDGE_MODEL")
    ragas_judge_base_url: str | None = Field(default=None, alias="RAGAS_JUDGE_BASE_URL")
    ragas_judge_api_key: str | None = Field(default=None, alias="RAGAS_JUDGE_API_KEY")
    ragas_judge_temperature: float | None = Field(
        default=None,
        ge=0.0,
        le=2.0,
        alias="RAGAS_JUDGE_TEMPERATURE",
    )
    ragas_judge_top_p: float | None = Field(
        default=None,
        gt=0.0,
        le=1.0,
        alias="RAGAS_JUDGE_TOP_P",
    )
    ragas_judge_max_tokens: int | None = Field(
        default=None,
        ge=1,
        alias="RAGAS_JUDGE_MAX_TOKENS",
    )
    ragas_embedding_model: str = Field(
        default="text-embedding-3-small",
        alias="RAGAS_EMBEDDING_MODEL",
    )
    ragas_embedding_base_url: str | None = Field(default=None, alias="RAGAS_EMBEDDING_BASE_URL")
    ragas_embedding_api_key: str | None = Field(default=None, alias="RAGAS_EMBEDDING_API_KEY")

    embedding_provider: str = Field(default="openai", alias="EMBEDDING_PROVIDER")
    embedding_model: str = Field(
        default="text-embedding-3-small",
        alias="EMBEDDING_MODEL",
    )
    # Trường chunk đưa vào embedding: "search_text" (header ngữ cảnh + text) hoặc
    # "text". Trên golden set với text-embedding-3-small, header tĩnh làm vector
    # tụt (hybrid hit@4 0.820 so với 0.850) nên mặc định là "text"; BM25 luôn
    # dùng search_text.
    embedding_input_field: str = Field(default="text", alias="EMBEDDING_INPUT_FIELD")
    # Khoá của embedding (profile embedding có khoá). Chỉ provider openai dự phòng bằng
    # OPENAI_API_KEY khi trống; Voyage/Cohere/Gemini/Jina bắt buộc khoá này.
    embedding_api_key: str | None = Field(default=None, alias="EMBEDDING_API_KEY")
    # Base URL tới trước /embeddings, chỉ dùng cho provider openai_compatible (qua allowlist).
    embedding_base_url: str | None = Field(default=None, alias="EMBEDDING_BASE_URL")
    # Số chiều mô hình nhúng trả về; trống = VECTOR_DIM. Ít hơn VECTOR_DIM thì vector được
    # đệm 0 cho đủ số chiều cột vector (khoảng cách cosine không đổi).
    embedding_dimension: int | None = Field(default=None, ge=1, alias="EMBEDDING_DIMENSION")
    # Số đoạn mỗi lô qua API; trống = dùng kích thước lô mặc định theo provider (BATCH_SIZES).
    embedding_batch_size: int | None = Field(default=None, ge=1, alias="EMBEDDING_BATCH_SIZE")
    # Timeout (giây) cho một request nhúng tài liệu (Ollama CPU cần lớn hơn 60s).
    embedding_document_timeout_seconds: float = Field(
        default=60.0, ge=1.0, alias="EMBEDDING_DOCUMENT_TIMEOUT_SECONDS"
    )

    # Profile trong kho mô hình (app.core.model_profiles) đang được chọn cho từng khâu.
    # None = dùng cấu hình `.env` (LLM, embedding) hoặc heuristic (reranker). Chỉ admin
    # đổi qua UI; giá trị lưu ở app_config_overrides.
    llm_profile_id: str | None = Field(default=None, alias="LLM_PROFILE_ID")
    reranker_profile_id: str | None = Field(default=None, alias="RERANKER_PROFILE_ID")
    # Chọn profile embedding tạo lại embedder ngay (model_profiles._load_embedding).
    embedding_profile_id: str | None = Field(default=None, alias="EMBEDDING_PROFILE_ID")
    # Profile LLM riêng cho các bước xử lý truy vấn (sửa câu, rewrite, multi-query LLM);
    # None = dùng model chat. Các trường `query_llm_*` copy từ profile lúc chọn
    # (app.core.model_profiles), chỉ admin đổi qua UI.
    query_llm_profile_id: str | None = Field(default=None, alias="QUERY_LLM_PROFILE_ID")
    query_llm_provider: str | None = Field(default=None, alias="QUERY_LLM_PROVIDER")
    query_llm_model: str | None = Field(default=None, alias="QUERY_LLM_MODEL")
    query_llm_base_url: str | None = Field(default=None, alias="QUERY_LLM_BASE_URL")
    query_llm_api_key: str | None = Field(default=None, alias="QUERY_LLM_API_KEY")
    query_llm_endpoint: str | None = Field(default=None, alias="QUERY_LLM_ENDPOINT")
    query_llm_deployment_name: str | None = Field(default=None, alias="QUERY_LLM_DEPLOYMENT_NAME")
    query_llm_api_version: str | None = Field(default=None, alias="QUERY_LLM_API_VERSION")
    # Mức suy luận của các bước xử lý truy vấn, dù dùng model riêng hay model chat. Mặc định
    # "none": model suy luận dùng hết max_tokens thấp của các bước này thì trả rỗng. Trống =
    # không gửi, model tự quyết.
    query_llm_reasoning_effort: Literal["none", "low", "medium", "high"] | None = Field(
        default="none", alias="QUERY_LLM_REASONING_EFFORT"
    )

    vector_dim: int = Field(default=1536, ge=1, alias="VECTOR_DIM")
    database_url: str = Field(
        default="postgresql+psycopg://ptit_user:ptit_password@127.0.0.1:5433/ptit_chatbot",
        alias="DATABASE_URL",
    )
    db_pool_size: int = Field(default=10, ge=1, alias="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=20, ge=0, alias="DB_MAX_OVERFLOW")
    db_pool_timeout: float = Field(default=30.0, ge=1.0, alias="DB_POOL_TIMEOUT")
    db_pool_recycle: int = Field(default=1800, ge=0, alias="DB_POOL_RECYCLE")
    db_echo: bool = Field(default=False, alias="DB_ECHO")
    documents_path: Path = Field(default=Path("data"), alias="DOCUMENTS_PATH")
    converted_documents_path: Path = Field(
        default=Path("backend/storage/converted"),
        alias="CONVERTED_DOCUMENTS_PATH",
    )
    docling_ocr_enabled: bool = Field(default=False, alias="DOCLING_OCR_ENABLED")
    # A1 (ticket 12): tự nhận diện bản scan bằng mật độ lớp chữ của PDF, rồi bật OCR cho riêng
    # lượt parse đó. Tắt = không dò, tài liệu giữ cờ đang có và parse theo công tắc OCR chung
    # (hành vi trước A1) — để đo được "có/không tự nhận diện" trên cùng một tệp.
    scan_detection_enabled: bool = Field(default=True, alias="SCAN_DETECTION_ENABLED")
    docling_device: str = Field(default="auto", alias="DOCLING_DEVICE")
    # LlamaParse (LlamaCloud) is an optional, admin-selected alternative to Docling.
    llamaparse_enabled: bool = Field(default=False, alias="LLAMAPARSE_ENABLED")
    llama_cloud_api_key: str | None = Field(default=None, alias="LLAMA_CLOUD_API_KEY")
    llamaparse_base_url: str | None = Field(default=None, alias="LLAMAPARSE_BASE_URL")
    llamaparse_tier: str = Field(default="cost_effective", alias="LLAMAPARSE_TIER")
    llamaparse_version: str = Field(default="latest", alias="LLAMAPARSE_VERSION")
    llamaparse_language: str = Field(default="vi", alias="LLAMAPARSE_LANGUAGE")
    llamaparse_timeout_seconds: float = Field(
        default=900.0, ge=10.0, alias="LLAMAPARSE_TIMEOUT_SECONDS"
    )
    llamaparse_max_retries: int = Field(default=2, ge=0, alias="LLAMAPARSE_MAX_RETRIES")
    # Kích thước chunk của index và các bộ eval D26 (overlap = 1/8 kích thước). Đổi giá trị
    # thì phải chia đoạn lại (POST /api/ingest/chunk) trước khi so báo cáo eval.
    chunk_size: int = Field(default=2048, alias="CHUNK_SIZE")
    chunk_overlap: int = Field(default=256, alias="CHUNK_OVERLAP")
    parent_child_chunking_enabled: bool = Field(
        default=True,
        alias="PARENT_CHILD_CHUNKING_ENABLED",
    )
    child_chunk_size: int = Field(default=1024, ge=100, alias="CHILD_CHUNK_SIZE")
    child_chunk_overlap: int = Field(default=128, ge=0, alias="CHILD_CHUNK_OVERLAP")
    min_child_chunk_chars: int = Field(
        default=120,
        ge=0,
        alias="MIN_CHILD_CHUNK_CHARS",
    )
    # 0.5 đo với qwen3-embedding:0.6b + Qwen3-Reranker-0.6B trên ptit_d26_v2/ptit_d26_multihop
    # (2026-12-09): 0.65 không hơn, còn mất bằng chứng ở 2 câu cần nhiều đoạn.
    hybrid_vector_weight: float = Field(default=0.5, ge=0, le=1, alias="HYBRID_VECTOR_WEIGHT")
    # Trọng số vector trong RRF khi BM25 xếp theo chỉ mục bỏ dấu (câu gõ thiếu dấu): embedding
    # câu không dấu trả chunk sai nên giảm phần vector.
    # Để trống = dùng HYBRID_VECTOR_WEIGHT.
    hybrid_folded_vector_weight: float | None = Field(
        default=0.3, ge=0, le=1, alias="HYBRID_FOLDED_VECTOR_WEIGHT"
    )
    hybrid_candidate_multiplier: int = Field(default=4, ge=1, alias="HYBRID_CANDIDATE_MULTIPLIER")
    hybrid_rrf_k: int = Field(default=60, ge=1, alias="HYBRID_RRF_K")
    # Confidence gate (RAG-18, app.generation.confidence). Ngưỡng vector/rerank để trống thì
    # dùng bảng hiệu chỉnh theo model; giá trị cũ 0.30 của vector được coi là chưa đặt.
    retrieval_min_vector_score: float | None = Field(default=None, alias="RETRIEVAL_MIN_VECTOR_SCORE")
    # QT2: ngưỡng **chọn nhóm** cho câu không đủ căn cứ, áp lên điểm vector của đoạn đứng đầu
    # (đã xếp hạng lại). Phải thấp hơn ngưỡng căn cứ, nếu không nhánh đoán nhóm không bao giờ
    # chạy: 0.36 là giá trị cao nhất còn dưới ngưỡng hiệu chỉnh của `text-embedding-3-small`
    # (0.37) mà vẫn đoán đúng nhóm cho mọi câu trong miền của bộ điều chỉnh. Đo lại bằng
    # `python -m evaluation.confidence --sweep` khi đổi model nhúng (thang cosine khác nhau).
    retrieval_min_group_vector_score: float = Field(
        default=0.36, ge=-1.0, le=1.0, alias="RETRIEVAL_MIN_GROUP_VECTOR_SCORE"
    )
    retrieval_min_bm25_norm_score: float = Field(
        default=0.25, ge=0, le=1, alias="RETRIEVAL_MIN_BM25_NORM_SCORE"
    )
    retrieval_min_rerank_score: float | None = Field(default=None, alias="RETRIEVAL_MIN_RERANK_SCORE")
    # BM25 chuẩn hóa trên chỉ mục bỏ dấu (chỉ có với câu gõ thiếu dấu): câu không đạt
    # bm25_norm vẫn qua tín hiệu từ khóa khi giá trị này vượt ngưỡng. Để trống = không dùng.
    retrieval_min_bm25_folded_norm_score: float | None = Field(
        default=0.40, ge=0, le=1, alias="RETRIEVAL_MIN_BM25_FOLDED_NORM_SCORE"
    )
    # Deprecated: BM25 thô phụ thuộc kích thước kho, gate không còn dùng; giữ để đọc cấu hình cũ.
    retrieval_min_bm25_score: float = Field(default=2.0, ge=0, alias="RETRIEVAL_MIN_BM25_SCORE")
    query_rewrite_use_llm: bool = Field(default=False, alias="QUERY_REWRITE_USE_LLM")
    # Sửa chính tả/dấu câu hỏi bằng LLM trước rewrite (app.generation.query_corrector).
    query_correction_enabled: bool = Field(default=False, alias="QUERY_CORRECTION_ENABLED")
    multi_query_enabled: bool = Field(default=True, alias="MULTI_QUERY_ENABLED")
    multi_query_use_llm: bool = Field(default=False, alias="MULTI_QUERY_USE_LLM")
    multi_query_count: int = Field(default=3, ge=1, le=8, alias="MULTI_QUERY_COUNT")
    # Tách câu hỏi nhiều ý thành các truy vấn con độc lập (app.generation.query_decomposer).
    # Bật thì câu tách được (>= 2 ý) bỏ qua multi-query và rerank riêng từng ý.
    query_decomposition_enabled: bool = Field(default=False, alias="QUERY_DECOMPOSITION_ENABLED")
    query_decomposition_max_queries: int = Field(
        default=3, ge=2, le=5, alias="QUERY_DECOMPOSITION_MAX_QUERIES"
    )
    # Đồ thị tri thức trong Neo4j (ADR 0003): bản sao suy ra từ PostgreSQL, ba cờ độc lập, mặc
    # định tắt. Tắt hết thì backend không mở kết nối Neo4j nào.
    graph_curriculum_enabled: bool = Field(default=False, alias="GRAPH_CURRICULUM_ENABLED")
    graph_regulation_enabled: bool = Field(default=False, alias="GRAPH_REGULATION_ENABLED")
    graph_aggregate_enabled: bool = Field(default=False, alias="GRAPH_AGGREGATE_ENABLED")
    # Kết nối chỉ đặt qua biến môi trường, không lưu DB và không hiện ở API cấu hình.
    neo4j_uri: str = Field(default="bolt://127.0.0.1:7687", alias="NEO4J_URI")
    neo4j_user: str = Field(default="neo4j", alias="NEO4J_USER")
    neo4j_password: str | None = Field(default=None, alias="NEO4J_PASSWORD")
    # Quá thời gian này thì lượt hỏi bỏ qua đồ thị và đi luồng thường.
    graph_query_timeout_ms: int = Field(default=500, ge=50, le=10000, alias="GRAPH_QUERY_TIMEOUT_MS")
    # Số đoạn đồ thị được thêm cho câu quy chế nhiều bước, và tổng số đoạn của câu tổng hợp.
    graph_max_extra_chunks: int = Field(default=2, ge=0, le=8, alias="GRAPH_MAX_EXTRA_CHUNKS")
    graph_aggregate_max_chunks: int = Field(default=12, ge=4, le=30, alias="GRAPH_AGGREGATE_MAX_CHUNKS")
    # Cấu hình LLM (model_profiles) dùng để trích xuất đồ thị quy chế; trống = không trích xuất.
    graph_llm_profile_id: str | None = Field(default=None, alias="GRAPH_LLM_PROFILE_ID")
    # Tên tệp được trích quan hệ quy chế, cách nhau bằng ";". Tài liệu ngoài danh sách không bao giờ
    # bị gửi cho LLM trích.
    graph_regulation_documents: str = Field(
        default="Sổ tay sinh viên D26.pdf", alias="GRAPH_REGULATION_DOCUMENTS"
    )
    conversation_memory_enabled: bool = Field(default=True, alias="CONVERSATION_MEMORY_ENABLED")
    conversation_memory_max_messages: int = Field(
        default=6,
        ge=0,
        alias="CONVERSATION_MEMORY_MAX_MESSAGES",
    )
    conversation_memory_max_chars: int = Field(
        default=6000,
        ge=0,
        alias="CONVERSATION_MEMORY_MAX_CHARS",
    )
    reranker_enabled: bool = Field(default=True, alias="RERANKER_ENABLED")
    # A1 (CN12): cross-encoder là bộ xếp hạng lại mặc định, model dưới đây đã có ngưỡng
    # hiệu chỉnh trong bảng RERANK_THRESHOLDS. ``heuristic`` và các provider API vẫn chọn
    # được trên trang quản trị; cấu hình đã lưu ở runtime config thắng giá trị này.
    reranker_provider: str = Field(default="cross-encoder", alias="RERANKER_PROVIDER")
    reranker_model: str = Field(
        default="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        alias="RERANKER_MODEL",
    )
    # Reranker ``rerank_api`` (chuẩn /rerank của Cohere): Base URL tới trước ``/rerank``,
    # khoá tuỳ chọn. Thường do profile reranker đặt; URL phải qua LLM_BASE_URL_ALLOWLIST.
    reranker_base_url: str | None = Field(default=None, alias="RERANKER_BASE_URL")
    reranker_api_key: str | None = Field(default=None, alias="RERANKER_API_KEY")
    reranker_candidate_multiplier: int = Field(default=3, ge=1, alias="RERANKER_CANDIDATE_MULTIPLIER")
    reranker_vector_weight: float = Field(default=0.45, ge=0, alias="RERANKER_VECTOR_WEIGHT")
    reranker_bm25_weight: float = Field(default=0.35, ge=0, alias="RERANKER_BM25_WEIGHT")
    reranker_lexical_weight: float = Field(default=0.20, ge=0, alias="RERANKER_LEXICAL_WEIGHT")
    retrieval_default_top_k: int = Field(default=4, ge=1, le=20, alias="RETRIEVAL_DEFAULT_TOP_K")
    retrieval_max_top_k: int = Field(default=10, ge=1, le=50, alias="RETRIEVAL_MAX_TOP_K")
    guardrail_scope_enabled: bool = Field(default=True, alias="GUARDRAIL_SCOPE_ENABLED")
    # Cờ thực nghiệm Bảng 2.25: bật/tắt từng cải tiến để so với RAG cơ bản (mục 2.6, app_config_overrides).
    normalization_enabled: bool = Field(default=True, alias="NORMALIZATION_ENABLED")
    follow_up_rewrite_enabled: bool = Field(default=True, alias="FOLLOW_UP_REWRITE_ENABLED")
    # QT4: ưu tiên đoạn đúng khóa, ngành của sinh viên (không lọc cứng). Tắt để so với RAG
    # cơ bản; kho không có dòng `audiences` thì cờ không đổi kết quả truy xuất.
    audience_priority_enabled: bool = Field(default=True, alias="AUDIENCE_PRIORITY_ENABLED")
    # A1 (QT4): ba dòng `Văn bản` / `Ngày ban hành` / `Đối tượng áp dụng` mỗi đoạn, dòng hồ sơ
    # sinh viên và hai yêu cầu trả lời mới trong prompt. Tắt = prompt cũ, để bảng 3.5.3 đo được
    # riêng phần ngữ cảnh đối tượng (đổi prompt là đổi văn bản câu trả lời).
    audience_context_enabled: bool = Field(default=True, alias="AUDIENCE_CONTEXT_ENABLED")
    # A1: tách từ tiếng Việt cho chỉ mục từ khóa (BM25). Tắt thì tách theo khoảng trắng như
    # RAG cơ bản, để bảng 3.5.3 đo được từng cải tiến một.
    bm25_segmentation_enabled: bool = Field(default=True, alias="BM25_SEGMENTATION_ENABLED")
    # A1: đưa đoạn từ văn bản chính thức lên trước đoạn không chính thức (sắp xếp ổn định,
    # không lọc). Tắt để so với RAG cơ bản.
    official_priority_enabled: bool = Field(default=True, alias="OFFICIAL_PRIORITY_ENABLED")
    # A1 (QT5): nối câu khuyến cáo đối chiếu văn bản gốc cho chủ đề quan trọng.
    advisory_enabled: bool = Field(default=True, alias="ADVISORY_ENABLED")
    retrieval_mode: Literal["vector", "bm25", "hybrid"] = Field(default="hybrid", alias="RETRIEVAL_MODE")
    chunk_strategy: Literal["fixed", "legal"] = Field(default="legal", alias="CHUNK_STRATEGY")
    # Bộ đoạn chia cố định chỉ là đường cơ sở thực nghiệm (ADR 0002): tắt thì mọi luồng chia
    # đoạn chỉ sinh bộ legal và CHUNK_STRATEGY chỉ nhận legal.
    fixed_chunks_enabled: bool = Field(default=False, alias="FIXED_CHUNKS_ENABLED")
    cache_enabled: bool = Field(default=True, alias="CACHE_ENABLED")
    cache_ttl_days: int = Field(default=7, ge=1, le=90, alias="CACHE_TTL_DAYS")
    # Số câu hỏi liên quan sinh sau mỗi câu trả lời (CN04); 0 = tắt.
    related_questions_count: int = Field(default=3, ge=0, le=5, alias="RELATED_QUESTIONS_COUNT")
    # Số đoạn giữ lại sau xếp hạng lại làm tập để bốc câu hỏi liên quan (CN04); chỉ cấu hình
    # qua biến môi trường, không lưu trong config_store hay hiện trên trang Cấu hình.
    related_pool_size: int = Field(default=10, ge=1, le=50, alias="RELATED_POOL_SIZE")
    # Chạy thử câu hỏi liên quan trước khi hiện (mọi câu hỏi gợi ý phải trả lời được); tắt thì
    # không hiện câu hỏi liên quan nào, không quay về kiểu hiện câu chưa chạy thử.
    related_check_enabled: bool = Field(default=True, alias="RELATED_CHECK_ENABLED")
    # Hạn thời gian chung cho lượt chạy thử các câu hỏi liên quan của một câu trả lời.
    related_check_deadline_seconds: float = Field(default=20.0, ge=1.0, le=120.0, alias="RELATED_CHECK_DEADLINE_SECONDS")
    # Chu kỳ quét chạy thử câu hỏi phổ biến (giây); 0 = không chạy luồng nền.
    suggestion_check_interval_seconds: int = Field(default=60, ge=0, le=3600, alias="SUGGESTION_CHECK_INTERVAL_SECONDS")
    cors_origins_raw: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    # ==========================================
    # Admin authentication (FE-06)
    # ==========================================
    # Bật trang quản trị: cần cả email và mật khẩu; thiếu một trong hai (hoặc email sai
    # định dạng) thì login admin trả 503 và mọi route admin 401 (fail closed). Admin đăng
    # nhập ở /login như sinh viên; email trùng ADMIN_EMAIL được nhận là admin.
    admin_email: str | None = Field(default=None, alias="ADMIN_EMAIL")
    admin_password: str | None = Field(default=None, alias="ADMIN_PASSWORD")
    # Khóa ký cookie phiên admin; bỏ trống thì sinh ngẫu nhiên lúc khởi động (phiên mất khi restart).
    admin_session_secret: str | None = Field(default=None, alias="ADMIN_SESSION_SECRET")
    admin_session_ttl_hours: float = Field(default=12.0, gt=0, alias="ADMIN_SESSION_TTL_HOURS")
    # Đặt true khi chạy sau HTTPS; áp dụng cho cả cookie ptit_admin và ptit_user.
    cookie_secure: bool = Field(default=False, alias="COOKIE_SECURE")
    # Allowlist origin (scheme://host[:port]) cho base_url/endpoint LLM, phân tách bằng dấu phẩy.
    # Hỗ trợ host wildcard dạng https://*.openai.azure.com. Bỏ trống thì suy ra từ env lúc khởi động.
    llm_base_url_allowlist: str = Field(default="", alias="LLM_BASE_URL_ALLOWLIST")
    # IP/CIDR của reverse proxy tin cậy (nginx, Vite dev proxy), phân tách bằng dấu phẩy.
    # Chỉ khi request đi tới từ các địa chỉ này mới đọc X-Forwarded-For để lấy IP thật
    # cho chặn dò mật khẩu; bỏ trống thì dùng IP kết nối trực tiếp.
    trusted_proxy_ips: str = Field(default="", alias="TRUSTED_PROXY_IPS")
    # Khoá Fernet mã hoá API key khi lưu cấu hình runtime vào Postgres (app.core.config_crypto).
    # Nhiều khoá phân tách bằng dấu phẩy để xoay khoá. Bỏ trống thì không lưu được API key qua UI.
    config_encryption_key: str | None = Field(default=None, alias="CONFIG_ENCRYPTION_KEY")

    # ==========================================
    # Tài khoản người dùng (landing-user-auth)
    # ==========================================
    # Khóa ký cookie ptit_user; khác ADMIN_SESSION_SECRET. Bỏ trống thì sinh ngẫu nhiên lúc
    # khởi động (người dùng bị đăng xuất khi restart).
    user_session_secret: str | None = Field(default=None, alias="USER_SESSION_SECRET")
    user_session_ttl_days: float = Field(default=30.0, gt=0, alias="USER_SESSION_TTL_DAYS")
    # Khóa HMAC dùng chung với ứng dụng vỏ để ký danh tính sinh viên; bỏ trống = tắt /auth/shell.
    shell_shared_secret: str | None = Field(default=None, alias="SHELL_SHARED_SECRET")
    shell_token_max_age_seconds: int = Field(default=60, ge=30, alias="SHELL_TOKEN_MAX_AGE_SECONDS")
    # Chặn dò: quá N lần sai (đăng nhập theo IP + mã SV) trong cửa sổ thời gian thì trả 429.
    user_auth_max_failures: int = Field(default=5, ge=1, alias="USER_AUTH_MAX_FAILURES")
    user_auth_window_seconds: float = Field(default=300.0, gt=0, alias="USER_AUTH_WINDOW_SECONDS")

    # ==========================================
    # Chống lạm dụng /api/chat (BE-10)
    # ==========================================
    # Độ dài tối đa của câu hỏi (ký tự, đếm cả khoảng trắng); vượt thì 422.
    chat_message_max_chars: int = Field(default=2000, ge=1, alias="CHAT_MESSAGE_MAX_CHARS")
    # false -> bỏ hạn mức theo owner/IP và khóa một lượt đang chạy; vẫn kiểm tra độ dài.
    chat_rate_limit_enabled: bool = Field(default=True, alias="CHAT_RATE_LIMIT_ENABLED")
    # Số câu hỏi theo owner (tài khoản hoặc phiên ẩn danh) và theo IP; <= 0 tắt riêng ngưỡng đó.
    chat_rate_owner_per_minute: int = Field(default=10, alias="CHAT_RATE_OWNER_PER_MINUTE")
    chat_rate_owner_per_day: int = Field(default=200, alias="CHAT_RATE_OWNER_PER_DAY")
    chat_rate_ip_per_minute: int = Field(default=60, alias="CHAT_RATE_IP_PER_MINUTE")
    chat_rate_ip_per_day: int = Field(default=2000, alias="CHAT_RATE_IP_PER_DAY")
    # Khóa "một lượt đang chạy" tự hết hạn sau TTL nếu không được nhả (dự phòng).
    chat_active_slot_ttl_seconds: float = Field(default=600.0, gt=0, alias="CHAT_ACTIVE_SLOT_TTL_SECONDS")
    # Số khóa owner/IP tối đa giữ trong bộ nhớ cho mỗi limiter; vượt thì bỏ khóa ít dùng nhất.
    chat_rate_limit_max_keys: int = Field(default=100000, ge=1, alias="CHAT_RATE_LIMIT_MAX_KEYS")

    @field_validator(
        "retrieval_min_vector_score",
        "retrieval_min_rerank_score",
        "retrieval_min_bm25_folded_norm_score",
        "hybrid_folded_vector_weight",
        "embedding_batch_size",
        "query_llm_reasoning_effort",
        mode="before",
    )
    @classmethod
    def _blank_threshold_is_unset(cls, value: object) -> object:
        """`RETRIEVAL_MIN_VECTOR_SCORE=` hay `EMBEDDING_BATCH_SIZE=` trống nghĩa là dùng mặc định.

        Riêng `QUERY_LLM_REASONING_EFFORT=` trống nghĩa là không gửi mức suy luận.
        """
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("embedding_document_timeout_seconds", mode="before")
    @classmethod
    def _blank_document_timeout_uses_default(cls, value: object) -> object:
        """`EMBEDDING_DOCUMENT_TIMEOUT_SECONDS=` để trống thì dùng mặc định 60 giây."""
        if isinstance(value, str) and not value.strip():
            return 60.0
        return value

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins_raw.split(",") if origin.strip()]

    def model_post_init(self, __context: object) -> None:
        self.documents_path = _resolve_project_path(self.documents_path)
        self.converted_documents_path = _resolve_project_path(self.converted_documents_path)
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            self.database_url = "postgresql+psycopg://" + url.removeprefix("postgres://")
        elif url.startswith("postgresql://") and not url.startswith("postgresql+"):
            self.database_url = "postgresql+psycopg://" + url.removeprefix("postgresql://")
        else:
            self.database_url = url

    @property
    def is_postgres(self) -> bool:
        return "postgres" in self.database_url

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def database_path(self) -> Path:
        return PROJECT_ROOT / "backend/storage"



def _resolve_project_path(path: Path) -> Path:
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

# Snapshot initial defaults for reset capability
_INITIAL_SETTINGS = settings.model_dump()

# Reset cấu hình RAG qua POST /config/reset không được đụng tới cấu hình xác thực:
# đổi các trường này có thể khoá admin khỏi hệ thống (ví dụ env không đặt ADMIN_PASSWORD).
_RESET_EXCLUDED_FIELDS = frozenset(
    {
        "admin_email",
        "admin_password",
        "admin_session_secret",
        "admin_session_ttl_hours",
        "cookie_secure",
        "config_encryption_key",
        "llm_base_url_allowlist",
        "trusted_proxy_ips",
        "user_session_secret",
        "user_session_ttl_days",
        "shell_shared_secret",
        "shell_token_max_age_seconds",
        "user_auth_max_failures",
        "user_auth_window_seconds",
        # Chống lạm dụng chat (BE-10): chỉ cấu hình qua env.
        "chat_message_max_chars",
        "chat_rate_limit_enabled",
        "chat_rate_owner_per_minute",
        "chat_rate_owner_per_day",
        "chat_rate_ip_per_minute",
        "chat_rate_ip_per_day",
        "chat_active_slot_ttl_seconds",
        "chat_rate_limit_max_keys",
        # Embedder đã tạo lúc khởi động (có thể từ profile embedding); reset không đổi được
        # mô hình đang chạy nên giữ nguyên để GET /config phản ánh đúng. Lựa chọn
        # embedding_profile_id vẫn bị reset và có hiệu lực ở lần khởi động sau.
        "embedding_provider",
        "embedding_model",
        "embedding_api_key",
        "embedding_base_url",
        "embedding_dimension",
        "embedding_batch_size",
        "embedding_document_timeout_seconds",
    }
)


# ==========================================
# Allowlist URL LLM (FE-06, AC-02)
# ==========================================
def _parse_origin(value: str) -> tuple[str, str, int | None] | None:
    """Phân tích `scheme://host[:port]`; trả về None nếu không tách được host hợp lệ."""
    try:
        parts = urlsplit(value.strip())
        port = parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        return None
    host = (parts.hostname or "").lower()
    if not host:
        return None
    return scheme, host, port


def _normalized_port(port: int | None, scheme: str) -> int | None:
    if port is None:
        return None
    if scheme == "http" and port == 80:
        return None
    if scheme == "https" and port == 443:
        return None
    return port


def _origin_string(scheme: str, host: str, port: int | None) -> str:
    port = _normalized_port(port, scheme)
    return f"{scheme}://{host}" + (f":{port}" if port is not None else "")


def _host_matches(pattern: str, host: str) -> bool:
    if pattern.startswith("*."):
        suffix = pattern[1:]  # ".openai.azure.com"
        return host.endswith(suffix) and len(host) > len(suffix)
    return pattern == host


# Dịch vụ rerank công khai nhập qua Base URL: Cohere/Jina (API chuẩn Cohere, `POST /rerank`) và
# Qwen DashScope ở các vùng có mô hình rerank (Singapore, Bắc Kinh; domain workspace
# `*.maas.aliyuncs.com` thì admin tự thêm). Origin HTTPS cố định của nhà cung cấp, không trỏ vào
# mạng nội bộ, nên được phép sẵn khi LLM_BASE_URL_ALLOWLIST trống để admin chọn được mà không
# phải sửa `.env`.
_BUILTIN_RERANK_API_ORIGINS = (
    "https://api.cohere.com",
    "https://api.cohere.ai",
    "https://api.jina.ai",
    "https://maas.qwencloudapi.com",
    "https://ap-southeast-1.maas.qwencloudapi.com",
    "https://cn-beijing.maas.qwencloudapi.com",
    "https://dashscope-intl.aliyuncs.com",
    "https://dashscope.aliyuncs.com",
)


# Trường URL mà origin được thêm vào allowlist mặc định khi LLM_BASE_URL_ALLOWLIST trống.
DEFAULT_ALLOWLIST_URL_FIELDS = (
    "openai_base_url",
    "openai_compatible_base_url",
    "ollama_base_url",
    "azure_openai_endpoint",
    "reranker_base_url",
    "embedding_base_url",
    "query_llm_base_url",
    "query_llm_endpoint",
)


def url_origin(value: str | None) -> str | None:
    """Origin `scheme://host[:port]` của một URL; None nếu không tách được."""
    parsed = _parse_origin(str(value or ""))
    return _origin_string(*parsed) if parsed is not None else None


def _default_llm_url_allowlist(initial: dict | None = None) -> list[str]:
    """Allowlist mặc định: origin các URL LLM đọc từ env lúc khởi động + api.openai.com
    + các dịch vụ rerank công khai trong `_BUILTIN_RERANK_API_ORIGINS`.

    Dùng `_INITIAL_SETTINGS` (snapshot lúc import) chứ không phải settings runtime,
    vì PUT /config có thể đã đổi giá trị các trường này sau khi khởi động. ``initial``
    thay snapshot đó (scripts.materialize_env_overrides tính allowlist sau khi bỏ dòng `.env`).
    """
    source = _INITIAL_SETTINGS if initial is None else initial
    entries = ["https://api.openai.com", *_BUILTIN_RERANK_API_ORIGINS]
    for field in DEFAULT_ALLOWLIST_URL_FIELDS:
        parsed = _parse_origin(str(source.get(field) or ""))
        if parsed is not None:
            entries.append(_origin_string(*parsed))
    # Giữ thứ tự ổn định và bỏ trùng lặp.
    return list(dict.fromkeys(entries))


def llm_url_allowlist() -> list[str]:
    """Danh sách origin được phép dùng cho base_url/endpoint LLM."""
    raw = (settings.llm_base_url_allowlist or "").strip()
    if not raw:
        return _default_llm_url_allowlist()
    entries = [entry.strip() for entry in raw.split(",") if entry.strip()]
    return list(dict.fromkeys(entries))


def validate_llm_url(value: str | None, allowlist: list[str] | None = None) -> None:
    """Kiểm tra một URL LLM trước khi ghi vào cấu hình hoặc tạo provider.

    Giá trị rỗng/None được phép (provider dùng mặc định của SDK). Vi phạm raise
    `ConfigValidationError`; caller phải từ chối trước khi đổi setting nào khác.
    ``allowlist`` thay allowlist hiện hành (mặc định ``llm_url_allowlist()``).
    """
    if value is None or not str(value).strip():
        return
    raw = str(value).strip()
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError as exc:
        raise ConfigValidationError(f"URL LLM không hợp lệ: {raw}") from exc

    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise ConfigValidationError("URL LLM phải dùng http hoặc https.")
    if parts.username is not None or parts.password is not None:
        raise ConfigValidationError("URL LLM không được chứa thông tin đăng nhập (user:pass).")
    host = (parts.hostname or "").lower()
    if not host:
        raise ConfigValidationError("URL LLM thiếu tên host.")

    port = _normalized_port(port, scheme)
    for entry in llm_url_allowlist() if allowlist is None else allowlist:
        parsed = _parse_origin(entry)
        if parsed is None:
            continue
        entry_scheme, entry_host, entry_port = parsed
        if entry_scheme != scheme:
            continue
        if not _host_matches(entry_host, host):
            continue
        # So khớp origin chặt: entry không có cổng chỉ khớp cổng mặc định/bỏ trống.
        if _normalized_port(entry_port, entry_scheme) == port:
            return

    origin = _origin_string(scheme, host, port)
    raise ConfigValidationError(f"Host '{origin}' không nằm trong LLM_BASE_URL_ALLOWLIST.")


# Trường URL LLM trong payload PUT /config cần kiểm tra trước khi ghi setting nào.
_LLM_URL_PAYLOAD_FIELDS = (
    "openai_base_url",
    "openai_compatible_base_url",
    "azure_openai_endpoint",
    "base_url",
)


def _validate_llm_urls_in_payload(payload: dict) -> None:
    """Kiểm toàn bộ trường URL LLM trong payload trước khi đổi bất kỳ setting nào."""
    llm = payload.get("llm") or {}
    for field in _LLM_URL_PAYLOAD_FIELDS:
        if field in llm:
            validate_llm_url(llm[field])


def _mask_api_key(key: str | None) -> str | None:
    if not key:
        return None
    cleaned = key.strip()
    if len(cleaned) <= 8:
        return "••••••••"
    return f"{cleaned[:3]}••••••••{cleaned[-4:]}"


def get_runtime_config_dict() -> dict:
    """Return a comprehensive runtime configuration dictionary with masked API keys."""
    from app.generation.confidence import RERANK_THRESHOLDS, VECTOR_THRESHOLDS, thresholds_from_settings
    from app.retrieval.reranker import API_RERANK_PROVIDERS

    gate = thresholds_from_settings()
    provider = settings.llm_provider.lower()
    
    has_active_key = False
    active_model = settings.openai_model
    active_base_url = settings.openai_base_url

    if provider in ("openai",):
        has_active_key = bool(settings.openai_api_key)
        active_model = settings.openai_model
        active_base_url = settings.openai_base_url
    elif provider in ("gemini", "google"):
        has_active_key = bool(settings.gemini_api_key)
        active_model = settings.gemini_model
        active_base_url = None
    elif provider in ("azure", "azure_openai"):
        has_active_key = bool(settings.azure_openai_api_key)
        active_model = settings.azure_openai_deployment_name or "azure-default"
        active_base_url = settings.azure_openai_endpoint
    elif provider in ("openai_compatible", "local", "ollama", "vllm"):
        has_active_key = bool(settings.openai_compatible_api_key) or True  # local often no key needed
        active_model = settings.openai_compatible_model
        active_base_url = settings.openai_compatible_base_url

    return {
        "llm": {
            "provider": settings.llm_provider,
            "model": active_model,
            "temperature": settings.llm_temperature,
            "timeout": settings.llm_timeout,
            "max_retries": settings.llm_max_retries,
            "has_api_key": has_active_key,
            "base_url": active_base_url,
            "openai_model": settings.openai_model,
            "openai_has_key": bool(settings.openai_api_key),
            "gemini_model": settings.gemini_model,
            "gemini_has_key": bool(settings.gemini_api_key),
            "azure_openai_endpoint": settings.azure_openai_endpoint,
            "azure_openai_deployment_name": settings.azure_openai_deployment_name,
            "azure_openai_api_version": settings.azure_openai_api_version,
            "azure_has_key": bool(settings.azure_openai_api_key),
            "openai_compatible_base_url": settings.openai_compatible_base_url,
            "openai_compatible_model": settings.openai_compatible_model,
            "openai_compatible_has_key": bool(settings.openai_compatible_api_key),
        },
        "retrieval": {
            "multi_query_enabled": settings.multi_query_enabled,
            "multi_query_use_llm": settings.multi_query_use_llm,
            "multi_query_count": settings.multi_query_count,
            "query_rewrite_use_llm": settings.query_rewrite_use_llm,
            "query_correction_enabled": settings.query_correction_enabled,
            "query_decomposition_enabled": settings.query_decomposition_enabled,
            "query_decomposition_max_queries": settings.query_decomposition_max_queries,
            "top_k": settings.retrieval_default_top_k,
            "max_top_k": settings.retrieval_max_top_k,
            "hybrid_vector_weight": settings.hybrid_vector_weight,
            "hybrid_folded_vector_weight": settings.hybrid_folded_vector_weight,
            "hybrid_candidate_multiplier": settings.hybrid_candidate_multiplier,
            "hybrid_rrf_k": settings.hybrid_rrf_k,
            # A1: tách từ tiếng Việt cho BM25 và ưu tiên văn bản chính thức (tab Tham số).
            "bm25_segmentation_enabled": settings.bm25_segmentation_enabled,
            "official_priority_enabled": settings.official_priority_enabled,
            # A1 (QT4, ticket 15): nêu đối tượng áp dụng trong prompt (tab Tham số).
            "audience_context_enabled": settings.audience_context_enabled,
        },
        "reranker": {
            "enabled": settings.reranker_enabled,
            "provider": settings.reranker_provider,
            "model": settings.reranker_model,
            "candidate_multiplier": settings.reranker_candidate_multiplier,
            "vector_weight": settings.reranker_vector_weight,
            "bm25_weight": settings.reranker_bm25_weight,
            "lexical_weight": settings.reranker_lexical_weight,
        },
        "experiment": {
            "normalization_enabled": settings.normalization_enabled,
            "follow_up_rewrite_enabled": settings.follow_up_rewrite_enabled,
            # Bước LLM trước truy xuất; vẫn có trong khối "retrieval" để client cũ đọc được.
            "query_correction_enabled": settings.query_correction_enabled,
            "query_rewrite_use_llm": settings.query_rewrite_use_llm,
            "multi_query_enabled": settings.multi_query_enabled,
            "multi_query_use_llm": settings.multi_query_use_llm,
            "query_decomposition_enabled": settings.query_decomposition_enabled,
            "retrieval_mode": settings.retrieval_mode,
            "reranker_enabled": settings.reranker_enabled,
            "cache_enabled": settings.cache_enabled,
            "audience_priority_enabled": settings.audience_priority_enabled,
            # Vẫn giữ trong khối "retrieval" để client cũ đọc được.
            "audience_context_enabled": settings.audience_context_enabled,
            "official_priority_enabled": settings.official_priority_enabled,
            "graph_curriculum_enabled": settings.graph_curriculum_enabled,
            "graph_regulation_enabled": settings.graph_regulation_enabled,
            "graph_aggregate_enabled": settings.graph_aggregate_enabled,
        },
        "guardrails": {
            "scope_enabled": settings.guardrail_scope_enabled,
            # Ngưỡng hiệu lực (bảng theo model hoặc ghi đè); None khi model chưa hiệu chỉnh.
            "min_vector_score": gate.min_vector_score,
            # QT2: ngưỡng chọn nhóm cho câu không đủ căn cứ (luôn thấp hơn ngưỡng trên).
            "min_group_vector_score": settings.retrieval_min_group_vector_score,
            "min_bm25_score": settings.retrieval_min_bm25_score,
            "min_bm25_norm_score": gate.min_bm25_norm_score,
            "min_bm25_folded_norm_score": gate.min_bm25_folded_norm_score,
            "min_rerank_score": gate.min_rerank_score,
            "vector_threshold_source": gate.vector_source,
            # Giá trị bảng hiệu chỉnh (None nếu model chưa có): UI dùng cho "Dùng giá trị hiệu chỉnh".
            "calibrated_min_vector_score": VECTOR_THRESHOLDS.get(gate.embedding_model),
            "rerank_threshold_source": gate.rerank_source,
            # Bảng chỉ hiệu chỉnh cho cross-encoder; điểm của rerank API khác thang đo (D-03).
            "calibrated_min_rerank_score": (
                RERANK_THRESHOLDS.get(settings.reranker_model) if settings.reranker_provider == "cross-encoder" else None
            ),
        },
        "conversation": {
            "memory_enabled": settings.conversation_memory_enabled,
            "max_messages": settings.conversation_memory_max_messages,
            "max_chars": settings.conversation_memory_max_chars,
        },
        "answer": {
            "turn_deadline_seconds": settings.llm_turn_deadline_seconds,
            "reasoning_stream_enabled": settings.llm_reasoning_stream_enabled,
            "related_questions_count": settings.related_questions_count,
            "related_check_enabled": settings.related_check_enabled,
            "cache_ttl_days": settings.cache_ttl_days,
            # A1 (QT5): nối khuyến cáo đối chiếu văn bản gốc (tab Tham số).
            "advisory_enabled": settings.advisory_enabled,
        },
        # Các trường kích thước chỉ đọc (`.env`, hiệu lực ở lần chia đoạn sau); chiến lược chia
        # đoạn, bộ đoạn cố định và tự nhận diện bản scan chỉnh được ở tab Tham số.
        "chunking": {
            "chunk_size": settings.chunk_size,
            "chunk_overlap": settings.chunk_overlap,
            "parent_child_enabled": settings.parent_child_chunking_enabled,
            "child_chunk_size": settings.child_chunk_size,
            "child_chunk_overlap": settings.child_chunk_overlap,
            "min_child_chunk_chars": settings.min_child_chunk_chars,
            "chunk_strategy": settings.chunk_strategy,
            "fixed_chunks_enabled": settings.fixed_chunks_enabled,
            "scan_detection_enabled": settings.scan_detection_enabled,
            "applies": "next_chunk",
        },
        "tuning_defaults": {key: code_default(field) for key, field in TUNING_FIELDS.items()},
        "embedding": {
            "provider": settings.embedding_provider,
            "model": settings.embedding_model,
        },
        "available_providers": {
            "llm": ["openai", "gemini", "azure", "openai_compatible", "anthropic", "deepseek", "cohere", "qwen"],
            "embedding": [
                "openai",
                "sentence-transformers",
                "voyage",
                "cohere",
                "gemini",
                "jina",
                "openai_compatible",
            ],
            "reranker": ["heuristic", "cross-encoder", *API_RERANK_PROVIDERS],
        },
    }


EXPERIMENT_CHOICES = {"retrieval_mode": ("vector", "bm25", "hybrid"), "chunk_strategy": ("fixed", "legal")}


class TunableRange(NamedTuple):
    """Miền giá trị PUT /config nhận cho một trường của tab Tham số.

    Chặt hơn ràng buộc ``Field`` ở vài trường nhưng chỉ áp khi ghi qua API: `.env` cũ vẫn
    khởi động được.
    """

    field: str
    kind: type
    minimum: float | None = None
    maximum: float | None = None
    # True: `null` tường minh đặt trường thành None; False: `null` bị từ chối (422).
    nullable: bool = False


# Trường thêm vào PUT /config cùng tab Tham số. Sai kiểu/miền thì từ chối cả request (422);
# các trường cũ (top_k, multi_query_count, ...) vẫn kẹp về biên như trước.
TUNABLE_RANGES: dict[tuple[str, str], TunableRange] = {
    ("retrieval", "bm25_segmentation_enabled"): TunableRange("bm25_segmentation_enabled", bool),
    # Các cờ chia đoạn chỉnh được ở tab Tham số (kích thước đoạn vẫn chỉ đọc).
    ("chunking", "fixed_chunks_enabled"): TunableRange("fixed_chunks_enabled", bool),
    ("chunking", "scan_detection_enabled"): TunableRange("scan_detection_enabled", bool),
    ("answer", "advisory_enabled"): TunableRange("advisory_enabled", bool),
    ("retrieval", "hybrid_folded_vector_weight"): TunableRange(
        "hybrid_folded_vector_weight", float, 0.0, 1.0, nullable=True
    ),
    ("retrieval", "hybrid_candidate_multiplier"): TunableRange("hybrid_candidate_multiplier", int, 1, 10),
    ("retrieval", "hybrid_rrf_k"): TunableRange("hybrid_rrf_k", int, 1, 1000),
    ("reranker", "vector_weight"): TunableRange("reranker_vector_weight", float, 0.0, 1.0),
    ("reranker", "bm25_weight"): TunableRange("reranker_bm25_weight", float, 0.0, 1.0),
    ("reranker", "lexical_weight"): TunableRange("reranker_lexical_weight", float, 0.0, 1.0),
    ("conversation", "memory_enabled"): TunableRange("conversation_memory_enabled", bool),
    ("conversation", "max_messages"): TunableRange("conversation_memory_max_messages", int, 0, 50),
    ("conversation", "max_chars"): TunableRange("conversation_memory_max_chars", int, 0, 50000),
    # Dưới proxy_read_timeout 300s của nginx.
    ("answer", "turn_deadline_seconds"): TunableRange("llm_turn_deadline_seconds", float, 5.0, 290.0),
    ("answer", "reasoning_stream_enabled"): TunableRange("llm_reasoning_stream_enabled", bool),
    ("answer", "related_questions_count"): TunableRange("related_questions_count", int, 0, 5),
    ("answer", "related_check_enabled"): TunableRange("related_check_enabled", bool),
    ("answer", "cache_ttl_days"): TunableRange("cache_ttl_days", int, 1, 90),
    # QT2: ngưỡng chọn nhóm cho câu không đủ căn cứ (điểm vector đoạn đứng đầu). Ngưỡng căn cứ
    # dùng `guardrails.min_vector_score`; ngưỡng này phải thấp hơn để nhánh đoán nhóm còn chạy.
    ("guardrails", "min_group_vector_score"): TunableRange(
        "retrieval_min_group_vector_score", float, 0.0, 1.0
    ),
}

# Mọi trường của tab Tham số ("<khối>.<khóa>" của GET /config → trường Settings), để trả
# mặc định code trong `tuning_defaults` cho nút "Mặc định".
TUNING_FIELDS: dict[str, str] = {
    "llm.temperature": "llm_temperature",
    "llm.timeout": "llm_timeout",
    "llm.max_retries": "llm_max_retries",
    "retrieval.top_k": "retrieval_default_top_k",
    "retrieval.hybrid_vector_weight": "hybrid_vector_weight",
    "retrieval.multi_query_count": "multi_query_count",
    "retrieval.query_decomposition_max_queries": "query_decomposition_max_queries",
    "reranker.candidate_multiplier": "reranker_candidate_multiplier",
    "guardrails.scope_enabled": "guardrail_scope_enabled",
    "guardrails.min_vector_score": "retrieval_min_vector_score",
    "guardrails.min_bm25_norm_score": "retrieval_min_bm25_norm_score",
    "guardrails.min_bm25_folded_norm_score": "retrieval_min_bm25_folded_norm_score",
    "guardrails.min_rerank_score": "retrieval_min_rerank_score",
    "chunking.chunk_strategy": "chunk_strategy",
    **{f"{block}.{key}": spec.field for (block, key), spec in TUNABLE_RANGES.items()},
}


def code_default(field: str) -> object:
    """Mặc định khai báo trong code của một trường Settings (không đọc `.env`/biến môi trường)."""
    return Settings.model_fields[field].get_default(call_default_factory=True)


def _validate_tunable_fields(payload: dict) -> None:
    """Kiểm kiểu và miền các trường trong TUNABLE_RANGES trước khi đổi setting nào."""
    for (block_name, key), spec in TUNABLE_RANGES.items():
        block = payload.get(block_name) or {}
        if key not in block:
            continue
        value = block[key]
        name = f"{block_name}.{key}"
        if value is None:
            if spec.nullable:
                continue
            raise ConfigValidationError(f"{name} không được để trống (null).")
        if spec.kind is bool:
            if not isinstance(value, bool):
                raise ConfigValidationError(f"{name} phải là true hoặc false.")
            continue
        # bool là lớp con của int: `true` không được lọt thành 1.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ConfigValidationError(f"{name} phải là số.")
        if spec.kind is int and not isinstance(value, int):
            raise ConfigValidationError(f"{name} phải là số nguyên.")
        if not math.isfinite(value) or not spec.minimum <= value <= spec.maximum:
            raise ConfigValidationError(f"{name} phải trong khoảng {spec.minimum:g}..{spec.maximum:g}.")


def _apply_tunable_fields(payload: dict) -> None:
    for (block_name, key), spec in TUNABLE_RANGES.items():
        block = payload.get(block_name) or {}
        if key in block:
            value = block[key]
            setattr(settings, spec.field, value if value is None or spec.kind is bool else spec.kind(value))


def _validate_experiment_choices(payload: dict) -> None:
    experiment = payload.get("experiment") or {}
    chunking = payload.get("chunking") or {}
    for key, allowed in EXPERIMENT_CHOICES.items():
        value = experiment.get(key)
        if value is not None and value not in allowed:
            raise ConfigValidationError(f"{key} phải là một trong: {', '.join(allowed)}.")
    chunk_strategy_from_chunking = chunking.get("chunk_strategy")
    if chunk_strategy_from_chunking is not None and chunk_strategy_from_chunking not in EXPERIMENT_CHOICES["chunk_strategy"]:
        raise ConfigValidationError(
            f"chunk_strategy phải là một trong: {', '.join(EXPERIMENT_CHOICES['chunk_strategy'])}."
        )
    fixed_enabled = chunking.get("fixed_chunks_enabled")
    if fixed_enabled is None:
        fixed_enabled = experiment.get("fixed_chunks_enabled")
    if fixed_enabled is None:
        fixed_enabled = settings.fixed_chunks_enabled
    requested_strategy = (
        chunk_strategy_from_chunking if chunk_strategy_from_chunking is not None else experiment.get("chunk_strategy")
    )
    if requested_strategy == "fixed" and not fixed_enabled:
        raise ConfigValidationError(
            "Bộ đoạn chia cố định đang tắt: bật FIXED_CHUNKS_ENABLED trước khi chọn chunk_strategy = fixed."
        )


def enforce_fixed_chunks_flag() -> bool:
    """Đưa ``chunk_strategy`` về ``legal`` khi cờ bộ đoạn cố định tắt; trả True nếu đã đổi.

    Cờ tắt thì kho không sinh bộ ``fixed``: để ``fixed`` thì truy xuất trả rỗng.
    """
    if settings.fixed_chunks_enabled or settings.chunk_strategy != "fixed":
        return False
    settings.chunk_strategy = "legal"
    return True


def update_runtime_config(payload: dict) -> dict:
    """Update runtime settings in-memory and return refreshed config dict."""
    from app.generation.confidence import effective_vector_override, thresholds_from_settings

    # Kiểm URL trước khi chạm vào setting nào: request vi phạm bị từ chối toàn bộ.
    _validate_llm_urls_in_payload(payload)
    _validate_experiment_choices(payload)
    _validate_tunable_fields(payload)
    llm = payload.get("llm") or {}
    if "provider" in llm and llm["provider"]:
        settings.llm_provider = str(llm["provider"]).strip().lower()
    if "temperature" in llm and llm["temperature"] is not None:
        settings.llm_temperature = max(0.0, min(2.0, float(llm["temperature"])))
    if "timeout" in llm and llm["timeout"] is not None:
        settings.llm_timeout = max(1.0, float(llm["timeout"]))
    if "max_retries" in llm and llm["max_retries"] is not None:
        settings.llm_max_retries = max(0, int(llm["max_retries"]))

    # Specific LLM Provider fields
    if "openai_model" in llm and llm["openai_model"]:
        settings.openai_model = str(llm["openai_model"]).strip()
    if "openai_api_key" in llm and llm["openai_api_key"] is not None and llm["openai_api_key"] != "":
        settings.openai_api_key = str(llm["openai_api_key"]).strip()
    if "openai_base_url" in llm:
        settings.openai_base_url = str(llm["openai_base_url"]).strip() if llm["openai_base_url"] else None

    if "gemini_model" in llm and llm["gemini_model"]:
        settings.gemini_model = str(llm["gemini_model"]).strip()
    if "gemini_api_key" in llm and llm["gemini_api_key"] is not None and llm["gemini_api_key"] != "":
        settings.gemini_api_key = str(llm["gemini_api_key"]).strip()

    if "azure_openai_api_key" in llm and llm["azure_openai_api_key"] is not None and llm["azure_openai_api_key"] != "":
        settings.azure_openai_api_key = str(llm["azure_openai_api_key"]).strip()
    if "azure_openai_endpoint" in llm and llm["azure_openai_endpoint"]:
        settings.azure_openai_endpoint = str(llm["azure_openai_endpoint"]).strip()
    if "azure_openai_deployment_name" in llm and llm["azure_openai_deployment_name"]:
        settings.azure_openai_deployment_name = str(llm["azure_openai_deployment_name"]).strip()
    if "azure_openai_api_version" in llm and llm["azure_openai_api_version"]:
        settings.azure_openai_api_version = str(llm["azure_openai_api_version"]).strip()

    if "openai_compatible_base_url" in llm and llm["openai_compatible_base_url"]:
        settings.openai_compatible_base_url = str(llm["openai_compatible_base_url"]).strip()
    if "openai_compatible_api_key" in llm and llm["openai_compatible_api_key"] is not None:
        settings.openai_compatible_api_key = str(llm["openai_compatible_api_key"]).strip() or None
    if "openai_compatible_model" in llm and llm["openai_compatible_model"]:
        settings.openai_compatible_model = str(llm["openai_compatible_model"]).strip()

    # Generic api_key / base_url / model field mapping to current active provider
    if "base_url" in llm and llm["base_url"]:
        b_val = str(llm["base_url"]).strip()
        curr_provider = settings.llm_provider.lower()
        if curr_provider in ("openai",):
            settings.openai_base_url = b_val
        elif curr_provider in ("openai_compatible", "local", "ollama", "vllm", "deepseek", "moonshot", "tongyi", "qwen", "zhipu", "xai"):
            settings.openai_compatible_base_url = b_val

    if "api_key" in llm and llm["api_key"] is not None and llm["api_key"] != "":
        key_val = str(llm["api_key"]).strip()
        curr_provider = settings.llm_provider.lower()
        if curr_provider in ("openai",):
            settings.openai_api_key = key_val
        elif curr_provider in ("gemini", "google"):
            settings.gemini_api_key = key_val
        elif curr_provider in ("azure", "azure_openai"):
            settings.azure_openai_api_key = key_val
        elif curr_provider in ("openai_compatible", "local", "ollama", "vllm", "deepseek", "moonshot", "tongyi", "qwen", "zhipu", "xai"):
            settings.openai_compatible_api_key = key_val

    if "model" in llm and llm["model"]:
        model_val = str(llm["model"]).strip()
        curr_provider = settings.llm_provider.lower()
        if curr_provider in ("openai",):
            settings.openai_model = model_val
        elif curr_provider in ("gemini", "google"):
            settings.gemini_model = model_val
        elif curr_provider in ("azure", "azure_openai"):
            settings.azure_openai_deployment_name = model_val
        elif curr_provider in ("openai_compatible", "local", "ollama", "vllm", "deepseek", "moonshot", "tongyi", "qwen", "zhipu", "xai"):
            settings.openai_compatible_model = model_val

    # Retrieval
    retrieval = payload.get("retrieval") or {}
    if "multi_query_enabled" in retrieval and retrieval["multi_query_enabled"] is not None:
        settings.multi_query_enabled = bool(retrieval["multi_query_enabled"])
    if "multi_query_use_llm" in retrieval and retrieval["multi_query_use_llm"] is not None:
        settings.multi_query_use_llm = bool(retrieval["multi_query_use_llm"])
    if "multi_query_count" in retrieval and retrieval["multi_query_count"] is not None:
        settings.multi_query_count = max(1, min(8, int(retrieval["multi_query_count"])))
    if "query_rewrite_use_llm" in retrieval and retrieval["query_rewrite_use_llm"] is not None:
        settings.query_rewrite_use_llm = bool(retrieval["query_rewrite_use_llm"])
    if "query_correction_enabled" in retrieval and retrieval["query_correction_enabled"] is not None:
        settings.query_correction_enabled = bool(retrieval["query_correction_enabled"])
    if "query_decomposition_enabled" in retrieval and retrieval["query_decomposition_enabled"] is not None:
        settings.query_decomposition_enabled = bool(retrieval["query_decomposition_enabled"])
    if (
        "query_decomposition_max_queries" in retrieval
        and retrieval["query_decomposition_max_queries"] is not None
    ):
        settings.query_decomposition_max_queries = max(
            2, min(5, int(retrieval["query_decomposition_max_queries"]))
        )
    if "top_k" in retrieval and retrieval["top_k"] is not None:
        settings.retrieval_default_top_k = max(1, min(20, int(retrieval["top_k"])))
    if "hybrid_vector_weight" in retrieval and retrieval["hybrid_vector_weight"] is not None:
        settings.hybrid_vector_weight = max(0.0, min(1.0, float(retrieval["hybrid_vector_weight"])))
    # Tương thích client cũ gửi qua khối `retrieval`; tab Chatbot gửi qua `experiment`.
    if "official_priority_enabled" in retrieval and retrieval["official_priority_enabled"] is not None:
        settings.official_priority_enabled = bool(retrieval["official_priority_enabled"])
    if "audience_context_enabled" in retrieval and retrieval["audience_context_enabled"] is not None:
        settings.audience_context_enabled = bool(retrieval["audience_context_enabled"])

    # Embedding
    embedding = payload.get("embedding") or {}
    if "provider" in embedding and embedding["provider"]:
        settings.embedding_provider = str(embedding["provider"]).strip().lower()
    if "model" in embedding and embedding["model"]:
        settings.embedding_model = str(embedding["model"]).strip()

    # Reranker
    reranker = payload.get("reranker") or {}
    if "enabled" in reranker and reranker["enabled"] is not None:
        settings.reranker_enabled = bool(reranker["enabled"])
    if "provider" in reranker and reranker["provider"]:
        settings.reranker_provider = str(reranker["provider"]).strip().lower()
    if "model" in reranker and reranker["model"]:
        settings.reranker_model = str(reranker["model"]).strip()
    if "candidate_multiplier" in reranker and reranker["candidate_multiplier"] is not None:
        settings.reranker_candidate_multiplier = max(1, min(8, int(reranker["candidate_multiplier"])))

    previous_strategy = settings.chunk_strategy
    # Trường tab Tham số áp trước khối `experiment` cho hai cờ đã chuyển sang tab Chatbot.
    _apply_tunable_fields(payload)

    # Cờ thực nghiệm (Bảng 2.25)
    experiment = payload.get("experiment") or {}
    for key in (
        "normalization_enabled",
        "follow_up_rewrite_enabled",
        "query_correction_enabled",
        "query_rewrite_use_llm",
        "multi_query_enabled",
        "multi_query_use_llm",
        "query_decomposition_enabled",
        "reranker_enabled",
        "cache_enabled",
        "audience_priority_enabled",
        "audience_context_enabled",
        "official_priority_enabled",
        "fixed_chunks_enabled",
        "graph_curriculum_enabled",
        "graph_regulation_enabled",
        "graph_aggregate_enabled",
    ):
        if experiment.get(key) is not None:
            setattr(settings, key, bool(experiment[key]))
    for key in EXPERIMENT_CHOICES:
        if experiment.get(key) is not None:
            setattr(settings, key, experiment[key])
    # Chiến lược chia đoạn và bộ đoạn cố định ở khối `chunking` (tab Tham số) thắng nếu gửi cùng lúc.
    chunking = payload.get("chunking") or {}
    if chunking.get("fixed_chunks_enabled") is not None:
        settings.fixed_chunks_enabled = bool(chunking["fixed_chunks_enabled"])
    if chunking.get("chunk_strategy") is not None:
        settings.chunk_strategy = chunking["chunk_strategy"]
    # Tắt cờ khi đang đo bộ fixed: quay về legal trong cùng lần lưu.
    enforce_fixed_chunks_flag()
    if settings.chunk_strategy != previous_strategy:
        _invalidate_keyword_index()

    # Guardrails
    guardrails = payload.get("guardrails") or {}
    if "scope_enabled" in guardrails and guardrails["scope_enabled"] is not None:
        settings.guardrail_scope_enabled = bool(guardrails["scope_enabled"])
    # Ngưỡng vector/rerank: không gửi khoá thì giữ nguyên; gửi `null` tường minh thì xoá ghi
    # đè, trả về giá trị `.env` lúc khởi động (save_overrides xoá dòng trong DB).
    if "min_vector_score" in guardrails and guardrails["min_vector_score"] is None:
        settings.retrieval_min_vector_score = _INITIAL_SETTINGS["retrieval_min_vector_score"]
    elif "min_vector_score" in guardrails:
        # Client cũ gửi lại ngưỡng đang hiển thị mỗi lần lưu: trùng ngưỡng hiệu lực (hoặc là
        # mặc định cũ 0.30) thì không biến nó thành ghi đè, để bảng theo model vẫn áp dụng.
        value = float(guardrails["min_vector_score"])
        if effective_vector_override(value) is not None and value != thresholds_from_settings().min_vector_score:
            settings.retrieval_min_vector_score = value
    if "min_bm25_score" in guardrails and guardrails["min_bm25_score"] is not None:
        settings.retrieval_min_bm25_score = float(guardrails["min_bm25_score"])
    if "min_bm25_norm_score" in guardrails and guardrails["min_bm25_norm_score"] is not None:
        settings.retrieval_min_bm25_norm_score = max(0.0, min(1.0, float(guardrails["min_bm25_norm_score"])))
    # null tắt tín hiệu bỏ dấu (như để trống RETRIEVAL_MIN_BM25_FOLDED_NORM_SCORE); quay về mặc
    # định thì gửi giá trị trong `tuning_defaults`.
    if "min_bm25_folded_norm_score" in guardrails and guardrails["min_bm25_folded_norm_score"] is None:
        settings.retrieval_min_bm25_folded_norm_score = None
    elif "min_bm25_folded_norm_score" in guardrails:
        settings.retrieval_min_bm25_folded_norm_score = max(
            0.0, min(1.0, float(guardrails["min_bm25_folded_norm_score"]))
        )
    if "min_rerank_score" in guardrails and guardrails["min_rerank_score"] is None:
        settings.retrieval_min_rerank_score = _INITIAL_SETTINGS["retrieval_min_rerank_score"]
    elif "min_rerank_score" in guardrails:
        value = float(guardrails["min_rerank_score"])
        if value != thresholds_from_settings().min_rerank_score:
            settings.retrieval_min_rerank_score = value

    return get_runtime_config_dict()


def reset_runtime_config() -> dict:
    """Reset runtime configuration back to fresh default settings."""
    fresh = Settings()
    for field_name in Settings.model_fields.keys():
        if field_name in _RESET_EXCLUDED_FIELDS:
            continue
        if hasattr(settings, field_name) and hasattr(fresh, field_name):
            setattr(settings, field_name, getattr(fresh, field_name))
    enforce_fixed_chunks_flag()
    # CHUNK_STRATEGY có thể đã quay về mặc định: chỉ mục BM25 phải dựng lại theo bộ đoạn mới.
    _invalidate_keyword_index()
    return get_runtime_config_dict()


def _invalidate_keyword_index() -> None:
    # Import muộn: app.retrieval.bm25 import settings từ module này.
    from app.retrieval.bm25 import invalidate_bm25_cache

    invalidate_bm25_cache()
