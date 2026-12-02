from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.evaluate_ragas import (
    _parse_args,
    _resolve_openai_client_kwargs,
    evaluate_ragas,
    load_dataset,
    main,
    normalize_case,
    validate_ragas_dataset,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO_ROOT / "documents" / "rag-eval" / "ragas-dataset.schema.json"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
EXAMPLE_PATH = FIXTURES_DIR / "ragas_dataset_example.json"


def _minimal_v1_payload(**overrides) -> dict:
    payload = {
        "schema_version": "ragas-1.0",
        "name": "sample_set",
        "samples": [
            {
                "id": "ptit_001",
                "user_input": "Địa chỉ cơ sở Hà Nội ở đâu?",
                "reference": "Km10, Đường Nguyễn Trãi, Hà Đông, Hà Nội.",
            }
        ],
    }
    payload.update(overrides)
    return payload


def test_json_schema_file_is_valid_draft_2020_12_and_accepts_example() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    example = json.loads(EXAMPLE_PATH.read_text(encoding="utf-8"))

    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.Draft202012Validator(schema).validate(example)


def test_load_dataset_ragas_1_0_example_and_split_filter() -> None:
    all_samples = load_dataset(EXAMPLE_PATH)
    assert len(all_samples) == 2
    assert [s["id"] for s in all_samples] == ["ptit_001", "ptit_002"]

    dev_samples = load_dataset(EXAMPLE_PATH, split="dev")
    assert [s["id"] for s in dev_samples] == ["ptit_001"]

    test_samples = load_dataset(EXAMPLE_PATH, split="test")
    assert [s["id"] for s in test_samples] == ["ptit_002"]


def test_load_dataset_defaults_missing_split_to_test(tmp_path: Path) -> None:
    path = tmp_path / "minimal.json"
    path.write_text(json.dumps(_minimal_v1_payload(), ensure_ascii=False), encoding="utf-8")

    samples = load_dataset(path)
    assert len(samples) == 1
    assert samples[0]["split"] == "test"
    assert len(load_dataset(path, split="test")) == 1
    assert load_dataset(path, split="dev") == []


def test_validate_ragas_dataset_rejects_unknown_keys_and_invalid_fields() -> None:
    bad_payload = _minimal_v1_payload(
        extra_root_key=True,
        samples=[
            {
                "id": "bad id!",
                "user_input": "Hi",
                "reference": "   ",
                "reference_context": "wrong singular key",
                "reference_contexts": [],
                "question_type": "unknown_type",
                "difficulty": "extreme",
                "split": "val",
                "metadata": {"created_by": "bot", "section": 123},
            }
        ],
    )
    errors = validate_ragas_dataset(bad_payload)
    joined = "\n".join(errors)

    assert "unknown keys ['extra_root_key']" in joined
    assert "unknown keys ['reference_context']" in joined
    assert ".id:" in joined
    assert ".user_input:" in joined
    assert ".reference:" in joined
    assert ".reference_contexts:" in joined
    assert ".question_type:" in joined
    assert ".difficulty:" in joined
    assert ".split:" in joined
    assert ".metadata.created_by:" in joined
    assert ".metadata.section:" in joined


def test_validate_ragas_dataset_rejects_duplicate_ids() -> None:
    payload = _minimal_v1_payload(
        samples=[
            {
                "id": "dup_01",
                "user_input": "Câu hỏi một?",
                "reference": "Đáp án một.",
            },
            {
                "id": "dup_01",
                "user_input": "Câu hỏi hai?",
                "reference": "Đáp án hai.",
            },
        ]
    )
    errors = validate_ragas_dataset(payload)
    assert any("duplicate id 'dup_01'" in err for err in errors)


def test_load_dataset_keeps_legacy_fixtures_compatible(tmp_path: Path) -> None:
    legacy_ragas = tmp_path / "legacy_ragas.json"
    legacy_ragas.write_text(
        json.dumps(
            [
                {
                    "id": 1,
                    "user_input": "Địa chỉ cơ sở Hà Nội ở đâu?",
                    "reference": "Km10, Đường Nguyễn Trãi, Hà Đông, Hà Nội.",
                    "reference_context": "Cơ sở Hà Nội: Km10 Nguyễn Trãi.",
                    "question_type": "factual",
                    "difficulty": "easy",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    loaded_ragas = load_dataset(legacy_ragas)
    assert len(loaded_ragas) == 1
    normalized_ragas = normalize_case(loaded_ragas[0], 1)
    assert normalized_ragas["user_input"] == "Địa chỉ cơ sở Hà Nội ở đâu?"
    assert normalized_ragas["reference_contexts"] == ["Cơ sở Hà Nội: Km10 Nguyễn Trãi."]

    legacy_faq = tmp_path / "legacy_faq.json"
    legacy_faq.write_text(
        json.dumps(
            [
                {
                    "id": "faq_01",
                    "question": "Tên tiếng Anh của Học viện là gì?",
                    "expected_terms": ["Posts and Telecommunications Institute of Technology"],
                    "reference_answer": "Posts and Telecommunications Institute of Technology.",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    loaded_faq = load_dataset(legacy_faq)
    assert len(loaded_faq) == 1
    normalized_faq = normalize_case(loaded_faq[0], 1)
    assert normalized_faq["user_input"] == "Tên tiếng Anh của Học viện là gì?"
    assert normalized_faq["reference"] == "Posts and Telecommunications Institute of Technology."


def test_normalize_case_supports_reference_contexts_list() -> None:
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


def test_cli_validate_only_mode(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc_ok = main(["--dataset", str(EXAMPLE_PATH), "--validate-only"])
    assert rc_ok == 0
    assert "Valid dataset" in capsys.readouterr().out

    bad_path = tmp_path / "invalid.json"
    bad_path.write_text(
        json.dumps(_minimal_v1_payload(schema_version="ragas-9.9")),
        encoding="utf-8",
    )
    rc_bad = main(["--dataset", str(bad_path), "--validate-only"])
    assert rc_bad == 1
    assert "failed ragas-1.0 schema validation" in capsys.readouterr().err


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
