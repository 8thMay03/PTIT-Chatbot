"""0019_luu_tap_de_boc

Lưu tập để bốc cùng câu trả lời đã chạy thử (.scratch/cau-hoi-lien-quan-tu-doan/spec.md).

- ``suggestion_answers`` thêm cột ``related_pool`` (Text, JSON, nullable): danh sách id đoạn
  của tập để bốc sau khi đã bỏ đoạn sai đối tượng, theo thứ tự hạng.
- Dòng cũ không có cột này (NULL) thì lượt bấm sau không sinh câu hỏi liên quan.

Revision ID: 0019_luu_tap_de_boc
Revises: 0018_chay_thu_cau_hoi_goi_y
Create Date: 2026-12-18 00:00:00.000 +07:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0019_luu_tap_de_boc"
down_revision: Union[str, None] = "0018_chay_thu_cau_hoi_goi_y"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("suggestion_answers") as batch:
        batch.add_column(sa.Column("related_pool", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("suggestion_answers") as batch:
        batch.drop_column("related_pool")
