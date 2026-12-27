"""Unit test cho metadata dùng chung trong `evaluation.run_info`."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from evaluation import benchmark, confidence, run_info


def test_llm_snapshot_reexported_and_shared() -> None:
    assert confidence.llm_snapshot is run_info.llm_snapshot
    assert benchmark.llm_snapshot is run_info.llm_snapshot


def test_run_info_import_does_not_load_app() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys, evaluation.run_info; "
                "assert not any(m == 'app' or m.startswith('app.') for m in sys.modules)"
            ),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr


def test_llm_snapshot_omits_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import settings

    class FakeProvider:
        model_name = "gpt-4.1-mini"
        api_key = "sk-must-not-leak"

        def is_configured(self) -> bool:
            return True

    monkeypatch.setattr(settings, "llm_provider", "openai_compatible")
    monkeypatch.setattr("app.llm.get_llm_provider", lambda: FakeProvider())

    snapshot = run_info.llm_snapshot()
    assert snapshot == {
        "provider": "openai_compatible",
        "model": "gpt-4.1-mini",
        "configured": True,
    }
    assert "sk-must-not-leak" not in str(snapshot)


def test_build_run_metadata_supports_optional_split(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dataset_file = tmp_path / "sample.json"
    dataset_file.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(run_info, "git_info", lambda: {"commit": "1234", "branch": "dev", "dirty": False})
    monkeypatch.setattr(run_info, "snapshot_corpus", lambda: {"fingerprint": "fp"})
    monkeypatch.setattr(run_info, "snapshot_config", lambda: {"chunk_strategy": "legal"})
    monkeypatch.setattr(run_info, "llm_snapshot", lambda: {"provider": "openai", "model": "m", "configured": True})

    without_split = run_info.build_run_metadata(
        dataset_path=dataset_file,
        dataset_name="sample",
        cases=2,
        elapsed_seconds=1.23456,
    )
    assert "split" not in without_split["dataset"]
    assert without_split["elapsed_seconds"] == 1.235

    with_split = run_info.build_run_metadata(
        dataset_path=dataset_file,
        dataset_name="sample",
        cases=1,
        elapsed_seconds=0.5,
        split="test",
        include_split=True,
    )
    assert with_split["dataset"]["split"] == "test"


def test_snapshot_config_records_query_decomposition(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "query_decomposition_enabled", True)
    monkeypatch.setattr(settings, "query_decomposition_max_queries", 4)

    snapshot = run_info.snapshot_config()

    assert snapshot["query_decomposition_enabled"] is True
    assert snapshot["query_decomposition_max_queries"] == 4
    # Cờ cũ vẫn được ghi để so sánh được với báo cáo trước.
    assert "multi_query_use_llm" in snapshot


def test_snapshot_config_records_effective_vector_threshold(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import settings

    # 0.30 cũ bị gate coi là chưa đặt: snapshot ghi ngưỡng hiệu lực, không phải giá trị thô.
    monkeypatch.setattr(settings, "embedding_model", "uncalibrated-embedding")
    monkeypatch.setattr(settings, "retrieval_min_vector_score", 0.30)
    snapshot = run_info.snapshot_config()
    assert snapshot["retrieval_min_vector_score"] is None
    assert snapshot["retrieval_min_vector_score_source"] == "uncalibrated"

    monkeypatch.setattr(settings, "embedding_model", "text-embedding-3-small")
    snapshot = run_info.snapshot_config()
    assert snapshot["retrieval_min_vector_score"] == 0.37
    assert snapshot["retrieval_min_vector_score_source"] == "calibrated"

    monkeypatch.setattr(settings, "retrieval_min_vector_score", 0.42)
    snapshot = run_info.snapshot_config()
    assert snapshot["retrieval_min_vector_score"] == 0.42
    assert snapshot["retrieval_min_vector_score_source"] == "override"

    assert "retrieval_min_bm25_score" not in snapshot
    assert set(snapshot) == {*run_info.CONFIG_FIELDS, *run_info.DERIVED_CONFIG_FIELDS}
