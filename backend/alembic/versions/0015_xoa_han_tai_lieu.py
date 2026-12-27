"""0015_xoa_han_tai_lieu

Xóa tài liệu chuyển sang xóa hẳn: bỏ giá trị "deleted" khỏi documents.status và dọn
những bản ghi còn mang trạng thái đó (không còn dùng để trả lời, chỉ chiếm danh sách).

Revision ID: 0015_xoa_han_tai_lieu
Revises: 0014_fk_conversations_user
Create Date: 2026-12-05 00:00:00.000 +07:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0015_xoa_han_tai_lieu"
down_revision: Union[str, None] = "0014_fk_conversations_user"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATUS_CHECK = "status IN ('processing', 'needs_review', 'active', 'superseded')"


def upgrade() -> None:
    # Bản thay thế của tài liệu sắp xóa phải mất liên kết trước (FK không ON DELETE).
    op.execute(
        "UPDATE documents SET supersedes_id = NULL WHERE supersedes_id IN "
        "(SELECT id FROM documents WHERE status = 'deleted')"
    )
    # Đoạn, đối tượng áp dụng, nguồn trích dẫn của tài liệu đi theo ràng buộc sẵn có.
    op.execute("DELETE FROM documents WHERE status = 'deleted'")

    with op.batch_alter_table("documents") as batch:
        batch.drop_constraint("ck_documents_status", type_="check")
        batch.create_check_constraint("ck_documents_status", STATUS_CHECK)
        batch.drop_index("uq_documents_supersedes")
    # Bỏ nhánh loại trừ "status <> 'deleted'": bảng không còn trạng thái đã xóa.
    op.create_index(
        "uq_documents_supersedes",
        "documents",
        ["supersedes_id"],
        unique=True,
        postgresql_where=sa.text("supersedes_id IS NOT NULL"),
        sqlite_where=sa.text("supersedes_id IS NOT NULL"),
    )


def downgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.drop_index("uq_documents_supersedes")
    where = "supersedes_id IS NOT NULL AND status <> 'deleted'"
    op.create_index(
        "uq_documents_supersedes",
        "documents",
        ["supersedes_id"],
        unique=True,
        postgresql_where=sa.text(where),
        sqlite_where=sa.text(where),
    )
    with op.batch_alter_table("documents") as batch:
        batch.drop_constraint("ck_documents_status", type_="check")
        batch.create_check_constraint(
            "ck_documents_status",
            "status IN ('processing', 'needs_review', 'active', 'superseded', 'deleted')",
        )
