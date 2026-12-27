from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import Base, Dataset, Document
from app.db.repositories import (
    ChunkRecord,
    DatasetConflict,
    DatasetNotFound,
    DocumentRecord,
    apply_document_move,
    create_dataset,
    delete_dataset_records,
    delete_document,
    get_dataset_with_stats,
    list_datasets,
    list_datasets_with_stats,
    list_documents,
    save_parsed_document,
    update_dataset,
)


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def _doc(doc_id="doc-1", dataset_id=None, source="data/a.md"):
    return DocumentRecord(
        id=doc_id,
        dataset_id=dataset_id,
        source_path=source,
        title="A",
        file_type="md",
        content_hash="h-" + doc_id,
        metadata={"size_bytes": 10},
        parsed_text="# A",
    )


def test_no_dataset_is_created_implicitly_and_list_sorts_by_name():
    session = _session()
    assert list_datasets(session) == []
    assert list_datasets_with_stats(session) == []
    create_dataset(session, "beta")
    create_dataset(session, "Alpha")
    session.commit()
    assert [d.name for d in list_datasets(session)] == ["Alpha", "beta"]
    assert all(p["is_default"] is False and p["department"] == "" for p in list_datasets_with_stats(session))


def test_document_without_dataset_is_rejected():
    session = _session()
    try:
        save_parsed_document(session, _doc("d1", None, "data/a.md"))
        raise AssertionError("tài liệu phải thuộc một dataset")
    except ValueError:
        session.rollback()


def test_create_update_duplicate_case_insensitive():
    session = _session()
    created = create_dataset(session, "  Sổ tay  ", "mô tả")
    session.commit()
    assert created.name == "Sổ tay"
    try:
        create_dataset(session, "sổ TAY")
        raise AssertionError("phải 409 trùng tên")
    except DatasetConflict:
        session.rollback()
    other = create_dataset(session, "Mặc định")
    session.commit()
    updated = update_dataset(session, created.id, name="Quy chế")
    session.commit()
    assert updated.name == "Quy chế"
    try:
        update_dataset(session, created.id, name="MẶC ĐỊNH")
        raise AssertionError("phải 409 trùng tên dataset khác")
    except DatasetConflict:
        session.rollback()
    assert other.name == "Mặc định"


def test_validate_name_and_description():
    session = _session()
    for bad in ["", "   ", "x" * 101, "a\x00b"]:
        try:
            create_dataset(session, bad)
            raise AssertionError(f"phải từ chối {bad!r}")
        except (DatasetConflict, ValueError):
            session.rollback()
    try:
        create_dataset(session, "ok", "x" * 501)
        raise AssertionError("mô tả quá dài phải 422/409")
    except (DatasetConflict, ValueError):
        session.rollback()


def test_list_documents_filter_and_stats():
    session = _session()
    first = create_dataset(session, "Chung")
    other = create_dataset(session, "Khác")
    session.commit()
    save_parsed_document(session, _doc("d1", first.id, "data/a.md"))
    save_parsed_document(session, _doc("d2", other.id, "data/b.md"))
    session.commit()
    assert len(list_documents(session)) == 2
    assert len(list_documents(session, dataset_id=other.id)) == 1
    payloads = {p["id"]: p for p in list_datasets_with_stats(session)}
    assert payloads[first.id]["document_count"] == 1
    assert payloads[other.id]["document_count"] == 1
    assert payloads[other.id]["pending_count"] == 1
    assert get_dataset_with_stats(session, "missing") is None


def test_delete_legacy_default_dataset_and_missing():
    # Dòng `default` còn lại từ bản cũ giờ là dataset thường: xóa được cùng tài liệu.
    session = _session()
    session.add(Dataset(id="default", name="Mặc định"))
    session.commit()
    save_parsed_document(session, _doc("d1", "default", "data/a.md"))
    session.commit()
    records = delete_dataset_records(session, "default")
    session.commit()
    assert (records.documents, records.source_paths) == (1, ["data/a.md"])
    assert session.get(Dataset, "default") is None
    assert session.get(Document, "d1") is None
    try:
        delete_dataset_records(session, "missing")
        raise AssertionError("phải 404")
    except DatasetNotFound:
        session.rollback()


def test_apply_document_move_updates_metadata():
    session = _session()
    source = create_dataset(session, "Nguồn")
    other = create_dataset(session, "Đích")
    session.commit()
    doc = save_parsed_document(session, _doc("d1", source.id, "data/a.md"))
    session.commit()
    apply_document_move(session, doc, other.id, "data/datasets/%s/a.md" % other.id)
    session.commit()
    updated = session.get(Document, "d1")
    assert updated.dataset_id == other.id
    assert updated.source_path.endswith("a.md")
    assert updated.document_metadata["source"].endswith("a.md")


def test_chunk_record_ids_use_document_id():
    # ID chunk suy từ document_id, không từ source_path (S-02).
    from app.ingestion.pipeline import _chunk_records

    records, payload = _chunk_records("doc-uuid", "data/datasets/d1/a.md", "A", "# A\n\nNội dung")
    assert records
    assert all(r.id.startswith("doc-uuid::") for r in records)
    assert all(r.document_id == "doc-uuid" for r in records)
    assert payload[0]["metadata"]["document_id"] == "doc-uuid"


def test_pending_count_only_counts_needs_review():
    session = _session()
    ds = create_dataset(session, "Hiệu lực")
    session.commit()
    pending_doc = save_parsed_document(session, _doc("d-pending", ds.id, "data/p.md"))
    superseded_doc = save_parsed_document(session, _doc("d-sup", ds.id, "data/s.md"))
    superseded_doc.status = "superseded"
    session.commit()

    stats = get_dataset_with_stats(session, ds.id)
    assert pending_doc.status == "needs_review"
    assert stats is not None
    assert stats["pending_count"] == 1
    # Xóa là xóa hẳn: số tài liệu của nhóm giảm theo, không còn dòng "đã xóa" nằm lại.
    delete_document(session, "d-sup")
    session.commit()
    assert get_dataset_with_stats(session, ds.id)["document_count"] == 1


def test_create_update_group_contact_and_single_default():
    session = _session()
    first = create_dataset(session, "Một", department=" Phòng Đào tạo ", contact="  ", is_default=True)
    session.commit()
    assert (first.department, first.contact, first.is_default, first.enabled) == ("Phòng Đào tạo", None, True, True)
    # Nhóm mặc định bị tắt chỉ còn ở dữ liệu cũ: dựng thẳng bản ghi thay vì qua repository.
    second = create_dataset(session, "Hai", department="Phòng CTSV", enabled=False)
    first.is_default = False
    # Bỏ cờ nhóm cũ rồi mới bật nhóm mới, nếu không chỉ mục UNIQUE bộ phận báo lỗi.
    session.flush()
    second.is_default = True
    session.commit()
    session.refresh(first)
    assert (first.is_default, second.is_default, second.enabled) == (False, True, False)
    update_dataset(session, first.id, contact="0243", is_default=True)
    session.commit()
    session.refresh(second)
    assert (first.contact, first.is_default, second.is_default) == ("0243", True, False)
    update_dataset(session, first.id, department="Phòng Khảo thí", is_default=False, _clear_contact=True)
    session.commit()
    assert (first.department, first.contact, first.is_default) == ("Phòng Khảo thí", None, False)
    payload = get_dataset_with_stats(session, first.id)
    assert (payload["department"], payload["contact"], payload["is_default"]) == ("Phòng Khảo thí", None, False)
    for bad in ({"department": "x" * 151}, {"contact": "x" * 256}):
        try:
            update_dataset(session, first.id, **bad)
            raise AssertionError(f"phải từ chối {bad}")
        except ValueError:
            session.rollback()


def test_default_group_cannot_be_disabled():
    """Nhóm mặc định luôn bật: chặn mọi đường dẫn tới trạng thái vừa mặc định vừa tắt."""
    session = _session()
    default = create_dataset(session, "Mặc định", department="Phòng CTSV", is_default=True)
    other = create_dataset(session, "Khác", department="Phòng Đào tạo", enabled=False)
    session.commit()

    # Tạo nhóm tắt sẵn và đặt làm mặc định ngay → 409, không tạo bản ghi nào.
    try:
        create_dataset(session, "Tắt sẵn", department="Phòng CTSV", enabled=False, is_default=True)
        raise AssertionError("phải 409 khi tạo nhóm mặc định đang tắt")
    except DatasetConflict as exc:
        session.rollback()
        assert "luôn bật" in str(exc)

    # PATCH tắt nhóm đang là mặc định → 409.
    try:
        update_dataset(session, default.id, enabled=False)
        raise AssertionError("phải 409 khi tắt nhóm mặc định")
    except DatasetConflict as exc:
        session.rollback()
        assert "luôn bật" in str(exc)
    assert (default.enabled, default.is_default) == (True, True)

    # Đặt nhóm đang tắt làm mặc định mà không kèm enabled=true → 409.
    try:
        update_dataset(session, other.id, is_default=True)
        raise AssertionError("phải 409 khi đặt nhóm đang tắt làm mặc định")
    except DatasetConflict as exc:
        session.rollback()
        assert "luôn bật" in str(exc)
    assert (other.enabled, other.is_default) == (False, False)

    # Bật và đặt mặc định cùng lúc thì hợp lệ.
    update_dataset(session, other.id, is_default=True, enabled=True)
    session.commit()
    session.refresh(default)
    assert (other.enabled, other.is_default, default.is_default) == (True, True, False)


def test_legacy_disabled_default_group_can_be_enabled_again():
    """Dữ liệu cũ có nhóm mặc định bị tắt: luật chỉ chặn chiều tắt nên bật lại vẫn được."""
    session = _session()
    legacy = create_dataset(session, "Mặc định", department="Phòng CTSV")
    legacy.is_default = True
    legacy.enabled = False
    session.commit()

    assert update_dataset(session, legacy.id, enabled=True).enabled is True
    session.commit()
    assert (legacy.enabled, legacy.is_default) == (True, True)
    # Đặt lại đúng trạng thái cũ rồi bỏ cờ mặc định vẫn được (đang tắt, không còn mặc định).
    update_dataset(session, legacy.id, is_default=False, enabled=False)
    session.commit()
    assert (legacy.enabled, legacy.is_default) == (False, False)
