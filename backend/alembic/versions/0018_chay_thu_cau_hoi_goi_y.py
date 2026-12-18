"""0018_chay_thu_cau_hoi_goi_y

Mọi câu hỏi gợi ý trên màn hình phải trả lời được (.scratch/cau-hoi-goi-y-tra-loi-duoc/spec.md).

- ``suggested_questions`` thêm trạng thái chạy thử: ``check_status`` (pending/passed/auto_hidden),
  ``check_reason``, ``checked_at``. Mọi câu đang có về ``pending`` để được chạy thử lại.
- Bảng mới ``suggestion_answers``: câu trả lời đã chạy thử của từng câu hỏi gợi ý cho từng hồ sơ.

Revision ID: 0018_chay_thu_cau_hoi_goi_y
Revises: 0017_tach_cot_tach_tu
Create Date: 2026-12-18 00:00:00.000 +07:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0018_chay_thu_cau_hoi_goi_y"
down_revision: Union[str, None] = "0017_tach_cot_tach_tu"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("suggested_questions") as batch:
        batch.add_column(sa.Column("check_status", sa.String(12), nullable=False, server_default="pending"))
        batch.add_column(sa.Column("check_reason", sa.Text(), nullable=True))
        batch.add_column(sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "suggestion_answers",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("suggested_question_id", sa.String(), nullable=True),
        sa.Column("content_key", sa.String(64), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("cohort", sa.String(10), nullable=True),
        sa.Column("major", sa.String(100), nullable=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("answer", sa.Text(), nullable=False, server_default=""),
        sa.Column("sources", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("rewritten_question", sa.Text(), nullable=True),
        sa.Column("group_epochs", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_suggestion_answers"),
        sa.UniqueConstraint("content_key", name="uq_suggestion_answers_key"),
        sa.CheckConstraint("kind IN ('popular', 'related')", name="ck_suggestion_answers_kind"),
        sa.CheckConstraint(
            "status IN ('answered', 'no_context', 'rejected', 'error')", name="ck_suggestion_answers_status"
        ),
        sa.ForeignKeyConstraint(
            ["suggested_question_id"],
            ["suggested_questions.id"],
            name="fk_suggestion_answers_question",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_suggestion_answers_question", "suggestion_answers", ["suggested_question_id"])


def downgrade() -> None:
    op.drop_index("ix_suggestion_answers_question", table_name="suggestion_answers")
    op.drop_table("suggestion_answers")
    with op.batch_alter_table("suggested_questions") as batch:
        batch.drop_column("checked_at")
        batch.drop_column("check_reason")
        batch.drop_column("check_status")
