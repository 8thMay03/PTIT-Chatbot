"""Tác vụ nền cập nhật đồ thị: khi nào được tạo, không chặn việc khác, và hủy câu trả lời lưu đệm."""

import threading
import time

import pytest

from app.api import routes
from app.core.config import settings
from app.db.models import Dataset, Document
from app.graph import sync
from app.graph.client import GraphUnavailable
from app.graph.curriculum_store import DocumentReport
from app.ingestion import pipeline as pipeline_module
from app.ingestion.jobs import ParseJobManager

CNTT = "ctdt_nganh-cong-nghe-thong-tin.md"


@pytest.fixture
def store(api_db, monkeypatch):
    with api_db() as session:
        session.add(Dataset(id="ds", name="Chương trình đào tạo"))
        session.flush()
        for document_id, name in (("d1", CNTT), ("d2", "quy-che.md")):
            session.add(
                Document(id=document_id, dataset_id="ds", file_name=name, source_path=name, content_hash=name)
            )
        session.commit()
    monkeypatch.setattr(sync, "SessionLocal", api_db)
    monkeypatch.setattr("app.db.session.SessionLocal", api_db)
    return api_db


@pytest.fixture
def manager(tmp_path, monkeypatch):
    created = ParseJobManager(pipeline=object(), staging_root=tmp_path)
    monkeypatch.setattr("app.ingestion.jobs.parse_jobs", created)
    monkeypatch.setattr(routes, "parse_jobs", created)
    return created


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(settings, "graph_curriculum_enabled", True)
    monkeypatch.setattr(sync, "is_reachable", lambda: True)


def _wait(manager, job_id, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = manager.get(job_id)
        if job.status in ("succeeded", "failed"):
            return job
        time.sleep(0.01)
    raise AssertionError(manager.get(job_id))


# ==========================================
# Khi nào tạo tác vụ
# ==========================================
def test_only_documents_used_by_the_graph_get_a_job(store, manager, enabled, monkeypatch) -> None:
    monkeypatch.setattr(sync, "sync_document", lambda document_id, on_progress=None: {"relations": 7})

    assert sync.schedule_document_sync(["d1", "d2", "khong-co"]) == 1

    [job] = manager.list()
    assert (job.kind, job.document_id, job.dataset_id, job.file_name) == ("graph", "d1", "ds", CNTT)
    assert _wait(manager, job.id).result == {"relations": 7}
    assert routes._parse_job_payload(manager.get(job.id)).result.relations == 7


def test_no_job_when_flags_are_off_or_neo4j_is_down(store, manager, monkeypatch) -> None:
    monkeypatch.setattr(settings, "graph_curriculum_enabled", False)
    monkeypatch.setattr(sync, "is_reachable", lambda: pytest.fail("Cờ tắt thì không được thử kết nối."))
    assert sync.schedule_document_sync(["d1"]) == 0

    monkeypatch.setattr(settings, "graph_curriculum_enabled", True)
    monkeypatch.setattr(sync, "is_reachable", lambda: False)
    assert sync.schedule_document_sync(["d1"]) == 0
    assert manager.list() == []


def test_unreachable_port_is_detected_quickly(monkeypatch) -> None:
    monkeypatch.setattr(settings, "neo4j_password", "x")
    monkeypatch.setattr(settings, "neo4j_uri", "bolt://127.0.0.1:1")
    started = time.perf_counter()
    assert sync.is_reachable() is False
    assert time.perf_counter() - started < 3


def test_scheduling_error_never_reaches_ingestion(store, enabled, monkeypatch) -> None:
    def broken(_ids):
        raise RuntimeError("db")

    monkeypatch.setattr(sync, "documents_in_graph", broken)
    assert sync.schedule_document_sync(["d1"]) == 0


# ==========================================
# Tác vụ
# ==========================================
def test_failed_job_shows_error_and_can_run_again(store, manager, enabled, monkeypatch) -> None:
    def broken(document_id, on_progress=None):
        raise GraphUnavailable("graph_error", "Không kết nối được Neo4j hoặc máy chủ đang bận.")

    monkeypatch.setattr(sync, "sync_document", broken)
    failed = _wait(manager, manager.enqueue_graph("d1", label=CNTT).id)
    assert failed.status == "failed" and "Neo4j" in failed.error
    assert failed.progress_message == "Cập nhật đồ thị thất bại"

    monkeypatch.setattr(sync, "sync_document", lambda document_id, on_progress=None: {"relations": 1})
    assert _wait(manager, manager.enqueue_graph("d1", label=CNTT).id).status == "succeeded"


def test_graph_job_does_not_block_document_work(store, manager, monkeypatch) -> None:
    release, started = threading.Event(), threading.Event()

    def slow(document_id, on_progress=None):
        started.set()
        release.wait(3)
        return {}

    monkeypatch.setattr(sync, "sync_document", slow)
    first = manager.enqueue_graph("d1")
    assert started.wait(3)
    try:
        assert manager.active_for_document("d1") is None
        # Chia đoạn lại khi job trước đang đọc bản cũ: phải có đúng một job chạy sau.
        second = manager.enqueue_graph("d1")
        assert second is not None and second.id != first.id
        assert manager.enqueue_graph("d1") is None
    finally:
        release.set()
    assert _wait(manager, second.id).status == "succeeded"


def test_sync_clears_cached_answers_after_writing(store, enabled, monkeypatch) -> None:
    order: list[str] = []
    monkeypatch.setattr(sync, "get_graph_client", lambda: object())
    monkeypatch.setattr(
        "app.graph.curriculum_store.sync_document",
        lambda client, session, document_id: order.append("ghi") or DocumentReport("CNTT", CNTT, 3, 3),
    )
    monkeypatch.setattr(
        "app.db.repositories.invalidate_cache_for_document_groups", lambda session, ids: order.append(f"hủy {ids}")
    )

    assert sync.sync_document("d1") == {"relations": 3}
    assert order == ["ghi", "hủy ['d1']"]


# ==========================================
# Nơi kích hoạt và API chạy lại
# ==========================================
def test_every_chunking_entry_point_schedules_the_graph() -> None:
    """Mọi hàm thay đoạn trong DB phải báo cho đồ thị; hàm mới quên gọi thì test này hỏng."""
    import inspect

    pipeline = pipeline_module.IngestionPipeline
    replacing = [
        name
        for name, method in inspect.getmembers(pipeline, inspect.isfunction)
        if any(call in inspect.getsource(method) for call in ("replace_document_chunks(", "replace_knowledge_base("))
    ]
    assert {"chunk_document", "chunk_documents", "ingest_documents"} <= set(replacing)
    for name in replacing:
        assert "_schedule_graph_sync(" in inspect.getsource(getattr(pipeline, name)), name


def test_retry_endpoint(admin_client, store, manager, enabled, monkeypatch) -> None:
    monkeypatch.setattr(sync, "sync_document", lambda document_id, on_progress=None: {"relations": 2})

    response = admin_client.post("/api/documents/d1/graph")
    assert response.status_code == 202 and response.json()["kind"] == "graph"
    assert _wait(manager, response.json()["id"]).status == "succeeded"
    assert admin_client.post("/api/documents/d2/graph").status_code == 409
    assert admin_client.post("/api/documents/khong-co/graph").status_code == 404
    monkeypatch.setattr(sync, "is_reachable", lambda: False)
    assert admin_client.post("/api/documents/d1/graph").status_code == 503
    monkeypatch.setattr(settings, "graph_curriculum_enabled", False)
    assert admin_client.post("/api/documents/d1/graph").status_code == 409


def test_retry_endpoint_requires_admin(client) -> None:
    assert client.post("/api/documents/d1/graph").status_code == 401


def test_warm_up_opens_nothing_when_every_flag_is_off(monkeypatch) -> None:
    for flag in ("graph_curriculum_enabled", "graph_regulation_enabled", "graph_aggregate_enabled"):
        monkeypatch.setattr(settings, flag, False)
    monkeypatch.setattr(sync, "is_configured", lambda: True)
    assert sync.warm_up_in_background() is None


@pytest.mark.parametrize("flag", ["graph_regulation_enabled", "graph_aggregate_enabled"])
def test_warm_up_opens_the_connection_for_the_regulation_graph_alone(flag, monkeypatch) -> None:
    for name in ("graph_curriculum_enabled", "graph_regulation_enabled", "graph_aggregate_enabled"):
        monkeypatch.setattr(settings, name, name == flag)
    timeouts = []

    class Client:
        def read(self, query, params, *, timeout):
            timeouts.append(timeout)
            return []

    monkeypatch.setattr(sync, "is_configured", lambda: True)
    monkeypatch.setattr(sync, "get_graph_client", Client)
    sync.entity_names.clear()
    sync.warm_up_in_background().join(5)
    sync.entity_names.clear()
    assert timeouts == [15.0]
