"""0013_siet_luoc_do_theo_quyen

Siết lược đồ theo 2.6-csdl.sql ở các cột đã đủ dữ liệu: CHECK của các cột liệt kê giá trị,
NOT NULL cho documents.file_name / issued_date, đổi tên chỉ mục idx_* → ix_* theo
2.6-csdl-chi-muc.sql (bỏ chỉ mục trùng với chỉ mục ghép/ràng buộc UNIQUE đã có).

Chưa làm (cần GĐ4 frontend và phần chia đoạn của lõi RAG): khóa chính UUID, FK
conversations.user_id → users, NOT NULL cho offset/tokenized của đoạn, documents.source.

Revision ID: 0013_siet_luoc_do_theo_quyen
Revises: 0012_document_status_theo_quyen
Create Date: 2026-11-26 00:00:00.000 +07:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0013_siet_luoc_do_theo_quyen"
down_revision: Union[str, None] = "0012_document_status_theo_quyen"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CHECKS = {
    "documents": [
        ("ck_documents_status", "status IN ('processing', 'needs_review', 'active', 'superseded', 'deleted')"),
        ("ck_documents_dates", "expiry_date IS NULL OR expiry_date >= issued_date"),
    ],
    "chunks": [
        ("ck_chunks_strategy", "chunk_strategy IN ('fixed', 'legal')"),
        ("ck_chunks_offsets", "start_offset >= 0 AND end_offset > start_offset"),
    ],
    "messages": [
        ("ck_messages_role", "role IN ('user', 'assistant')"),
        ("ck_messages_answer_status", "answer_status IN ('answered', 'out_of_scope', 'injection', 'no_context', 'error')"),
    ],
    "users": [
        ("ck_users_auth_source", "auth_source IN ('password', 'shell')"),
        ("ck_users_role", "role IN ('student', 'admin')"),
    ],
    "model_profiles": [("ck_model_profiles_kind", "kind IN ('llm', 'embedding', 'reranker')")],
}


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _index_exists(name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return any(
        index["name"] == name for table in inspector.get_table_names() for index in inspector.get_indexes(table)
    )


def upgrade() -> None:
    postgres = _is_postgres()
    if postgres:
        op.execute(r"UPDATE documents SET file_name = regexp_replace(storage_path, '^.*[\\/]', '') WHERE file_name IS NULL")
        op.execute("UPDATE documents SET issued_date = created_at::date WHERE issued_date IS NULL")
    else:
        op.execute("UPDATE documents SET file_name = storage_path WHERE file_name IS NULL")
        op.execute("UPDATE documents SET issued_date = date(created_at) WHERE issued_date IS NULL")

    with op.batch_alter_table("documents") as batch:
        batch.drop_index("idx_documents_group_id")
        batch.alter_column("file_name", existing_type=sa.String(255), nullable=False)
        batch.alter_column("issued_date", existing_type=sa.Date(), nullable=False)
    with op.batch_alter_table("chunks") as batch:
        batch.drop_index("idx_chunks_document_id")
    with op.batch_alter_table("conversations") as batch:
        batch.drop_index("idx_conversations_user_id")
    with op.batch_alter_table("messages") as batch:
        batch.drop_index("idx_messages_conversation_id_created_at")
    with op.batch_alter_table("message_sources") as batch:
        batch.drop_index("idx_message_sources_message_id")

    for table, checks in CHECKS.items():
        with op.batch_alter_table(table) as batch:
            for name, condition in checks:
                batch.create_check_constraint(name, condition)

    op.create_index("ix_conversations_user", "conversations", ["user_id", "updated_at"])
    op.create_index("ix_messages_conversation", "messages", ["conversation_id", "created_at"])
    op.create_index("ix_message_sources_message", "message_sources", ["message_id"])
    op.create_index("ix_message_sources_chunk", "message_sources", ["chunk_id"])
    if postgres:
        if _index_exists("idx_chunks_embedding_hnsw"):
            op.execute("ALTER INDEX idx_chunks_embedding_hnsw RENAME TO ix_chunks_embedding_hnsw")
        else:
            op.execute("CREATE INDEX ix_chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops)")
    else:
        op.create_index("ix_chunks_embedding_hnsw", "chunks", ["embedding"])


def downgrade() -> None:
    postgres = _is_postgres()
    if postgres:
        op.execute("ALTER INDEX ix_chunks_embedding_hnsw RENAME TO idx_chunks_embedding_hnsw")
    else:
        op.drop_index("ix_chunks_embedding_hnsw", table_name="chunks")
    op.drop_index("ix_message_sources_chunk", table_name="message_sources")
    op.drop_index("ix_message_sources_message", table_name="message_sources")
    op.drop_index("ix_messages_conversation", table_name="messages")
    op.drop_index("ix_conversations_user", table_name="conversations")

    for table, checks in CHECKS.items():
        with op.batch_alter_table(table) as batch:
            for name, _ in checks:
                batch.drop_constraint(name, type_="check")

    op.create_index("idx_message_sources_message_id", "message_sources", ["message_id"])
    op.create_index("idx_messages_conversation_id_created_at", "messages", ["conversation_id", "created_at"])
    op.create_index("idx_conversations_user_id", "conversations", ["user_id"])
    op.create_index("idx_chunks_document_id", "chunks", ["document_id"])
    with op.batch_alter_table("documents") as batch:
        batch.alter_column("issued_date", existing_type=sa.Date(), nullable=True)
        batch.alter_column("file_name", existing_type=sa.String(255), nullable=True)
    op.create_index("idx_documents_group_id", "documents", ["group_id"])
