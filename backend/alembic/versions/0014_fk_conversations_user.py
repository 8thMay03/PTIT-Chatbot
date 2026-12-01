"""0014_fk_conversations_user

conversations.user_id trỏ tới users.id (2.6-csdl.sql: fk_conversations_user, ON DELETE CASCADE).
Trước đây cột lưu owner key "user:<id>" hoặc "anon:<hash>" (phiên ẩn danh); CN01 bắt buộc đăng nhập
nên hội thoại ẩn danh và hội thoại của tài khoản không còn tồn tại bị xóa, owner key bỏ tiền tố.

Revision ID: 0014_fk_conversations_user
Revises: 0013_siet_luoc_do_theo_quyen
Create Date: 2026-11-27 00:00:00.000 +07:00

"""
from typing import Sequence, Union

from alembic import op


revision: str = "0014_fk_conversations_user"
down_revision: Union[str, None] = "0013_siet_luoc_do_theo_quyen"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE conversations SET user_id = substr(user_id, 6) WHERE user_id LIKE 'user:%'")
    # Tin nhắn, nguồn, đánh giá của hội thoại bị xóa theo FK ON DELETE CASCADE sẵn có.
    op.execute("DELETE FROM conversations WHERE user_id NOT IN (SELECT id FROM users)")
    # batch_alter_table: SQLite (test chu trình migration) không ALTER được ràng buộc.
    with op.batch_alter_table("conversations") as batch:
        batch.create_foreign_key("fk_conversations_user", "users", ["user_id"], ["id"], ondelete="CASCADE")


def downgrade() -> None:
    with op.batch_alter_table("conversations") as batch:
        batch.drop_constraint("fk_conversations_user", type_="foreignkey")
    op.execute("UPDATE conversations SET user_id = 'user:' || user_id")
