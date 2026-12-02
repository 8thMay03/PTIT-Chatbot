"""0011_bang_moi_theo_quyen

Thêm 5 bảng mới của mục 2.6 (audiences, feedback, answer_cache, answer_cache_sources,
suggested_questions) cùng chỉ mục trong documents/chuong-2/import/2.6-csdl-chi-muc.sql.
Khóa chính tạm để String như các bảng cũ; đổi sang UUID ở migration siết lược đồ.

Revision ID: 0011_bang_moi_theo_quyen
Revises: 0010_schema_theo_quyen
Create Date: 2026-11-26 00:00:00.000 +07:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0011_bang_moi_theo_quyen"
down_revision: Union[str, None] = "0010_schema_theo_quyen"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BOOL_FALSE = sa.text("false")
BOOL_TRUE = sa.text("true")
NOW = sa.func.now()


def _partial(where: str) -> dict:
    # Chỉ mục bộ phận cho cả PostgreSQL và SQLite (test dựng CSDL bằng SQLite).
    return {"postgresql_where": sa.text(where), "sqlite_where": sa.text(where)}


def upgrade() -> None:
    # audiences.chunk_id phải thuộc đúng audiences.document_id (FK ghép cần UNIQUE này).
    with op.batch_alter_table("chunks") as batch:
        batch.create_unique_constraint("uq_chunks_id_document", ["id", "document_id"])

    op.create_table(
        "audiences",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("document_id", sa.String(), nullable=False),
        sa.Column("chunk_id", sa.String(), nullable=True),
        sa.Column("cohort", sa.String(10), nullable=True),
        sa.Column("major", sa.String(100), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_audiences"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], name="fk_audiences_document", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chunk_id"], ["chunks.id"], name="fk_audiences_chunk", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["chunk_id", "document_id"],
            ["chunks.id", "chunks.document_id"],
            name="fk_audiences_chunk_document",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_audiences_document", "audiences", ["document_id"])
    op.create_index("ix_audiences_chunk", "audiences", ["chunk_id"], **_partial("chunk_id IS NOT NULL"))
    op.create_index("ix_audiences_cohort_major", "audiences", ["cohort", "major"])

    op.create_table(
        "feedback",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("message_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("rating", sa.String(15), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_feedback"),
        sa.UniqueConstraint("message_id", "user_id", name="uq_feedback_message_user"),
        sa.CheckConstraint("rating IN ('helpful', 'not_helpful')", name="ck_feedback_rating"),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], name="fk_feedback_message", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_feedback_user"),
    )
    op.create_index("ix_feedback_rating_time", "feedback", ["rating", "created_at"])
    op.create_index("ix_feedback_user", "feedback", ["user_id"])

    op.create_table(
        "answer_cache",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("question_key", sa.String(64), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("cohort", sa.String(10), nullable=False),
        sa.Column("major", sa.String(100), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("related_questions", sa.Text(), nullable=True),
        sa.Column("hit_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_answer_cache"),
        sa.UniqueConstraint("question_key", name="uq_answer_cache_key"),
        sa.CheckConstraint("expires_at > created_at", name="ck_answer_cache_expiry"),
    )
    op.create_index("ix_answer_cache_expires", "answer_cache", ["expires_at"])

    op.create_table(
        "answer_cache_sources",
        sa.Column("cache_id", sa.String(), nullable=False),
        sa.Column("citation_no", sa.Integer(), nullable=False),
        sa.Column("chunk_id", sa.String(), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("cache_id", "citation_no", name="pk_answer_cache_sources"),
        sa.ForeignKeyConstraint(["cache_id"], ["answer_cache.id"], name="fk_acs_cache", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chunk_id"], ["chunks.id"], name="fk_acs_chunk", ondelete="CASCADE"),
    )
    op.create_index("ix_answer_cache_sources_chunk", "answer_cache_sources", ["chunk_id"])

    op.create_table(
        "suggested_questions",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("group_id", sa.String(), nullable=True),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("source", sa.String(10), nullable=False),
        sa.Column("ask_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=BOOL_TRUE, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_suggested_questions"),
        sa.CheckConstraint("source IN ('faq', 'frequent')", name="ck_suggested_questions_source"),
        sa.ForeignKeyConstraint(["group_id"], ["knowledge_groups.id"], name="fk_suggested_questions_group"),
    )
    op.create_index("ix_suggested_questions_group", "suggested_questions", ["group_id"], **_partial("is_active"))

    # Chỉ mục bổ sung cho bảng cũ (2.6-csdl-chi-muc.sql).
    op.create_index(
        "uq_knowledge_groups_default", "knowledge_groups", ["is_default"], unique=True, **_partial("is_default")
    )
    op.create_index("ix_documents_group_status", "documents", ["group_id", "status"])
    op.create_index("ix_documents_expiry", "documents", ["expiry_date"], **_partial("expiry_date IS NOT NULL"))
    op.create_index(
        "uq_documents_supersedes",
        "documents",
        ["supersedes_id"],
        unique=True,
        **_partial("supersedes_id IS NOT NULL AND status <> 'deleted'"),
    )
    op.create_index("ix_documents_uploaded_by", "documents", ["uploaded_by"])
    op.create_index(
        "ix_messages_status_time", "messages", ["answer_status", "created_at"], **_partial("answer_status IS NOT NULL")
    )


def downgrade() -> None:
    op.drop_index("ix_messages_status_time", table_name="messages")
    op.drop_index("ix_documents_uploaded_by", table_name="documents")
    op.drop_index("uq_documents_supersedes", table_name="documents")
    op.drop_index("ix_documents_expiry", table_name="documents")
    op.drop_index("ix_documents_group_status", table_name="documents")
    op.drop_index("uq_knowledge_groups_default", table_name="knowledge_groups")

    op.drop_index("ix_suggested_questions_group", table_name="suggested_questions")
    op.drop_table("suggested_questions")
    op.drop_index("ix_answer_cache_sources_chunk", table_name="answer_cache_sources")
    op.drop_table("answer_cache_sources")
    op.drop_index("ix_answer_cache_expires", table_name="answer_cache")
    op.drop_table("answer_cache")
    op.drop_index("ix_feedback_user", table_name="feedback")
    op.drop_index("ix_feedback_rating_time", table_name="feedback")
    op.drop_table("feedback")
    op.drop_index("ix_audiences_cohort_major", table_name="audiences")
    op.drop_index("ix_audiences_chunk", table_name="audiences")
    op.drop_index("ix_audiences_document", table_name="audiences")
    op.drop_table("audiences")

    with op.batch_alter_table("chunks") as batch:
        batch.drop_constraint("uq_chunks_id_document", type_="unique")
