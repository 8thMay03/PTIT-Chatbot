"""0017_tach_cot_tach_tu

Trả lại đúng nghĩa hai cột của đoạn theo mục 2.6: ``search_text`` giữ phần văn bản có tiêu đề
ngữ cảnh dùng cho embedding và BM25 (như trước), còn ``tokenized_text`` là chỗ riêng cho kết quả
tách từ tiếng Việt của BM25.

Migration ``0010`` đã đổi tên cột cũ ``search_text`` thành ``tokenized_text``, nên tên cột không
còn khớp nội dung. Ở đây đổi tên ngược lại rồi thêm cột ``tokenized_text`` mới, rỗng cho tới khi
bước chia đoạn (có cờ ``BM25_SEGMENTATION_ENABLED``) hoặc script backfill điền vào.

Revision ID: 0017_tach_cot_tach_tu
Revises: 0016_khoi_phuc_xoa_mem
Create Date: 2026-12-11 00:00:00.000 +07:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0017_tach_cot_tach_tu"
down_revision: Union[str, None] = "0016_khoi_phuc_xoa_mem"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # batch_alter_table: SQLite (test chu trình migration) không ALTER được tên cột. Đổi tên và
    # thêm cột phải ở hai khối riêng: batch của SQLite dựng lại bảng và gặp vòng phụ thuộc nếu
    # vừa đổi tên vừa thêm cột trong cùng một lượt.
    with op.batch_alter_table("chunks") as batch:
        batch.alter_column("tokenized_text", new_column_name="search_text")
    with op.batch_alter_table("chunks") as batch:
        batch.add_column(sa.Column("tokenized_text", sa.Text(), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("chunks") as batch:
        batch.drop_column("tokenized_text")
    with op.batch_alter_table("chunks") as batch:
        batch.alter_column("search_text", new_column_name="tokenized_text")
