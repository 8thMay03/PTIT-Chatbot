"""0020_trich_quan_he_quy_che

Đồ thị quy chế (.scratch/do-thi-tri-thuc/spec.md, pha 2).

- ``graph_extractions``: đầu ra thô của LLM khi trích quan hệ từ một đoạn. Đồ thị trong Neo4j dựng
  lại được từ PostgreSQL, nhưng lượt gọi LLM thì tốn tiền nên phải nằm ở đây. ``id`` là dấu vân tay
  của nội dung đoạn, mô hình và phiên bản prompt. ``chunk_id`` chỉ để tra cứu, không có khóa ngoại:
  chia lại đoạn không được làm mất kết quả của đoạn có nội dung không đổi.

Revision ID: 0020_trich_quan_he_quy_che
Revises: 0019_tap_de_boc_chay_thu
Create Date: 2026-12-28 00:00:00.000 +07:00

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0020_trich_quan_he_quy_che"
down_revision: str | None = "0019_tap_de_boc_chay_thu"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "graph_extractions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("model", sa.String(300), nullable=False),
        sa.Column("prompt_version", sa.String(20), nullable=False),
        sa.Column("chunk_id", sa.String(), nullable=False),
        sa.Column("output", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("graph_extractions")
