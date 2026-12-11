"""Cột ``chunks.tokenized_text``: pipeline ghi khi chia đoạn, script backfill điền cho kho cũ.

``search_text`` (header ngữ cảnh + nội dung) giữ nguyên — nó vẫn là đầu vào embedding và vẫn
được ``scripts/check_chunks.py`` kiểm. Kết quả tách từ cho BM25 nằm ở cột riêng.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.models import Chunk
from app.embeddings.models import HashEmbeddingModel
from app.ingestion.pipeline import IngestionPipeline
from app.retrieval import tokenization
from app.retrieval.tokenization import segmenter_available
from scripts import backfill_tokenized_text
from tests.test_search_text import NullVectorStore, _memory_engine, _patch_pipeline_sessions

_ALL_CHUNKS = select(Chunk).order_by(Chunk.chunk_strategy, Chunk.chunk_index)

_DOC = (
    "# Học phần tự chọn\n\n"
    "Sinh viên đăng ký học phần tự chọn theo quy định của nhà trường.\n\n"
    "Mỗi học phần tự chọn có khối lượng tối thiểu là hai tín chỉ.\n"
)


@pytest.fixture(autouse=True)
def _segmentation_on(monkeypatch):
    monkeypatch.setattr(settings, "bm25_segmentation_enabled", True)
    tokenization.reset_segmenter_cache()


@pytest.fixture(autouse=True)
def _segmenter_present():
    if not segmenter_available():
        pytest.skip("Chưa cài underthesea: không kiểm được kết quả tách từ.")


def _indexed(tmp_path: Path, monkeypatch):
    engine = _memory_engine()
    _patch_pipeline_sessions(monkeypatch, engine)
    pipeline = IngestionPipeline(embedding_model=HashEmbeddingModel(), vector_store=NullVectorStore())
    tmp_path.mkdir(parents=True, exist_ok=True)
    source = tmp_path / "hoc-phan.md"
    source.write_text(_DOC, encoding="utf-8")
    pipeline.chunk_document(pipeline.parse_path(source, dataset_id="ds-test")["id"])
    return sessionmaker(bind=engine, future=True)


def _snapshot(factory) -> dict[str, tuple[str, str, str, list[float] | None]]:
    with factory() as session:
        return {
            chunk.id: (chunk.text, chunk.search_text, chunk.tokenized_text, chunk.embedding)
            for chunk in session.scalars(_ALL_CHUNKS)
        }


def _by_position(factory) -> dict[tuple[str, int], tuple[str, str]]:
    """Nội dung theo (chiến lược, chỉ số) — bền qua hai lần nạp có id tài liệu khác nhau."""
    with factory() as session:
        return {
            (chunk.chunk_strategy, chunk.chunk_index): (chunk.text, chunk.search_text)
            for chunk in session.scalars(_ALL_CHUNKS)
        }


def test_chunking_writes_tokenized_text_for_both_strategies(tmp_path: Path, monkeypatch) -> None:
    factory = _indexed(tmp_path, monkeypatch)

    snapshot = _snapshot(factory)
    assert snapshot
    for chunk_id, (_, search_text, tokenized, _) in snapshot.items():
        assert tokenized, chunk_id
        # Từ ghép được lưu dưới dạng một token.
        assert "học_phần" in tokenized.split(), chunk_id
        # ``search_text`` vẫn là văn bản có tiêu đề ngữ cảnh, không bị tách từ.
        assert "học phần" in search_text


def test_search_text_is_unchanged_by_segmentation(tmp_path: Path, monkeypatch) -> None:
    factory = _indexed(tmp_path, monkeypatch)
    on = _by_position(factory)

    monkeypatch.setattr(settings, "bm25_segmentation_enabled", False)
    factory_off = _indexed(tmp_path / "off", monkeypatch)
    off = _by_position(factory_off)

    # Cùng văn bản, cùng chiến lược: `text`/`search_text` phải trùng tuyệt đối; chỉ cột tách từ khác.
    assert on == off
    with factory_off() as session:
        assert all(chunk.tokenized_text == "" for chunk in session.scalars(_ALL_CHUNKS))


# ==========================================
# Script backfill
# ==========================================
def _clear_tokenized_text(factory) -> dict[str, str]:
    """Mô phỏng kho nạp trước A1: cột tách từ trống."""
    with factory() as session:
        for chunk in session.scalars(_ALL_CHUNKS):
            chunk.tokenized_text = ""
        session.commit()
        return {chunk.id: chunk.text for chunk in session.scalars(_ALL_CHUNKS)}


def test_backfill_dry_run_writes_nothing(tmp_path: Path, monkeypatch, capsys) -> None:
    factory = _indexed(tmp_path, monkeypatch)
    before = _snapshot(factory)
    _clear_tokenized_text(factory)
    cleared = _snapshot(factory)

    assert backfill_tokenized_text.main([], session_factory=factory) == 0

    assert _snapshot(factory) == cleared
    assert "Dry-run" in capsys.readouterr().out


def test_backfill_fills_empty_column_and_rerun_is_noop(tmp_path: Path, monkeypatch) -> None:
    factory = _indexed(tmp_path, monkeypatch)
    expected = _snapshot(factory)
    _clear_tokenized_text(factory)

    assert backfill_tokenized_text.main(["--apply"], session_factory=factory) == 0

    after = _snapshot(factory)
    assert after.keys() == expected.keys()
    for chunk_id, (text, search_text, tokenized, embedding) in after.items():
        assert tokenized == expected[chunk_id][2]
        # Chỉ cột tách từ đổi: text, search_text, vector giữ nguyên.
        assert (text, search_text, embedding) == (
            expected[chunk_id][0],
            expected[chunk_id][1],
            expected[chunk_id][3],
        )

    with factory() as session:
        assert backfill_tokenized_text.plan_backfill(session).updates == {}


def test_backfill_skips_document_whose_text_drifted(tmp_path: Path, monkeypatch) -> None:
    factory = _indexed(tmp_path, monkeypatch)
    _clear_tokenized_text(factory)
    with factory() as session:
        chunk = session.scalars(_ALL_CHUNKS).first()
        chunk.text = chunk.text + " (đã sửa tay)"
        session.commit()
    before = _snapshot(factory)

    assert backfill_tokenized_text.main(["--apply"], session_factory=factory) == 1

    assert _snapshot(factory) == before


def test_backfill_skips_document_whose_search_text_drifted(tmp_path: Path, monkeypatch) -> None:
    factory = _indexed(tmp_path, monkeypatch)
    _clear_tokenized_text(factory)
    with factory() as session:
        chunk = session.scalars(select(Chunk).where(Chunk.chunk_strategy == "legal")).first()
        chunk.search_text = "tiêu đề khác > mục khác\nnội dung khác"
        session.commit()
    before = _snapshot(factory)

    assert backfill_tokenized_text.main(["--apply"], session_factory=factory) == 1

    assert _snapshot(factory) == before


def test_backfill_refuses_when_flag_disabled(tmp_path: Path, monkeypatch, capsys) -> None:
    factory = _indexed(tmp_path, monkeypatch)
    _clear_tokenized_text(factory)
    before = _snapshot(factory)
    monkeypatch.setattr(settings, "bm25_segmentation_enabled", False)

    assert backfill_tokenized_text.main(["--apply"], session_factory=factory) == 2

    assert _snapshot(factory) == before
    assert "BM25_SEGMENTATION_ENABLED" in capsys.readouterr().err
