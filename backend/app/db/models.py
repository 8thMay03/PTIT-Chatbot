from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.core.vn_time import today_vn


class Base(DeclarativeBase):
    pass


def _file_name_default(context) -> str:
    # Tên tệp gốc lấy từ đường dẫn lưu khi pipeline chưa ghi riêng (mục 2.6, documents.file_name).
    return Path(str(context.get_current_parameters().get("storage_path") or "")).name or "tai-lieu"


def _partial(where: str) -> dict:
    # Chỉ mục bộ phận cho cả PostgreSQL và SQLite (test dựng CSDL bằng SQLite).
    return {"postgresql_where": text(where), "sqlite_where": text(where)}


class User(Base):
    """Tài khoản người dùng, bảng users mục 2.6. Đăng nhập bằng mã SV (CN01) thay email ở bước sau."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("auth_source IN ('password', 'shell')", name="ck_users_auth_source"),
        CheckConstraint("role IN ('student', 'admin')", name="ck_users_role"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    # Đã chuẩn hoá (trim + chữ thường) trước khi ghi nên unique không phân biệt hoa/thường.
    email: Mapped[str | None] = mapped_column(String(254), unique=True, nullable=True)
    student_code: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    # Chuỗi `scrypt$n$r$p$<salt_b64>$<hash_b64>` (app.core.user_auth); không bao giờ là mật khẩu gốc.
    password_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    auth_source: Mapped[str] = mapped_column(String(10), nullable=False, default="password", server_default="password")
    role: Mapped[str] = mapped_column(String(10), nullable=False, default="student", server_default="student")
    cohort: Mapped[str | None] = mapped_column(String(10), nullable=True)  # khóa, ví dụ D24
    major: Mapped[str | None] = mapped_column(String(100), nullable=True)  # ngành
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AppConfigOverride(Base):
    """Cấu hình runtime admin đã đổi so với `.env` (app.core.config_store).

    Mỗi dòng là một trường Settings. Trường thường nằm ở `value`; secret (API key)
    chỉ nằm ở `encrypted_value` dưới dạng bản mã Fernet, `value` để trống.
    """

    __tablename__ = "app_config_overrides"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[object | None] = mapped_column(JSON, nullable=True)
    encrypted_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ModelProfile(Base):
    """Một cấu hình mô hình admin đã nhập (app.core.model_profiles).

    `kind` là `llm`, `embedding` hoặc `reranker`; các trường riêng của nhà cung cấp
    (base_url, endpoint, deployment_name, api_version, dimension) nằm trong `params`.
    API key chỉ nằm ở `encrypted_api_key` dưới dạng bản mã Fernet.
    """

    __tablename__ = "model_profiles"
    __table_args__ = (
        UniqueConstraint("kind", "name", name="uq_model_profiles_kind_name"),
        CheckConstraint("kind IN ('llm', 'embedding', 'reranker')", name="ck_model_profiles_kind"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str | None] = mapped_column(String(255), nullable=True)
    params: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    encrypted_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class KnowledgeGroup(Base):
    """Nhóm tri thức (bảng knowledge_groups mục 2.6); mỗi tài liệu thuộc đúng một nhóm.

    Giữ tên cũ (`enabled`, bí danh `Dataset`) để code đang dùng không phải đổi.
    """

    __tablename__ = "knowledge_groups"
    # Tối đa một nhóm mặc định (QT2).
    __table_args__ = (Index("uq_knowledge_groups_default", "is_default", unique=True, **_partial("is_default")),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column("is_enabled", Boolean, nullable=False, default=True, server_default="1")
    department: Mapped[str] = mapped_column(String(150), nullable=False, default="", server_default="")
    contact: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    # Tăng mỗi lần hủy cache của nhóm (QT6, mục 2.6).
    cache_epoch: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    documents: Mapped[list["Document"]] = relationship(back_populates="dataset")


Dataset = KnowledgeGroup


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        # ix_documents_group_status phủ luôn tra cứu theo group_id (2.6-csdl-chi-muc.sql).
        Index("ix_documents_group_status", "group_id", "status"),
        CheckConstraint(
            "status IN ('processing', 'needs_review', 'active', 'superseded', 'deleted')",
            name="ck_documents_status",
        ),
        CheckConstraint("expiry_date IS NULL OR expiry_date >= issued_date", name="ck_documents_dates"),
        Index("ix_documents_expiry", "expiry_date", **_partial("expiry_date IS NOT NULL")),
        # Một bản cũ chỉ có một bản thay đang hiệu lực (CN08). Bản thay đã xóa mềm không
        # chặn việc tạo bản thay mới, nên trạng thái ``deleted`` nằm ngoài chỉ mục.
        Index(
            "uq_documents_supersedes",
            "supersedes_id",
            unique=True,
            **_partial("supersedes_id IS NOT NULL AND status <> 'deleted'"),
        ),
        Index("ix_documents_uploaded_by", "uploaded_by"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    # Cột CSDL theo mục 2.6 (group_id, storage_path, extracted_text); thuộc tính giữ tên cũ.
    dataset_id: Mapped[str] = mapped_column(
        "group_id",
        ForeignKey("knowledge_groups.id", ondelete="RESTRICT"),
        nullable=False,
        index=False,
    )
    source_path: Mapped[str] = mapped_column("storage_path", String, unique=True, nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False, default=_file_name_default)
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    file_type: Mapped[str | None] = mapped_column(String, nullable=True)
    content_hash: Mapped[str] = mapped_column(String, nullable=False)
    # Mục 2.6: processing | needs_review (văn bản mới hơn các đoạn, chờ admin duyệt rồi chia) | active | superseded.
    # Xóa tài liệu là xóa hẳn khỏi kho nên không còn trạng thái "đã xóa".
    status: Mapped[str] = mapped_column(String, nullable=False, default="active")
    # Output of the parse step (or a manual edit) that the chunk step reads. Deferred:
    # document listings must not load every handbook's full text.
    parsed_text: Mapped[str | None] = mapped_column("extracted_text", Text, nullable=True, deferred=True)
    parsed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    document_metadata: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)
    is_scanned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_official: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    # Chưa nhập ngày ban hành thì tạm lấy ngày nạp; admin sửa ở màn metadata (CN07).
    issued_date: Mapped[date] = mapped_column(Date, nullable=False, default=today_vn)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    supersedes_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id"), nullable=True)
    uploaded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    chunks: Mapped[list[Chunk]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
    )

    dataset: Mapped["Dataset"] = relationship(back_populates="documents")


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_strategy", "chunk_index", name="uq_chunks_position"),
        # Đích của FK ghép audiences (chunk_id, document_id).
        UniqueConstraint("id", "document_id", name="uq_chunks_id_document"),
        CheckConstraint("chunk_strategy IN ('fixed', 'legal')", name="ck_chunks_strategy"),
        CheckConstraint("start_offset >= 0 AND end_offset > start_offset", name="ck_chunks_offsets"),
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    # Cột CSDL theo mục 2.6: ``content`` là thân đoạn, ``search_text`` là bản có tiêu đề ngữ
    # cảnh dùng cho embedding và BM25, ``tokenized_text`` là kết quả tách từ tiếng Việt cho BM25.
    text: Mapped[str] = mapped_column("content", Text, nullable=False)
    # Contextual-header copy used by embedding and BM25; falls back to `text`.
    search_text: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    # Kết quả tách từ của ``search_text`` (rỗng với đoạn nạp trước A1: BM25 tách tại chỗ).
    tokenized_text: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    chunk_strategy: Mapped[str] = mapped_column(String(10), nullable=False, default="legal", server_default="legal")
    start_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    academic_year: Mapped[str | None] = mapped_column(String(20), nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vector_id: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536), nullable=True)
    # Mô hình đã tạo `embedding` ("provider:model:số chiều[@base_url]"); khác mô hình đang chạy
    # (hoặc NULL) thì đoạn cần nhúng lại và bị bỏ khỏi tìm kiếm vector.
    embedding_signature: Mapped[str | None] = mapped_column(String, nullable=True)
    chunk_metadata: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    document: Mapped[Document] = relationship(back_populates="chunks")
    message_sources: Mapped[list[MessageSource]] = relationship(back_populates="chunk")


class GraphExtraction(Base):
    """Đầu ra thô của LLM khi trích quan hệ quy chế từ một đoạn (:mod:`app.graph.extraction`)."""

    __tablename__ = "graph_extractions"

    # Dấu vân tay của nội dung đoạn, mô hình và phiên bản prompt.
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    model: Mapped[str] = mapped_column(String(300), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False)
    # Không có khóa ngoại: chia lại đoạn không được làm mất kết quả đã trả tiền.
    chunk_id: Mapped[str] = mapped_column(String, nullable=False)
    output: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_user", "user_id", "updated_at"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    # Chủ hội thoại (fk_conversations_user, 0014); NULL chỉ còn ở test SQLite chạy chế độ ẩn danh.
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE", name="fk_conversations_user"), nullable=True
    )
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_conversation", "conversation_id", "created_at"),
        CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        CheckConstraint(
            "answer_status IN ('answered', 'out_of_scope', 'injection', 'no_context', 'error')",
            name="ck_messages_answer_status",
        ),
        Index("ix_messages_status_time", "answer_status", "created_at", **_partial("answer_status IS NOT NULL")),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    message_metadata: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)
    rewritten_question: Mapped[str | None] = mapped_column(Text, nullable=True)
    answer_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    from_cache: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    related_questions: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ttft_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
    sources: Mapped[list[MessageSource]] = relationship(
        back_populates="message",
        cascade="all, delete-orphan",
    )
    feedback: Mapped[list[Feedback]] = relationship(
        back_populates="message",
        cascade="all, delete-orphan",
    )


class MessageSource(Base):
    __tablename__ = "message_sources"
    __table_args__ = (
        Index("ix_message_sources_message", "message_id"),
        Index("ix_message_sources_chunk", "chunk_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), nullable=False)
    chunk_id: Mapped[str | None] = mapped_column(ForeignKey("chunks.id", ondelete="SET NULL"), nullable=True)
    citation_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    message: Mapped[Message] = relationship(back_populates="sources")
    chunk: Mapped[Chunk | None] = relationship(back_populates="message_sources")


class Audience(Base):
    """Đối tượng áp dụng (khóa, ngành) của tài liệu, hoặc riêng một đoạn khi có chunk_id — QT3, QT4."""

    __tablename__ = "audiences"
    __table_args__ = (
        # Đoạn phải thuộc đúng tài liệu của dòng này.
        ForeignKeyConstraint(
            ["chunk_id", "document_id"],
            ["chunks.id", "chunks.document_id"],
            name="fk_audiences_chunk_document",
            ondelete="CASCADE",
        ),
        Index("ix_audiences_document", "document_id"),
        Index("ix_audiences_chunk", "chunk_id", **_partial("chunk_id IS NOT NULL")),
        Index("ix_audiences_cohort_major", "cohort", "major"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE", name="fk_audiences_document"), nullable=False
    )
    chunk_id: Mapped[str | None] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE", name="fk_audiences_chunk"), nullable=True
    )
    cohort: Mapped[str | None] = mapped_column(String(10), nullable=True)  # rỗng = mọi khóa
    major: Mapped[str | None] = mapped_column(String(100), nullable=True)  # rỗng = mọi ngành


class Feedback(Base):
    """Đánh giá câu trả lời của sinh viên — CN06, CN09."""

    __tablename__ = "feedback"
    __table_args__ = (
        UniqueConstraint("message_id", "user_id", name="uq_feedback_message_user"),
        CheckConstraint("rating IN ('helpful', 'not_helpful')", name="ck_feedback_rating"),
        Index("ix_feedback_rating_time", "rating", "created_at"),
        Index("ix_feedback_user", "user_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    message_id: Mapped[str] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE", name="fk_feedback_message"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", name="fk_feedback_user"), nullable=False)
    rating: Mapped[str] = mapped_column(String(15), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    message: Mapped[Message] = relationship(back_populates="feedback")


class AnswerCache(Base):
    """Bộ nhớ đệm câu trả lời có căn cứ — CN13; khóa gồm cả khóa và ngành để không trả nhầm đối tượng (QT4)."""

    __tablename__ = "answer_cache"
    __table_args__ = (
        UniqueConstraint("question_key", name="uq_answer_cache_key"),
        CheckConstraint("expires_at > created_at", name="ck_answer_cache_expiry"),
        Index("ix_answer_cache_expires", "expires_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    question_key: Mapped[str] = mapped_column(String(64), nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    cohort: Mapped[str] = mapped_column(String(10), nullable=False)
    major: Mapped[str] = mapped_column(String(100), nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    related_questions: Mapped[str | None] = mapped_column(Text, nullable=True)  # danh sách JSON dạng văn bản
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    sources: Mapped[list[AnswerCacheSource]] = relationship(
        back_populates="cache",
        cascade="all, delete-orphan",
        order_by="AnswerCacheSource.citation_no",
    )


class AnswerCacheSource(Base):
    """Nguồn trích dẫn của câu trả lời đệm; hủy đệm theo tài liệu/nhóm đi qua chunk_id — QT6."""

    __tablename__ = "answer_cache_sources"
    __table_args__ = (Index("ix_answer_cache_sources_chunk", "chunk_id"),)

    cache_id: Mapped[str] = mapped_column(
        ForeignKey("answer_cache.id", ondelete="CASCADE", name="fk_acs_cache"), primary_key=True
    )
    citation_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    chunk_id: Mapped[str] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE", name="fk_acs_chunk"), nullable=False
    )
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)

    cache: Mapped[AnswerCache] = relationship(back_populates="sources")


class SuggestedQuestion(Base):
    """Câu hỏi phổ biến hiển thị khi mở hội thoại mới — CN04."""

    __tablename__ = "suggested_questions"
    __table_args__ = (
        CheckConstraint("source IN ('faq', 'frequent')", name="ck_suggested_questions_source"),
        Index("ix_suggested_questions_group", "group_id", **_partial("is_active")),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    group_id: Mapped[str | None] = mapped_column(
        ForeignKey("knowledge_groups.id", name="fk_suggested_questions_group"), nullable=True
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False)
    ask_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    # Kết quả chạy thử (mọi câu hỏi gợi ý phải trả lời được): pending = đang kiểm tra,
    # passed = trả lời được với mọi hồ sơ, auto_hidden = tự ẩn. is_active vẫn là công tắc
    # của quản trị viên (câu hỏi đã tắt).
    check_status: Mapped[str] = mapped_column(String(12), nullable=False, default="pending", server_default="pending")
    check_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SuggestionAnswer(Base):
    """Câu trả lời đã chạy thử của một câu hỏi gợi ý cho một hồ sơ (khóa, ngành).

    ``popular``: câu hỏi phổ biến, gắn ``suggested_question_id``. ``related``: câu hỏi liên quan,
    ``content_key`` băm cả câu hỏi và câu trả lời của lượt cha. ``group_epochs`` (JSON văn bản)
    chụp cache_epoch các nhóm lúc chạy thử để biết dòng đã cũ.
    """

    __tablename__ = "suggestion_answers"
    __table_args__ = (
        UniqueConstraint("content_key", name="uq_suggestion_answers_key"),
        CheckConstraint("kind IN ('popular', 'related')", name="ck_suggestion_answers_kind"),
        CheckConstraint(
            "status IN ('answered', 'no_context', 'rejected', 'error')", name="ck_suggestion_answers_status"
        ),
        Index("ix_suggestion_answers_question", "suggested_question_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    suggested_question_id: Mapped[str | None] = mapped_column(
        ForeignKey("suggested_questions.id", ondelete="CASCADE", name="fk_suggestion_answers_question"),
        nullable=True,
    )
    content_key: Mapped[str] = mapped_column(String(64), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    cohort: Mapped[str | None] = mapped_column(String(10), nullable=True)
    major: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    answer: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    sources: Mapped[str] = mapped_column(Text, nullable=False, default="[]", server_default="[]")
    rewritten_question: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON văn bản: id đoạn của tập để bốc (đã bỏ đoạn sai đối tượng), theo thứ tự hạng; NULL ở
    # dòng lưu trước migration 0019 thì lượt bấm không có câu hỏi liên quan.
    related_pool: Mapped[str | None] = mapped_column(Text, nullable=True)
    group_epochs: Mapped[str] = mapped_column(Text, nullable=False, default="{}", server_default="{}")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
