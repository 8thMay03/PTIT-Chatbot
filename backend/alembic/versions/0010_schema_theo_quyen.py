"""0010_schema_theo_quyen

Đổi tên bảng/cột và thêm cột theo thiết kế Chương 2 (documents/chuong-2/import/2.6-csdl.sql).
Không xóa cột nào và cột mới đều cho phép NULL hoặc có mặc định, nên code hiện tại vẫn chạy;
siết NOT NULL/CHECK và xóa cột thừa để ở migration sau.

Revision ID: 0010_schema_theo_quyen
Revises: 0009_chunk_embedding_signature
Create Date: 2026-11-26 00:00:00.000 +07:00

"""
import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0010_schema_theo_quyen"
down_revision: Union[str, None] = "0009_chunk_embedding_signature"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Sáu nhóm tri thức theo Bảng 2.2; phòng ban phụ trách do nhóm dữ liệu điền sau.
KNOWLEDGE_GROUPS = ["Quy chế đào tạo", "Học vụ", "Học phí", "Lịch thi", "Đời sống sinh viên", "FAQ"]

# (bảng, tên cũ, tên mới) — đặt lại tên ràng buộc theo quy ước pk_/uq_/fk_ của 2.6-csdl.sql.
CONSTRAINT_RENAMES = [
    ("knowledge_groups", "datasets_pkey", "pk_knowledge_groups"),
    ("knowledge_groups", "datasets_name_key", "uq_knowledge_groups_name"),
    ("documents", "fk_documents_dataset_id", "fk_documents_group"),
    ("chunks", "chunks_document_id_fkey", "fk_chunks_document"),
]

BOOL_FALSE = sa.text("false")
BOOL_TRUE = sa.text("true")


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _rename_constraint(table: str, old: str, new: str) -> None:
    exists = op.get_bind().execute(
        sa.text("SELECT 1 FROM pg_constraint WHERE conname = :name"), {"name": old}
    ).first()
    if exists:
        op.execute(f'ALTER TABLE {table} RENAME CONSTRAINT "{old}" TO "{new}"')


def upgrade() -> None:
    postgres = _is_postgres()

    # --- knowledge_groups (trước đây datasets) ---
    # create_all của bản code mới có thể đã tạo sẵn bảng rỗng; bỏ để đổi tên được.
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("knowledge_groups") and inspector.has_table("datasets"):
        op.drop_table("knowledge_groups")
    op.rename_table("datasets", "knowledge_groups")
    with op.batch_alter_table("knowledge_groups") as batch:
        batch.alter_column("enabled", new_column_name="is_enabled")
        batch.add_column(sa.Column("department", sa.String(150), nullable=False, server_default=""))
        batch.add_column(sa.Column("contact", sa.String(255), nullable=True))
        batch.add_column(sa.Column("is_default", sa.Boolean(), nullable=False, server_default=BOOL_FALSE))
        batch.add_column(sa.Column("cache_epoch", sa.Integer(), nullable=False, server_default="0"))

    bind = op.get_bind()
    insert = sa.text(
        "INSERT INTO knowledge_groups (id, name, is_enabled, department, is_default, cache_epoch) "
        "VALUES (:id, :name, :enabled, '', :is_default, 0)"
    ).bindparams(sa.bindparam("enabled", type_=sa.Boolean()), sa.bindparam("is_default", type_=sa.Boolean()))
    for name in KNOWLEDGE_GROUPS:
        found = bind.execute(sa.text("SELECT 1 FROM knowledge_groups WHERE name = :name"), {"name": name}).first()
        if found is None:
            bind.execute(insert, {"id": str(uuid.uuid4()), "name": name, "enabled": True, "is_default": False})

    # --- documents ---
    with op.batch_alter_table("documents") as batch:
        batch.drop_index("idx_documents_dataset_id")
        batch.alter_column("dataset_id", new_column_name="group_id")
        batch.alter_column("source_path", new_column_name="storage_path")
        batch.alter_column("parsed_text", new_column_name="extracted_text")
        batch.add_column(sa.Column("file_name", sa.String(255), nullable=True))
        batch.add_column(sa.Column("is_scanned", sa.Boolean(), nullable=False, server_default=BOOL_FALSE))
        batch.add_column(sa.Column("source", sa.String(255), nullable=True))
        batch.add_column(sa.Column("is_official", sa.Boolean(), nullable=False, server_default=BOOL_TRUE))
        batch.add_column(sa.Column("issued_date", sa.Date(), nullable=True))
        batch.add_column(sa.Column("expiry_date", sa.Date(), nullable=True))
        batch.add_column(sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("supersedes_id", sa.String(), nullable=True))
        batch.add_column(sa.Column("uploaded_by", sa.String(), nullable=True))
        batch.create_foreign_key("fk_documents_supersedes", "documents", ["supersedes_id"], ["id"])
        batch.create_foreign_key("fk_documents_uploaded_by", "users", ["uploaded_by"], ["id"])
    # SQLite batch không thấy cột vừa đổi tên, nên tạo chỉ mục sau khối batch.
    op.create_index("idx_documents_group_id", "documents", ["group_id"])
    if postgres:
        op.execute(r"UPDATE documents SET file_name = regexp_replace(storage_path, '^.*[\\/]', '') WHERE file_name IS NULL")
        op.execute("UPDATE documents SET issued_date = created_at::date WHERE issued_date IS NULL")
    else:
        op.execute("UPDATE documents SET issued_date = date(created_at) WHERE issued_date IS NULL")

    # --- chunks ---
    with op.batch_alter_table("chunks") as batch:
        batch.alter_column("text", new_column_name="content")
        batch.alter_column("search_text", new_column_name="tokenized_text")
        batch.add_column(sa.Column("chunk_strategy", sa.String(10), nullable=False, server_default="legal"))
        batch.add_column(sa.Column("start_offset", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("end_offset", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("section_path", sa.String(500), nullable=True))
        batch.add_column(sa.Column("academic_year", sa.String(20), nullable=True))
        batch.add_column(sa.Column("expiry_date", sa.Date(), nullable=True))
        batch.drop_constraint("uq_chunks_document_chunk_index", type_="unique")
        batch.create_unique_constraint("uq_chunks_position", ["document_id", "chunk_strategy", "chunk_index"])
    if postgres:
        op.execute("UPDATE chunks SET section_path = LEFT(metadata->>'section_path', 500) WHERE section_path IS NULL")
    else:
        op.execute("UPDATE chunks SET section_path = substr(json_extract(metadata, '$.section_path'), 1, 500) WHERE section_path IS NULL")

    # --- messages ---
    with op.batch_alter_table("messages") as batch:
        batch.add_column(sa.Column("rewritten_question", sa.Text(), nullable=True))
        batch.add_column(sa.Column("answer_status", sa.String(20), nullable=True))
        batch.add_column(sa.Column("from_cache", sa.Boolean(), nullable=False, server_default=BOOL_FALSE))
        batch.add_column(sa.Column("related_questions", sa.Text(), nullable=True))
        batch.add_column(sa.Column("latency_ms", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("ttft_ms", sa.Integer(), nullable=True))

    # --- message_sources: số thứ tự trích dẫn theo thứ tự lưu ---
    with op.batch_alter_table("message_sources") as batch:
        batch.add_column(sa.Column("citation_no", sa.Integer(), nullable=True))
    op.execute(
        "UPDATE message_sources SET citation_no = ranked.rn FROM ("
        " SELECT id, ROW_NUMBER() OVER (PARTITION BY message_id ORDER BY created_at, id) AS rn FROM message_sources"
        ") AS ranked WHERE message_sources.id = ranked.id"
    )

    # --- users: chuẩn bị đăng nhập bằng mã SV (CN01); email và mật khẩu thành tùy chọn ---
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("student_code", sa.String(20), nullable=True))
        batch.add_column(sa.Column("auth_source", sa.String(10), nullable=False, server_default="password"))
        batch.add_column(sa.Column("role", sa.String(10), nullable=False, server_default="student"))
        batch.add_column(sa.Column("cohort", sa.String(10), nullable=True))
        batch.add_column(sa.Column("major", sa.String(100), nullable=True))
        batch.add_column(sa.Column("is_active", sa.Boolean(), nullable=False, server_default=BOOL_TRUE))
        batch.alter_column("email", existing_type=sa.String(254), nullable=True)
        batch.alter_column("password_hash", existing_type=sa.String(), nullable=True)
        batch.create_unique_constraint("uq_users_student_code", ["student_code"])

    if postgres:
        for table, old, new in CONSTRAINT_RENAMES:
            _rename_constraint(table, old, new)


def downgrade() -> None:
    postgres = _is_postgres()
    # Sáu nhóm do upgrade tạo chỉ xóa khi chưa có tài liệu nào gắn vào.
    op.get_bind().execute(
        sa.text(
            "DELETE FROM knowledge_groups WHERE name IN :names "
            "AND id NOT IN (SELECT group_id FROM documents)"
        ).bindparams(sa.bindparam("names", expanding=True)),
        {"names": KNOWLEDGE_GROUPS},
    )
    if postgres:
        for table, old, new in CONSTRAINT_RENAMES:
            _rename_constraint(table, new, old)

    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("uq_users_student_code", type_="unique")
        batch.alter_column("password_hash", existing_type=sa.String(), nullable=False)
        batch.alter_column("email", existing_type=sa.String(254), nullable=False)
        for col in ("is_active", "major", "cohort", "role", "auth_source", "student_code"):
            batch.drop_column(col)

    with op.batch_alter_table("message_sources") as batch:
        batch.drop_column("citation_no")

    with op.batch_alter_table("messages") as batch:
        for col in ("ttft_ms", "latency_ms", "related_questions", "from_cache", "answer_status", "rewritten_question"):
            batch.drop_column(col)

    with op.batch_alter_table("chunks") as batch:
        batch.drop_constraint("uq_chunks_position", type_="unique")
        batch.create_unique_constraint("uq_chunks_document_chunk_index", ["document_id", "chunk_index"])
        for col in ("expiry_date", "academic_year", "section_path", "end_offset", "start_offset", "chunk_strategy"):
            batch.drop_column(col)
        batch.alter_column("tokenized_text", new_column_name="search_text")
        batch.alter_column("content", new_column_name="text")

    with op.batch_alter_table("documents") as batch:
        batch.drop_constraint("fk_documents_uploaded_by", type_="foreignkey")
        batch.drop_constraint("fk_documents_supersedes", type_="foreignkey")
        for col in ("uploaded_by", "supersedes_id", "version", "expiry_date", "issued_date",
                    "is_official", "source", "is_scanned", "file_name"):
            batch.drop_column(col)
        batch.alter_column("extracted_text", new_column_name="parsed_text")
        batch.alter_column("storage_path", new_column_name="source_path")
        batch.drop_index("idx_documents_group_id")
        batch.alter_column("group_id", new_column_name="dataset_id")
    op.create_index("idx_documents_dataset_id", "documents", ["dataset_id"])

    with op.batch_alter_table("knowledge_groups") as batch:
        for col in ("cache_epoch", "is_default", "contact", "department"):
            batch.drop_column(col)
        batch.alter_column("is_enabled", new_column_name="enabled")
    op.rename_table("knowledge_groups", "datasets")
