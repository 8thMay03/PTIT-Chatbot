"""0019_tap_de_boc_chay_thu

Lượt bấm câu hỏi gợi ý cũng có câu hỏi liên quan (.scratch/cau-hoi-lien-quan-tu-doan/spec.md).

- ``suggestion_answers`` thêm ``related_pool``: JSON văn bản các id đoạn của tập để bốc của lượt
  chạy thử, đã bỏ đoạn sai đối tượng, theo thứ tự hạng. Dòng cũ để NULL: lượt bấm không có câu
  hỏi liên quan cho tới khi dòng được chạy thử lại.

Revision ID: 0019_tap_de_boc_chay_thu
Revises: 0018_chay_thu_cau_hoi_goi_y
Create Date: 2026-12-18 00:00:00.000 +07:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0019_tap_de_boc_chay_thu"
down_revision: Union[str, None] = "0018_chay_thu_cau_hoi_goi_y"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("suggestion_answers") as batch:
        batch.add_column(sa.Column("related_pool", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("suggestion_answers") as batch:
        batch.drop_column("related_pool")
