from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from statistics import mean
from typing import Any

from app.core.config import settings
from app.generation.rag_chain import RagChain, rag_chain
from scripts.eval_dataset import UNKNOWN, parse_payload


DEFAULT_DATASET = Path(__file__).parents[1] / "tests" / "fixtures" / "data.json"
DEFAULT_REPORT = Path(__file__).parents[1] / "report.json"
RAGAS_SCHEMA_VERSION = "ragas-1.0"
SAMPLE_ID_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{1,63}$")
ALLOWED_ROOT_KEYS = frozenset({"schema_version", "name", "description", "corpus", "samples"})
ALLOWED_CORPUS_KEYS = frozenset({"documents", "version"})
ALLOWED_SAMPLE_KEYS = frozenset(
    {
        "id",
        "user_input",
        "reference",
        "reference_contexts",
        "question_type",
        "difficulty",
        "split",
        "metadata",
    }
)
ALLOWED_QUESTION_TYPES = frozenset(
    {
        "factual",
        "definition",
        "procedure",
        "comparison",
        "conditional",
        "multi_hop",
        "reasoning",
        "paraphrased",
        "tabular",
    }
)
ALLOWED_DIFFICULTIES = frozenset({"easy", "medium", "hard"})
ALLOWED_SPLITS = frozenset({"dev", "test"})
ALLOWED_CREATED_BY = frozenset({"human", "synthetic", "hybrid"})
METRIC_NAMES = (
    "context_precision",
    "context_recall",
    "faithfulness",
    "answer_relevancy",
    "answer_correctness",
)


@dataclass(frozen=True)
class RagasCaseResult:
    """Store Ragas scores and generated content for one evaluation case."""

    id: str
    question: str
    response: str
    retrieved_contexts: list[str]
    reference: str
    reference_context: str
    question_type: str
    difficulty: str
    scores: dict[str, float | None]
    errors: dict[str, str]
    reference_contexts: list[str] = field(default_factory=list)
    split: str = ""


class EvaluationProgress:
    """Render progress for pipeline generation and every Ragas metric."""

    def __init__(self, total_cases: int, metric_count: int) -> None:
        self.total_cases = total_cases
        self.steps_per_case = metric_count + 1
        self.total_steps = total_cases * self.steps_per_case
        self.completed_steps = 0
        self.started_at = time.monotonic()

    def show(self, case_number: int, case_id: str, stage: str) -> None:
        elapsed = time.monotonic() - self.started_at
        ratio = self.completed_steps / self.total_steps if self.total_steps else 1.0
        filled = round(24 * ratio)
        eta = (
            elapsed / self.completed_steps * (self.total_steps - self.completed_steps)
            if self.completed_steps
            else None
        )
        bar = "#" * filled + "-" * (24 - filled)
        eta_text = _format_duration(eta) if eta is not None else "--:--"
        print(
            f"\r[{bar}] {ratio:6.1%} case {case_number}/{self.total_cases} "
            f"{case_id[:28]:<28} {stage:<20} "
            f"elapsed {_format_duration(elapsed)} ETA {eta_text}",
            end="",
            file=sys.stderr,
            flush=True,
        )

    def advance(self, case_number: int, case_id: str, stage: str) -> None:
        self.completed_steps = min(self.total_steps, self.completed_steps + 1)
        self.show(case_number, case_id, stage)

    def skip_remaining_case_steps(self, case_number: int, case_id: str) -> None:
        self.completed_steps = max(self.completed_steps, case_number * self.steps_per_case)
        self.show(case_number, case_id, "pipeline error")

    def finish(self) -> None:
        if self.total_steps:
            self.completed_steps = self.total_steps
            self.show(self.total_cases, "complete", "done")
        print(file=sys.stderr, flush=True)


def _format_duration(seconds: float) -> str:
    seconds = max(0, round(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"


def _extract_reference_contexts(case: dict) -> tuple[list[str], str]:
    """Return both list and legacy string forms of reference contexts."""

    raw_list = case.get("reference_contexts")
    if isinstance(raw_list, list):
        contexts = [str(item).strip() for item in raw_list if str(item).strip()]
        return contexts, "\n\n".join(contexts)

    raw_single = str(case.get("reference_context", "")).strip()
    if raw_single:
        return [raw_single], raw_single
    return [], ""


def normalize_case(case: dict, case_number: int | None = None) -> dict:
    """Normalize both the legacy fixture format and the ragas-1.0 dataset format."""

    user_input = str(case.get("user_input") or case.get("question") or "").strip()
    reference = str(case.get("reference") or case.get("reference_answer") or "").strip()
    case_id = str(case.get("id") or f"case_{case_number or 1:04d}")

    if not user_input:
        raise ValueError(f"Case {case_id!r} has no user_input")
    if not reference:
        raise ValueError(f"Case {case_id!r} has no reference")

    reference_contexts, reference_context = _extract_reference_contexts(case)
    return {
        "id": case_id,
        "user_input": user_input,
        "reference": reference,
        "reference_context": reference_context,
        "reference_contexts": reference_contexts,
        "question_type": str(case.get("question_type", "")).strip(),
        "difficulty": str(case.get("difficulty", "")).strip(),
        "split": str(case.get("split", "")).strip(),
    }


def build_sample(
    case: dict,
    chain: RagChain,
    top_k: int,
    case_number: int | None = None,
) -> dict:
    """Run one question through the application and build a Ragas-compatible sample."""

    normalized = normalize_case(case, case_number)
    result = chain.answer(normalized["user_input"], top_k=top_k)
    return {
        **normalized,
        "response": str(result.get("answer", "")),
        "retrieved_contexts": [
            str(context.get("text", ""))
            for context in result.get("contexts", [])
            if context.get("text")
        ],
    }


def _resolve_openai_client_kwargs(
    *,
    api_key: str | None,
    fallback_api_key: str | None,
    base_url: str | None,
    role: str,
) -> dict[str, Any]:
    """Build kwargs for AsyncOpenAI supporting OpenAI default and custom base_url endpoints."""

    clean_base_url = (base_url or "").strip() or None
    clean_api_key = (api_key or "").strip() or (fallback_api_key or "").strip() or None
    if not clean_api_key:
        if clean_base_url:
            # Local OpenAI-compatible servers (e.g. Ollama, vLLM) often do not require a key.
            clean_api_key = "not-needed"
        else:
            env_hint = "RAGAS_JUDGE_API_KEY" if role == "judge" else "RAGAS_EMBEDDING_API_KEY"
            raise ValueError(
                f"Missing API key for Ragas {role}. "
                f"Set {env_hint} or OPENAI_API_KEY (or pass --{role}-base-url for a keyless local server)."
            )

    kwargs: dict[str, Any] = {"api_key": clean_api_key}
    if clean_base_url:
        kwargs["base_url"] = clean_base_url
    return kwargs


def create_metrics(
    judge_model: str,
    embedding_model: str,
    api_key: str | None = None,
    *,
    judge_base_url: str | None = None,
    judge_api_key: str | None = None,
    judge_temperature: float | None = None,
    judge_top_p: float | None = None,
    judge_max_tokens: int | None = None,
    embedding_base_url: str | None = None,
    embedding_api_key: str | None = None,
) -> dict[str, Any]:
    """Create modern Ragas metrics backed by OpenAI or OpenAI-compatible judge/embedding endpoints."""

    judge_kwargs = _resolve_openai_client_kwargs(
        api_key=judge_api_key,
        fallback_api_key=api_key,
        base_url=judge_base_url,
        role="judge",
    )
    embedding_kwargs = _resolve_openai_client_kwargs(
        api_key=embedding_api_key,
        fallback_api_key=api_key,
        base_url=embedding_base_url,
        role="embedding",
    )

    try:
        from openai import AsyncOpenAI
        from ragas.embeddings.base import embedding_factory
        from ragas.llms import llm_factory
        from ragas.metrics.collections import (
            AnswerCorrectness,
            AnswerRelevancy,
            ContextPrecision,
            ContextRecall,
            Faithfulness,
        )
    except ImportError as exc:
        raise RuntimeError(
            'Ragas dependencies are missing or incompatible. '
            'Run: pip install -e ".[eval]"'
        ) from exc

    judge_client = AsyncOpenAI(**judge_kwargs)
    embedding_client = (
        judge_client
        if embedding_kwargs == judge_kwargs
        else AsyncOpenAI(**embedding_kwargs)
    )
    llm_kwargs: dict[str, Any] = {"client": judge_client}
    if judge_temperature is not None:
        llm_kwargs["temperature"] = judge_temperature
    if judge_top_p is not None:
        llm_kwargs["top_p"] = judge_top_p
    if judge_max_tokens is not None:
        llm_kwargs["max_tokens"] = judge_max_tokens
    llm = llm_factory(judge_model, **llm_kwargs)
    embeddings = embedding_factory(
        "openai",
        model=embedding_model,
        client=embedding_client,
    )
    answer_relevancy = AnswerRelevancy(
        llm=llm,
        embeddings=embeddings,
        strictness=3,
    )
    # The stock prompt uses English examples and can generate English questions
    # from Vietnamese responses, which artificially lowers cosine similarity.
    answer_relevancy.prompt.instruction = """
Từ câu trả lời được cung cấp, hãy tạo đúng một câu hỏi mà câu trả lời đó trực tiếp giải đáp.
Câu hỏi tạo ra BẮT BUỘC phải bằng tiếng Việt và giữ nguyên các tên riêng, thuật ngữ,
mốc thời gian, đối tượng và phạm vi xuất hiện trong câu trả lời.
Đặt noncommittal là 1 nếu câu trả lời né tránh, mơ hồ hoặc không đưa ra thông tin trả lời;
ngược lại đặt là 0. Chỉ đánh giá nội dung, bỏ qua các ký hiệu trích dẫn dạng [1], [2].
""".strip()

    return {
        "context_precision": ContextPrecision(llm=llm),
        "context_recall": ContextRecall(llm=llm),
        "faithfulness": Faithfulness(llm=llm),
        "answer_relevancy": answer_relevancy,
        # Standard Ragas scoring combines factual overlap and semantic
        # similarity, avoiding excessive penalties for equivalent paraphrases.
        "answer_correctness": AnswerCorrectness(
            llm=llm,
            embeddings=embeddings,
            weights=[0.75, 0.25],
        ),
    }


def _metric_inputs(metric_name: str, sample: dict) -> dict:
    """Select only the sample fields accepted by a specific Ragas metric."""

    common = {
        "user_input": sample["user_input"],
        "response": sample["response"],
    }
    if metric_name == "faithfulness":
        return {**common, "retrieved_contexts": sample["retrieved_contexts"]}
    if metric_name == "context_precision":
        return {
            "user_input": sample["user_input"],
            "reference": sample["reference"],
            "retrieved_contexts": sample["retrieved_contexts"],
        }
    if metric_name == "context_recall":
        return {
            "user_input": sample["user_input"],
            "reference": sample["reference"],
            "retrieved_contexts": sample["retrieved_contexts"],
        }
    if metric_name == "answer_relevancy":
        return common
    if metric_name == "answer_correctness":
        return {**common, "reference": sample["reference"]}
    raise ValueError(f"Unsupported Ragas metric: {metric_name}")


async def _score_one_metric(
    name: str,
    metric: Any,
    sample: dict,
    progress_callback: Callable[[str, bool], None] | None = None,
) -> tuple[str, float | None, str | None]:
    """Run one Ragas metric and isolate exceptions to that metric."""

    if progress_callback:
        progress_callback(name, False)
    score: float | None = None
    error: str | None = None
    try:
        result = await metric.ascore(**_metric_inputs(name, sample))
        value = float(result.value)
        score = value if math.isfinite(value) else None
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    if progress_callback:
        progress_callback(name, True)
    return name, score, error


async def score_sample(
    sample: dict,
    metrics: dict[str, Any],
    progress_callback: Callable[[str, bool], None] | None = None,
    *,
    parallel_metrics: bool = True,
) -> RagasCaseResult:
    """Score one generated sample while isolating failures to individual metrics."""

    if parallel_metrics and len(metrics) > 1:
        outcomes = await asyncio.gather(
            *(
                _score_one_metric(name, metric, sample, progress_callback)
                for name, metric in metrics.items()
            )
        )
    else:
        outcomes = [
            await _score_one_metric(name, metric, sample, progress_callback)
            for name, metric in metrics.items()
        ]

    scores: dict[str, float | None] = {}
    errors: dict[str, str] = {}
    for name, score, error in outcomes:
        scores[name] = score
        if error is not None:
            errors[name] = error

    return RagasCaseResult(
        id=sample["id"],
        question=sample["user_input"],
        response=sample["response"],
        retrieved_contexts=sample["retrieved_contexts"],
        reference=sample["reference"],
        reference_context=sample["reference_context"],
        reference_contexts=sample.get("reference_contexts", []),
        question_type=sample["question_type"],
        difficulty=sample["difficulty"],
        split=sample.get("split", ""),
        scores=scores,
        errors=errors,
    )


async def evaluate_ragas(
    dataset: list[dict],
    chain: RagChain,
    metrics: dict[str, Any],
    top_k: int,
    show_progress: bool = False,
    *,
    concurrency: int = 4,
) -> dict:
    """Generate answers, run all Ragas metrics, and aggregate valid scores."""

    worker_limit = max(1, concurrency)
    parallel_metrics = worker_limit > 1
    semaphore = asyncio.Semaphore(worker_limit)
    results: list[RagasCaseResult | None] = [None] * len(dataset)
    progress = EvaluationProgress(len(dataset), len(metrics)) if show_progress else None

    async def _run_case(index: int, case: dict) -> None:
        case_number = index + 1
        case_id = str(case.get("id") or f"case_{case_number:04d}")
        async with semaphore:
            try:
                if progress:
                    progress.show(case_number, case_id, "pipeline")
                if worker_limit > 1:
                    sample = await asyncio.to_thread(build_sample, case, chain, top_k, case_number)
                else:
                    sample = build_sample(case, chain, top_k, case_number)
                if progress:
                    progress.advance(case_number, case_id, "pipeline done")

                def update_progress(metric_name: str, completed: bool) -> None:
                    if not progress:
                        return
                    if completed:
                        progress.advance(case_number, case_id, f"{metric_name} done")
                    else:
                        progress.show(case_number, case_id, metric_name)

                results[index] = await score_sample(
                    sample,
                    metrics,
                    update_progress,
                    parallel_metrics=parallel_metrics,
                )
            except Exception as exc:
                reference_contexts, reference_context = _extract_reference_contexts(case)
                normalized = {
                    "id": case_id,
                    "user_input": str(case.get("user_input") or case.get("question") or ""),
                    "reference": str(case.get("reference") or case.get("reference_answer") or ""),
                    "reference_context": reference_context,
                    "reference_contexts": reference_contexts,
                    "question_type": str(case.get("question_type", "")),
                    "difficulty": str(case.get("difficulty", "")),
                    "split": str(case.get("split", "")),
                }
                results[index] = RagasCaseResult(
                    id=normalized["id"],
                    question=normalized["user_input"],
                    response="",
                    retrieved_contexts=[],
                    reference=normalized["reference"],
                    reference_context=normalized["reference_context"],
                    reference_contexts=normalized["reference_contexts"],
                    question_type=normalized["question_type"],
                    difficulty=normalized["difficulty"],
                    split=normalized["split"],
                    scores={name: None for name in metrics},
                    errors={"pipeline": f"{type(exc).__name__}: {exc}"},
                )
                if progress:
                    progress.completed_steps = min(
                        progress.total_steps,
                        progress.completed_steps + progress.steps_per_case,
                    )
                    progress.show(case_number, case_id, "pipeline error")

    if worker_limit > 1:
        await asyncio.gather(*(_run_case(idx, case) for idx, case in enumerate(dataset)))
    else:
        for idx, case in enumerate(dataset):
            await _run_case(idx, case)

    if progress:
        progress.finish()

    completed_results = [item for item in results if item is not None]
    summary: dict[str, Any] = {
        "cases": len(completed_results),
        "top_k": top_k,
        "concurrency": worker_limit,
        "errors": sum(bool(item.errors) for item in completed_results),
    }
    for name in metrics:
        valid_scores = [
            item.scores[name]
            for item in completed_results
            if item.scores.get(name) is not None
        ]
        summary[name] = mean(valid_scores) if valid_scores else None

    available = [summary[name] for name in metrics if summary[name] is not None]
    summary["ragas_score"] = mean(available) if available else None
    return {"summary": summary, "results": [asdict(item) for item in completed_results]}


def _print_report(report: dict) -> None:
    """Print per-case Ragas scores followed by aggregate metrics."""

    for item in report["results"]:
        rendered = " ".join(
            f"{name}={item['scores'].get(name):.3f}"
            if item["scores"].get(name) is not None
            else f"{name}=ERROR"
            for name in METRIC_NAMES
        )
        print(f"[{item['id']}] {rendered}")

    summary = report["summary"]
    print("\nSummary")
    for name in (*METRIC_NAMES, "ragas_score"):
        value = summary.get(name)
        print(f"  {name:20} {value:.3f}" if value is not None else f"  {name:20} N/A")
    print(f"  {'errors':20} {summary['errors']}")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI options and validate evaluation thresholds."""

    parser = argparse.ArgumentParser(description="Evaluate the PTIT RAG system with Ragas.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument(
        "--split",
        choices=sorted(ALLOWED_SPLITS),
        default=None,
        help="Optional dataset split filter (dev or test).",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate the dataset format and exit without calling any LLM.",
    )
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument(
        "--concurrency",
        type=int,
        default=4,
        help="Number of cases to evaluate concurrently (1 = fully sequential, default: 4).",
    )
    parser.add_argument(
        "--judge-model",
        default=settings.ragas_judge_model,
        help="Judge LLM model name (default: RAGAS_JUDGE_MODEL).",
    )
    parser.add_argument(
        "--judge-base-url",
        default=settings.ragas_judge_base_url,
        help="Optional OpenAI-compatible base URL for the Ragas judge LLM (default: RAGAS_JUDGE_BASE_URL).",
    )
    parser.add_argument(
        "--judge-api-key",
        default=settings.ragas_judge_api_key,
        help="Optional API key for the Ragas judge LLM (default: RAGAS_JUDGE_API_KEY, fallback: OPENAI_API_KEY).",
    )
    parser.add_argument(
        "--judge-temperature",
        type=float,
        default=settings.ragas_judge_temperature,
        help="Optional temperature override for the Ragas judge LLM (default: RAGAS_JUDGE_TEMPERATURE).",
    )
    parser.add_argument(
        "--judge-top-p",
        type=float,
        default=settings.ragas_judge_top_p,
        help="Optional top_p override for the Ragas judge LLM (default: RAGAS_JUDGE_TOP_P).",
    )
    parser.add_argument(
        "--judge-max-tokens",
        type=int,
        default=settings.ragas_judge_max_tokens,
        help="Optional max_tokens override for the Ragas judge LLM (default: RAGAS_JUDGE_MAX_TOKENS).",
    )
    parser.add_argument(
        "--embedding-model",
        default=settings.ragas_embedding_model,
        help="Embedding model used by answer_relevancy/answer_correctness (default: RAGAS_EMBEDDING_MODEL).",
    )
    parser.add_argument(
        "--embedding-base-url",
        default=settings.ragas_embedding_base_url,
        help="Optional OpenAI-compatible base URL for Ragas embeddings (default: RAGAS_EMBEDDING_BASE_URL).",
    )
    parser.add_argument(
        "--embedding-api-key",
        default=settings.ragas_embedding_api_key,
        help="Optional API key for Ragas embeddings (default: RAGAS_EMBEDDING_API_KEY, fallback: OPENAI_API_KEY).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_REPORT,
        help=f"JSON report path (default: {DEFAULT_REPORT}).",
    )
    parser.add_argument("--fail-below", type=float, help="Fail when ragas_score is below this value.")
    parser.add_argument("--no-progress", action="store_true", help="Disable the progress bar.")
    args = parser.parse_args(argv)
    if not 1 <= args.top_k <= 10:
        parser.error("--top-k must be between 1 and 10")
    if not 1 <= args.concurrency <= 32:
        parser.error("--concurrency must be between 1 and 32")
    if args.fail_below is not None and not 0.0 <= args.fail_below <= 1.0:
        parser.error("--fail-below must be between 0 and 1")
    return args


def validate_ragas_dataset(payload: Any) -> list[str]:
    """Validate a ragas-1.0 dataset object and return all schema/integrity errors."""

    if not isinstance(payload, dict):
        return ["root: must be a JSON object"]

    errors: list[str] = []
    unknown_root = sorted(set(payload.keys()) - ALLOWED_ROOT_KEYS)
    if unknown_root:
        errors.append(f"root: unknown keys {unknown_root}")

    if payload.get("schema_version") != RAGAS_SCHEMA_VERSION:
        errors.append(f"schema_version: must be {RAGAS_SCHEMA_VERSION!r}")

    name = payload.get("name")
    if not isinstance(name, str) or not name.strip():
        errors.append("name: must be a non-empty string")

    if "description" in payload and not isinstance(payload["description"], str):
        errors.append("description: must be a string")

    if "corpus" in payload:
        corpus = payload["corpus"]
        if not isinstance(corpus, dict):
            errors.append("corpus: must be an object")
        else:
            unknown_corpus = sorted(set(corpus.keys()) - ALLOWED_CORPUS_KEYS)
            if unknown_corpus:
                errors.append(f"corpus: unknown keys {unknown_corpus}")
            if "documents" in corpus:
                docs = corpus["documents"]
                if (
                    not isinstance(docs, list)
                    or not docs
                    or not all(isinstance(item, str) and item.strip() for item in docs)
                ):
                    errors.append("corpus.documents: must be a non-empty array of non-empty strings")
            if "version" in corpus and not isinstance(corpus["version"], str):
                errors.append("corpus.version: must be a string")

    samples = payload.get("samples")
    if not isinstance(samples, list) or not samples:
        errors.append("samples: must be a non-empty array")
        return errors

    seen_ids: set[str] = set()
    for index, sample in enumerate(samples):
        loc = f"samples[{index}]"
        if not isinstance(sample, dict):
            errors.append(f"{loc}: must be an object")
            continue

        sample_id = sample.get("id")
        label = f"{loc} ({sample_id})" if isinstance(sample_id, str) and sample_id else loc

        unknown_keys = sorted(set(sample.keys()) - ALLOWED_SAMPLE_KEYS)
        if unknown_keys:
            errors.append(f"{label}: unknown keys {unknown_keys}")

        if not isinstance(sample_id, str) or not SAMPLE_ID_PATTERN.match(sample_id):
            errors.append(f"{loc}.id: must match {SAMPLE_ID_PATTERN.pattern!r}")
        elif sample_id in seen_ids:
            errors.append(f"{label}.id: duplicate id {sample_id!r}")
        else:
            seen_ids.add(sample_id)

        user_input = sample.get("user_input")
        if not isinstance(user_input, str) or len(user_input.strip()) < 3:
            errors.append(f"{label}.user_input: must be a string with at least 3 characters")

        reference = sample.get("reference")
        if not isinstance(reference, str) or not reference.strip():
            errors.append(f"{label}.reference: must be a non-empty string")

        if "reference_contexts" in sample:
            contexts = sample["reference_contexts"]
            if (
                not isinstance(contexts, list)
                or not contexts
                or not all(isinstance(item, str) and item.strip() for item in contexts)
            ):
                errors.append(
                    f"{label}.reference_contexts: must be a non-empty array of non-empty strings"
                )

        if "question_type" in sample and sample["question_type"] not in ALLOWED_QUESTION_TYPES:
            errors.append(
                f"{label}.question_type: must be one of {sorted(ALLOWED_QUESTION_TYPES)}"
            )

        if "difficulty" in sample and sample["difficulty"] not in ALLOWED_DIFFICULTIES:
            errors.append(f"{label}.difficulty: must be one of {sorted(ALLOWED_DIFFICULTIES)}")

        if "split" in sample and sample["split"] not in ALLOWED_SPLITS:
            errors.append(f"{label}.split: must be one of {sorted(ALLOWED_SPLITS)}")

        if "metadata" in sample:
            metadata = sample["metadata"]
            if not isinstance(metadata, dict):
                errors.append(f"{label}.metadata: must be an object")
            else:
                for key in ("source_doc", "section", "reviewed_by", "notes"):
                    if key in metadata and not isinstance(metadata[key], str):
                        errors.append(f"{label}.metadata.{key}: must be a string")
                if "created_by" in metadata and metadata["created_by"] not in ALLOWED_CREATED_BY:
                    errors.append(
                        f"{label}.metadata.created_by: must be one of {sorted(ALLOWED_CREATED_BY)}"
                    )

    return errors


def load_dataset(path: Path, *, split: str | None = None) -> list[dict]:
    """Load a ragas-1.0 dataset or a legacy JSON array/wrapped object/Markdown block."""

    raw = path.read_text(encoding="utf-8").strip()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("```json")
        if start == -1:
            start = raw.find("```")
        if start == -1:
            raise ValueError(f"{path} is not valid JSON")
        start = raw.find("\n", start) + 1
        end = raw.find("```", start)
        if start == 0 or end == -1:
            raise ValueError(f"{path} contains an incomplete JSON code block")
        payload = json.loads(raw[start:end].strip())

    if isinstance(payload, dict) and "schema_version" in payload:
        errors = validate_ragas_dataset(payload)
        if errors:
            details = "\n  - ".join(errors)
            raise ValueError(f"{path} failed ragas-1.0 schema validation:\n  - {details}")
        samples = [
            {"split": "test", **sample}
            for sample in payload["samples"]
        ]
    else:
        if isinstance(payload, dict):
            for key in ("data", "samples", "cases", "questions"):
                if isinstance(payload.get(key), list):
                    payload = payload[key]
                    break

        if not isinstance(payload, list) or not all(isinstance(item, dict) for item in payload):
            raise ValueError(
                f"{path} must contain a JSON array of objects "
                "(or an object with data/samples/cases/questions)."
            )
        samples = payload

    if split is not None:
        samples = [item for item in samples if item.get("split") == split]
    return samples


def main(argv: list[str] | None = None) -> int:
    """Run the Ragas evaluation and optionally enforce a CI quality threshold."""

    args = _parse_args(argv)
    try:
        dataset = load_dataset(args.dataset, split=args.split)
    except ValueError as exc:
        print(f"Dataset error: {exc}", file=sys.stderr)
        return 1

    if args.validate_only:
        split_note = f" (split={args.split})" if args.split else ""
        print(f"Valid dataset: {args.dataset} ({len(dataset)} samples{split_note})")
        return 0

    try:
        metrics = create_metrics(
            args.judge_model,
            args.embedding_model,
            settings.openai_api_key,
            judge_base_url=args.judge_base_url,
            judge_api_key=args.judge_api_key,
            judge_temperature=args.judge_temperature,
            judge_top_p=args.judge_top_p,
            judge_max_tokens=args.judge_max_tokens,
            embedding_base_url=args.embedding_base_url,
            embedding_api_key=args.embedding_api_key,
        )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    report = asyncio.run(
        evaluate_ragas(
            dataset,
            rag_chain,
            metrics,
            args.top_k,
            show_progress=not args.no_progress,
            concurrency=args.concurrency,
        )
    )
    _print_report(report)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\nWrote JSON report to {args.output}")

    score = report["summary"]["ragas_score"]
    if report["summary"]["errors"] or score is None:
        return 1
    if args.fail_below is not None and score < args.fail_below:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
