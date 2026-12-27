"""0012_document_status_theo_quyen

Đổi giá trị documents.status theo mục 2.6: "parsed" (văn bản mới hơn các đoạn) → "needs_review".

Revision ID: 0012_document_status_theo_quyen
Revises: 0011_bang_moi_theo_quyen
Create Date: 2026-11-26 00:00:00.000 +07:00

"""
from typing import Sequence, Union

from alembic import op


revision: str = "0012_document_status_theo_quyen"
down_revision: Union[str, None] = "0011_bang_moi_theo_quyen"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE documents SET status = 'needs_review' WHERE status = 'parsed'")


def downgrade() -> None:
    op.execute("UPDATE documents SET status = 'parsed' WHERE status = 'needs_review'")
