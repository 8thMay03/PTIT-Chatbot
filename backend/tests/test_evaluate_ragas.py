from __future__ import annotations

import json
from pathlib import Path

import pytest

from evaluation.ragas_eval import (
    _parse_args,
    _resolve_openai_client_kwargs,
    evaluate_ragas,
    load_dataset,
    main,
    normalize_case,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
EXAMPLE_PATH = FIXTURES_DIR / "eval_schema_v2_example.json"


def test_load_dataset_maps_v2_cases_and_skips_unanswerable() -> None:
    samples = load_dataset(EXAMPLE_PATH)
    ids = [sample["id"] for sample in samples]

    assert "ex_unanswerable_cutoff_score" not in ids
    assert ids[0] == "ex_single_hop_engineer_min_credits"
    assert len(ids) == 5
    first = samples[0]
    assert first["user_input"].endswith("?")
    assert first["reference"]
    assert len(first["reference_contexts"]) == 1
    assert first["question_type"] == "single_hop"
    assert first["difficulty"] == "easy"
    assert first["split"] == "dev"

    assert [sample["id"] for sample in load_dataset(EXAMPLE_PATH, split="dev")] == [first["id"]]
    assert len(load_dataset(EXAMPLE_PATH, split="test")) == 4


def test_load_dataset_rejects_non_v2_files(tmp_path: Path) -> None:
    legacy = tmp_path / "legacy.json"
    legacy.write_text(
        json.dumps([{"id": "faq_01", "question": "Hỏi?", "reference_answer": "Đáp."}], ensure_ascii=False),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="schema v2"):
        load_dataset(legacy)

    ragas = tmp_path / "ragas.json"
    ragas.write_text(
        json.dumps({"schema_version": "ragas-1.0", "name": "x", "samples": []}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="schema_version"):
        load_dataset(ragas)


def test_normalize_case_joins_reference_contexts() -> None:
    sample = {
        "id": "ptit_multi",
        "user_input": "Câu hỏi hai đoạn?",
        "reference": "Đáp án tổng hợp.",
        "reference_contexts": ["Đoạn 1.", "Đoạn 2."],
        "question_type": "multi_hop",
        "difficulty": "medium",
        "split": "test",
    }
    normalized = normalize_case(sample, 1)
    assert normalized["reference_contexts"] == ["Đoạn 1.", "Đoạn 2."]
    assert normalized["reference_context"] == "Đoạn 1.\n\nĐoạn 2."
    assert normalized["split"] == "test"

    with pytest.raises(ValueError, match="reference"):
        normalize_case({"id": "x", "user_input": "Hỏi?"}, 1)


def test_cli_validate_only_mode(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--dataset", str(EXAMPLE_PATH), "--validate-only"]) == 0
    assert "Valid dataset" in capsys.readouterr().out

    bad_path = tmp_path / "invalid.json"
    bad_path.write_text(json.dumps({"schema_version": 2, "cases": [{"id": "a"}]}), encoding="utf-8")
    assert main(["--dataset", str(bad_path), "--validate-only"]) == 1
    assert "lỗi schema v2" in capsys.readouterr().err


def test_resolve_openai_client_kwargs_supports_custom_provider_and_fallbacks() -> None:
    custom = _resolve_openai_client_kwargs(
        api_key="custom-key",
        fallback_api_key="openai-key",
        base_url="https://openrouter.ai/api/v1",
        role="judge",
    )
    assert custom == {
        "api_key": "custom-key",
        "base_url": "https://openrouter.ai/api/v1",
    }

    local_keyless = _resolve_openai_client_kwargs(
        api_key=None,
        fallback_api_key=None,
        base_url="http://localhost:11434/v1",
        role="embedding",
    )
    assert local_keyless == {
        "api_key": "not-needed",
        "base_url": "http://localhost:11434/v1",
    }

    fallback = _resolve_openai_client_kwargs(
        api_key=None,
        fallback_api_key="openai-key",
        base_url=None,
        role="judge",
    )
    assert fallback == {"api_key": "openai-key"}

    with pytest.raises(ValueError, match="RAGAS_JUDGE_API_KEY"):
        _resolve_openai_client_kwargs(
            api_key=None,
            fallback_api_key=None,
            base_url=None,
            role="judge",
        )


def test_parse_args_accepts_custom_ragas_provider_flags() -> None:
    args = _parse_args(
        [
            "--dataset",
            str(EXAMPLE_PATH),
            "--judge-model",
            "openai/gpt-4.1-mini",
            "--judge-base-url",
            "https://openrouter.ai/api/v1",
            "--judge-api-key",
            "sk-or-test",
            "--embedding-model",
            "qwen3-embedding:0.6b",
            "--embedding-base-url",
            "http://localhost:11434/v1",
            "--embedding-api-key",
            "local-key",
        ]
    )
    assert args.judge_model == "openai/gpt-4.1-mini"
    assert args.judge_base_url == "https://openrouter.ai/api/v1"
    assert args.judge_api_key == "sk-or-test"
    assert args.embedding_model == "qwen3-embedding:0.6b"
    assert args.embedding_base_url == "http://localhost:11434/v1"
    assert args.embedding_api_key == "local-key"
    assert args.concurrency == 4

    args_custom_conc = _parse_args(["--dataset", str(EXAMPLE_PATH), "--concurrency", "8"])
    assert args_custom_conc.concurrency == 8


async def test_evaluate_ragas_concurrency_preserves_order_and_isolates_errors() -> None:
    import asyncio
    from types import SimpleNamespace

    class FakeChain:
        def answer(self, question: str, top_k: int = 4) -> dict:
            if "fail_pipeline" in question:
                raise RuntimeError("boom")
            return {"answer": f"ans:{question}", "contexts": [{"text": "ctx"}]}

    class SlowMetric:
        def __init__(self, delay_map: dict[str, float], score: float) -> None:
            self.delay_map = delay_map
            self.score = score

        async def ascore(self, **kwargs) -> SimpleNamespace:
            await asyncio.sleep(self.delay_map.get(kwargs["user_input"], 0.01))
            return SimpleNamespace(value=self.score)

    dataset = [
        {"id": "c1", "user_input": "slow_q", "reference": "ref1"},
        {"id": "c2", "user_input": "fast_q", "reference": "ref2"},
        {"id": "c3", "user_input": "fail_pipeline", "reference": "ref3"},
    ]
    metrics = {
        "faithfulness": SlowMetric({"slow_q": 0.06, "fast_q": 0.01}, 0.9),
        "answer_relevancy": SlowMetric({"slow_q": 0.06, "fast_q": 0.01}, 0.8),
    }

    report = await evaluate_ragas(
        dataset,
        FakeChain(),  # type: ignore[arg-type]
        metrics,
        top_k=4,
        concurrency=3,
    )
    assert [item["id"] for item in report["results"]] == ["c1", "c2", "c3"]
    assert report["summary"]["concurrency"] == 3
    assert report["summary"]["cases"] == 3
    assert report["summary"]["errors"] == 1
    assert report["summary"]["faithfulness"] == pytest.approx(0.9)
    assert report["summary"]["answer_relevancy"] == pytest.approx(0.8)
    assert "pipeline" in report["results"][2]["errors"]


def test_cli_writes_run_metadata_and_redacts_api_keys(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from evaluation import ragas_eval, run_info

    class FakeChain:
        def answer(self, question: str, top_k: int = 4) -> dict:
            return {
                "answer": f"Trả lời: {question}",
                "contexts": [{"text": "Ngữ cảnh mẫu."}],
            }

    class FakeMetric:
        async def ascore(self, **kwargs) -> SimpleNamespace:
            return SimpleNamespace(value=0.85)

    monkeypatch.setattr(ragas_eval, "rag_chain", FakeChain())
    monkeypatch.setattr(
        ragas_eval,
        "create_metrics",
        lambda *args, **kwargs: {"faithfulness": FakeMetric()},
    )
    monkeypatch.setattr(
        run_info,
        "snapshot_corpus",
        lambda: {"fingerprint": "abc123", "documents": 1, "chunk_strategy": "legal", "chunks": 10},
    )
    monkeypatch.setattr(
        run_info,
        "git_info",
        lambda: {"commit": "deadbeef", "branch": "feat/eval-report-run-config", "dirty": False},
    )
    monkeypatch.setattr(
        run_info,
        "llm_snapshot",
        lambda: {"provider": "openai", "model": "gpt-4.1-mini", "configured": True},
    )
    monkeypatch.setattr(ragas_eval.settings, "openai_api_key", "sk-secret-openai-999")
    monkeypatch.setattr(ragas_eval.settings, "openai_compatible_api_key", "sk-secret-llm-888")
    monkeypatch.setattr(ragas_eval.settings, "reranker_api_key", "sk-secret-rerank-777")
    monkeypatch.setattr(ragas_eval.settings, "embedding_api_key", "sk-secret-emb-666")

    output_path = tmp_path / "ragas_report.json"
    exit_code = main(
        [
            "--dataset",
            str(EXAMPLE_PATH),
            "--split",
            "dev",
            "--judge-model",
            "openai/gpt-4.1-mini",
            "--judge-base-url",
            "https://openrouter.ai/api/v1",
            "--judge-api-key",
            "sk-secret-judge-111",
            "--judge-temperature",
            "0.0",
            "--judge-top-p",
            "1.0",
            "--judge-max-tokens",
            "512",
            "--embedding-model",
            "text-embedding-3-small",
            "--embedding-base-url",
            "http://localhost:11434/v1",
            "--embedding-api-key",
            "sk-secret-embed-222",
            "--output",
            str(output_path),
            "--no-progress",
        ]
    )

    assert exit_code == 0
    raw = output_path.read_text(encoding="utf-8")
    for secret in (
        "sk-secret-openai-999",
        "sk-secret-llm-888",
        "sk-secret-rerank-777",
        "sk-secret-emb-666",
        "sk-secret-judge-111",
        "sk-secret-embed-222",
    ):
        assert secret not in raw

    payload = json.loads(raw)
    assert payload["created_at"]
    assert isinstance(payload["elapsed_seconds"], float)
    assert payload["git"] == {"commit": "deadbeef", "branch": "feat/eval-report-run-config", "dirty": False}
    assert payload["dataset"] == {
        "path": str(EXAMPLE_PATH),
        "name": "eval_schema_v2_example",
        "sha256": run_info.dataset_sha256(EXAMPLE_PATH),
        "cases": 1,
        "split": "dev",
    }
    assert payload["corpus"]["fingerprint"] == "abc123"
    assert set(payload["config"]) == {*run_info.CONFIG_FIELDS, *run_info.DERIVED_CONFIG_FIELDS}
    assert payload["llm"] == {"provider": "openai", "model": "gpt-4.1-mini", "configured": True}
    assert payload["judge"] == {
        "judge_model": "openai/gpt-4.1-mini",
        "judge_base_url": "https://openrouter.ai/api/v1",
        "judge_temperature": 0.0,
        "judge_top_p": 1.0,
        "judge_max_tokens": 512,
        "embedding_model": "text-embedding-3-small",
        "embedding_base_url": "http://localhost:11434/v1",
    }
    assert payload["summary"]["cases"] == 1
    assert payload["summary"]["ragas_score"] == pytest.approx(0.85)
    assert len(payload["results"]) == 1
