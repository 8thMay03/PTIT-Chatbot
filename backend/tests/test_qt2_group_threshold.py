"""QT2 hai ngưỡng (ticket 11): câu không đủ căn cứ chỉ đoán phòng ban khi đoạn đứng đầu đủ gần.

Ngưỡng căn cứ quyết định có trả lời hay không; ngưỡng chọn nhóm (thấp hơn) chỉ quyết định có
đoán được nhóm tri thức hay phải dùng nhóm mặc định. Xét trên danh sách **đã xếp hạng lại**.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api import routes
from app.core.config import settings
from app.db.models import Base, Dataset, Document
from app.generation.answer_control import select_group_document_id
from app.generation.confidence import VECTOR_THRESHOLDS
from app.generation.refusal import NO_CONTEXT_ANSWER


def _chunk(document_id: str | None, vector_score: float | None, **extra) -> dict:
    chunk = {"rank": 1, **extra}
    if document_id is not None:
        chunk["document_id"] = document_id
    if vector_score is not None:
        chunk["vector_score"] = vector_score
    return chunk


# ==========================================
# Hàm thuần chọn nhóm
# ==========================================


def test_top_chunk_above_the_group_threshold_picks_its_document() -> None:
    chunks = [_chunk("d-exam", 0.52), _chunk("d-fee", 0.30)]

    assert select_group_document_id(chunks, 0.36) == "d-exam"


def test_top_chunk_below_the_group_threshold_falls_back_to_the_default_group() -> None:
    chunks = [_chunk("d-exam", 0.35), _chunk("d-fee", 0.30)]

    assert select_group_document_id(chunks, 0.36) is None


def test_no_chunk_means_the_default_group() -> None:
    assert select_group_document_id([], 0.36) is None


def test_top_chunk_without_a_vector_score_means_the_default_group() -> None:
    # Đoạn không có điểm vector (chế độ chỉ BM25): không có tín hiệu để đoán nhóm.
    assert select_group_document_id([_chunk("d-exam", None)], 0.36) is None


def test_threshold_boundary_is_inclusive() -> None:
    assert select_group_document_id([_chunk("d-exam", 0.36)], 0.36) == "d-exam"


def test_the_decision_reads_the_top_chunk_only() -> None:
    # Đoạn thứ hai mạnh hơn không được quyết định phòng ban (danh sách đã xếp hạng).
    chunks = [_chunk("d-exam", 0.10), _chunk("d-fee", 0.90)]

    assert select_group_document_id(chunks, 0.36) is None


def test_default_group_threshold_is_below_every_calibrated_answer_threshold() -> None:
    """Mặc định phải nằm dưới ngưỡng căn cứ, nếu không nhánh đoán nhóm không bao giờ chạy."""
    default = settings.retrieval_min_group_vector_score

    assert isinstance(default, float)
    for model, threshold in VECTOR_THRESHOLDS.items():
        assert default < threshold, f"{model}: ngưỡng chọn nhóm {default} không thấp hơn {threshold}"


# ==========================================
# Nối vào câu trả lời không đủ căn cứ
# ==========================================


@pytest.fixture
def contact_db(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'qt2.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as session:
        session.add_all(
            [
                Dataset(id="g-exam", name="Lịch thi", department="Phòng Giáo vụ", enabled=True),
                Dataset(id="g-fee", name="Học phí", department="Phòng Tài chính kế toán", enabled=True),
                Dataset(
                    id="g-default",
                    name="FAQ",
                    department="Phòng Công tác sinh viên",
                    contact="ctsv@ptit.edu.vn",
                    is_default=True,
                ),
            ]
        )
        session.add_all(
            [
                Document(id="d-exam", dataset_id="g-exam", source_path="a.md", content_hash="h1"),
                Document(id="d-fee", dataset_id="g-fee", source_path="b.md", content_hash="h2"),
            ]
        )
        session.commit()
    return factory


def _debug(selected: list[dict]) -> dict:
    return {"selected_chunks": selected, "retrieved_chunks": selected}


def test_no_context_answer_names_the_group_of_the_top_selected_chunk(contact_db) -> None:
    answer = routes._no_context_answer_for(contact_db, _debug([_chunk("d-exam", 0.52)]))

    assert answer.startswith(NO_CONTEXT_ANSWER)
    assert "Phòng Giáo vụ" in answer


def test_no_context_answer_uses_the_default_group_when_the_top_chunk_is_weak(contact_db) -> None:
    answer = routes._no_context_answer_for(contact_db, _debug([_chunk("d-exam", 0.10)]))

    assert "Phòng Công tác sinh viên" in answer
    assert "Phòng Giáo vụ" not in answer


def test_no_context_answer_uses_the_default_group_without_any_chunk(contact_db) -> None:
    answer = routes._no_context_answer_for(contact_db, {"selected_chunks": []})

    assert "Phòng Công tác sinh viên" in answer


def test_no_context_answer_ignores_the_raw_candidate_list(contact_db) -> None:
    """Chỉ danh sách đã xếp hạng lại quyết định phòng ban (ticket 11)."""
    debug = {
        "retrieved_chunks": [_chunk("d-fee", 0.90)],
        "selected_chunks": [_chunk("d-exam", 0.10)],
    }

    answer = routes._no_context_answer_for(contact_db, debug)

    assert "Phòng Công tác sinh viên" in answer
    assert "Phòng Tài chính kế toán" not in answer


def test_group_threshold_comes_from_the_live_setting(contact_db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "retrieval_min_group_vector_score", 0.60)
    answer = routes._no_context_answer_for(contact_db, _debug([_chunk("d-exam", 0.52)]))
    assert "Phòng Công tác sinh viên" in answer

    monkeypatch.setattr(settings, "retrieval_min_group_vector_score", 0.40)
    answer = routes._no_context_answer_for(contact_db, _debug([_chunk("d-exam", 0.52)]))
    assert "Phòng Giáo vụ" in answer


def test_group_lookup_failure_still_returns_the_no_context_answer() -> None:
    class ExplodingFactory:
        def __call__(self):
            raise RuntimeError("database is down")

    answer = routes._no_context_answer_for(ExplodingFactory(), _debug([_chunk("d-exam", 0.52)]))

    assert answer == NO_CONTEXT_ANSWER
