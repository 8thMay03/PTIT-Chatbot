"""0016_khoi_phuc_xoa_mem

Xóa tài liệu trở lại là xóa mềm (ADR docs/adr/0001-xoa-mem-tai-lieu.md, đảo PR #97/0015):
thêm lại giá trị ``deleted`` vào ``ck_documents_status`` và loại ``deleted`` khỏi chỉ mục
duy nhất của ``supersedes_id``, để một bản cũ đã có bản thay bị xóa mềm vẫn nhận được bản
thay mới. Hàng ``deleted`` (nếu có) được giữ nguyên: ``delete_document`` giờ chỉ đổi trạng
thái nên không cần dọn dữ liệu.

Revision ID: 0016_khoi_phuc_xoa_mem
Revises: 0015_xoa_han_tai_lieu
Create Date: 2026-12-11 00:00:00.000 +07:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0016_khoi_phuc_xoa_mem"
down_revision: Union[str, None] = "0015_xoa_han_tai_lieu"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATUS_CHECK = "status IN ('processing', 'needs_review', 'active', 'superseded', 'deleted')"
ACTIVE_SUPERSEDES_WHERE = "supersedes_id IS NOT NULL AND status <> 'deleted'"


def upgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.drop_constraint("ck_documents_status", type_="check")
        batch.create_check_constraint("ck_documents_status", STATUS_CHECK)
        batch.drop_index("uq_documents_supersedes")
    # SQLite batch không thấy chỉ mục vừa bỏ nên tạo lại sau khối batch.
    op.create_index(
        "uq_documents_supersedes",
        "documents",
        ["supersedes_id"],
        unique=True,
        postgresql_where=sa.text(ACTIVE_SUPERSEDES_WHERE),
        sqlite_where=sa.text(ACTIVE_SUPERSEDES_WHERE),
    )


def downgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.drop_index("uq_documents_supersedes")
    # Trạng thái ``deleted`` không còn hợp lệ: xóa hẳn bản ghi mang trạng thái đó trước khi
    # siết CHECK, và gỡ liên kết bản thay vì FK không có ON DELETE.
    op.execute(
        "UPDATE documents SET supersedes_id = NULL WHERE supersedes_id IN "
        "(SELECT id FROM documents WHERE status = 'deleted')"
    )
    op.execute("DELETE FROM documents WHERE status = 'deleted'")
    op.create_index(
        "uq_documents_supersedes",
        "documents",
        ["supersedes_id"],
        unique=True,
        postgresql_where=sa.text("supersedes_id IS NOT NULL"),
        sqlite_where=sa.text("supersedes_id IS NOT NULL"),
    )
    with op.batch_alter_table("documents") as batch:
        batch.drop_constraint("ck_documents_status", type_="check")
        batch.create_check_constraint(
            "ck_documents_status",
            "status IN ('processing', 'needs_review', 'active', 'superseded')",
        )
