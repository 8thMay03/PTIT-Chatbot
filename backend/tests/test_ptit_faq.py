import json
import asyncio
import unicodedata
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.ingestion.chunker import Chunk, split_text
from app.retrieval.bm25 import rank_bm25
from evaluation.dataset import EvalCase, EvidenceGroup
from evaluation.answers import _citation_validity, evaluate_case, load_faq_cases
from evaluation.ragas_eval import _format_duration, build_sample, evaluate_ragas


FAQ_PATH = Path(__file__).parent / "fixtures" / "ptit_faq.json"
# Trích ngắn D26 đóng gói sẵn trong repo — đủ cho toàn bộ case FAQ.
HANDBOOK_EXCERPT_PATH = (
    Path(__file__).parent / "fixtures" / "corpus" / "so-tay-sinh-vien-d26-excerpt.md"
)


def _load_faq_cases() -> list[dict]:
    return json.loads(FAQ_PATH.read_text(encoding="utf-8"))


def _split_into_chunks(text: str) -> list[Chunk]:
    return split_text(
        unicodedata.normalize("NFC", text),
        chunk_size=900,
        chunk_overlap=150,
    )


def _corpus_markdown_files() -> list[Path]:
    root = Path(settings.documents_path)
    if not root.is_dir():
        return []
    return sorted(
        path
        for path in root.rglob("*.md")
        if path.is_file() and path.name != "test_chunker_tables _1_.md"
    )


def _assert_case_finds_expected_evidence(case: dict, chunks: list[Chunk]) -> None:
    ranked = rank_bm25(
        case["question"],
        [chunk.text for chunk in chunks],
        top_k=50,
    )
    retrieved_texts = [unicodedata.normalize("NFC", chunks[index].text).casefold() for index, _ in ranked]
    expected_terms = [unicodedata.normalize("NFC", term).casefold() for term in case["expected_terms"]]

    matching_text = next(
        (
            text
            for text in retrieved_texts
            if all(term in text for term in expected_terms)
        ),
        None,
    )

    assert matching_text is not None, (
        f"Không tìm thấy bằng chứng cho câu hỏi: {case['question']!r}. "
        f"Các cụm từ cần có trong cùng một chunk: {case['expected_terms']!r}"
    )


@pytest.fixture(scope="module")
def handbook_chunks() -> list[Chunk]:
    handbook = HANDBOOK_EXCERPT_PATH.read_text(encoding="utf-8")
    return _split_into_chunks(handbook)


@pytest.fixture(scope="module")
def corpus_chunks() -> list[Chunk]:
    corpus_files = _corpus_markdown_files()
    if not corpus_files:
        pytest.skip(
            "Bỏ qua test kho tài liệu đầy đủ: không tìm thấy file .md nào trong "
            f"'{settings.documents_path}' (thư mục data/ bị gitignore, chỉ có trên "
            "máy có dữ liệu thật). Các case FAQ vẫn được kiểm tra trên trích ngắn "
            f"đóng gói sẵn tại '{HANDBOOK_EXCERPT_PATH}'."
        )
    corpus = "\n\n".join(path.read_text(encoding="utf-8") for path in corpus_files)
    return _split_into_chunks(corpus)


@pytest.mark.parametrize(
    "case",
    _load_faq_cases(),
    ids=lambda case: case["id"],
)
def test_common_ptit_question_retrieves_expected_evidence(
    case: dict,
    handbook_chunks: list[Chunk],
) -> None:
    """Keep common PTIT questions grounded in the checked-in D26 handbook excerpt."""
    _assert_case_finds_expected_evidence(case, handbook_chunks)


@pytest.mark.corpus
@pytest.mark.parametrize(
    "case",
    _load_faq_cases(),
    ids=lambda case: case["id"],
)
def test_common_ptit_question_retrieves_expected_evidence_from_full_corpus(
    case: dict,
    corpus_chunks: list[Chunk],
) -> None:
    """Full corpus must contain the evidence for every FAQ case.

    Không so top_k BM25 ở đây: trên kho đầy đủ, các đoạn cùng chủ đề (ví dụ
    "Giám đốc Học viện" của các đơn vị trực thuộc) có thể lấn át kết quả đúng
    trong top-50. Kiểm tra xếp hạng vẫn do test trên fixture đảm nhiệm.
    """
    expected_terms = [
        unicodedata.normalize("NFC", term).casefold()
        for term in case["expected_terms"]
    ]
    matching_text = next(
        (
            unicodedata.normalize("NFC", chunk.text).casefold()
            for chunk in corpus_chunks
            if all(term in unicodedata.normalize("NFC", chunk.text).casefold() for term in expected_terms)
        ),
        None,
    )

    assert matching_text is not None, (
        f"Kho tài liệu trong '{settings.documents_path}' không chứa bằng chứng cho "
        f"câu hỏi: {case['question']!r}. Các cụm từ cần có trong cùng một chunk: "
        f"{case['expected_terms']!r}"
    )


def test_evaluation_metrics_score_retrieval_answer_and_citations() -> None:
    contexts = [
        {"text": "Chuẩn đầu ra yêu cầu 450 điểm TOEIC."},
        {"text": "Nội dung không liên quan."},
    ]
    answer = "Sinh viên cần đạt 450 điểm TOEIC [1]."

    class FakeChain:
        def __init__(self, contexts: list[dict]) -> None:
            self.contexts = contexts

        def answer(self, question: str, top_k: int) -> dict:
            return {"answer": answer, "contexts": self.contexts, "sources": [{"citation_id": 1}]}

    # Hai slot trong một nhóm bằng chứng phải nằm chung một context.
    case = EvalCase(id="toeic", query="?", evidence=(EvidenceGroup(terms=(("450",), ("TOEIC",))),))
    result = evaluate_case(case, FakeChain(contexts), top_k=4)
    assert result.retrieval_hit and result.reciprocal_rank == 1.0
    assert result.answer_keyword_recall == 1.0
    assert result.citation_validity == 1.0
    split = [{"text": "450 điểm"}, {"text": "TOEIC"}]
    assert not evaluate_case(case, FakeChain(split), top_k=4).retrieval_hit

    # Mỗi nhóm có thể nằm ở context khác; trúng khi top-k phủ đủ nhóm.
    multi = EvalCase(
        id="toeic2",
        query="?",
        evidence=(EvidenceGroup(terms=(("450",),)), EvidenceGroup(terms=(("TOEIC",),))),
    )
    assert evaluate_case(multi, FakeChain(split), top_k=4).reciprocal_rank == 0.5

    assert _citation_validity(answer, [{"citation_id": 1}]) == 1.0
    assert _citation_validity(answer, [{"citation_id": 2}]) == 0.0


def test_evaluate_skips_v2_cases_without_keyword_terms() -> None:
    example = Path(__file__).parent / "fixtures" / "eval_schema_v2_example.json"
    ids = {case.id for case in load_faq_cases(example)}
    # global (không bằng chứng) và không có đáp án bị bỏ; các câu có terms được giữ.
    assert ids == {
        "ex_single_hop_engineer_min_credits",
        "ex_comparison_main_vs_summer_max",
        "ex_multi_hop_internship_july",
        "ex_aggregation_warning_levels",
    }


def test_ragas_evaluator_builds_samples_and_aggregates_metrics() -> None:
    class FakeChain:
        def answer(self, question: str, top_k: int) -> dict:
            return {
                "answer": "Sinh viên cần đạt 450 điểm TOEIC [1].",
                "contexts": [{"text": "Chuẩn đầu ra yêu cầu 450 điểm TOEIC."}],
            }

    class FakeMetric:
        def __init__(self, value: float) -> None:
            self.value = value

        async def ascore(self, **kwargs) -> SimpleNamespace:
            assert kwargs
            return SimpleNamespace(value=self.value)

    case = {
        "id": "english_requirement",
        "user_input": "Chuẩn tiếng Anh là bao nhiêu?",
        "reference": "Sinh viên cần đạt 450 điểm TOEIC.",
    }
    sample = build_sample(case, FakeChain(), top_k=4)

    assert sample["retrieved_contexts"] == ["Chuẩn đầu ra yêu cầu 450 điểm TOEIC."]

    report = asyncio.run(
        evaluate_ragas(
            [case],
            FakeChain(),
            {
                "context_precision": FakeMetric(0.8),
                "context_recall": FakeMetric(0.6),
                "faithfulness": FakeMetric(0.9),
                "answer_relevancy": FakeMetric(1.0),
                "answer_correctness": FakeMetric(0.7),
            },
            top_k=4,
        )
    )

    assert report["summary"]["context_precision"] == pytest.approx(0.8)
    assert report["summary"]["context_recall"] == pytest.approx(0.6)
    assert report["summary"]["faithfulness"] == pytest.approx(0.9)
    assert report["summary"]["answer_relevancy"] == pytest.approx(1.0)
    assert report["summary"]["answer_correctness"] == pytest.approx(0.7)
    assert report["summary"]["ragas_score"] == pytest.approx(0.8)
    assert report["summary"]["errors"] == 0


def test_ragas_progress_formats_duration() -> None:
    assert _format_duration(65) == "01:05"
    assert _format_duration(3661) == "01:01:01"


def test_answers_cli_writes_run_metadata_without_secrets(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from evaluation import answers, run_info

    example = Path(__file__).parent / "fixtures" / "eval_schema_v2_example.json"

    class FakeChain:
        def answer(self, question: str, top_k: int) -> dict:
            return {
                "answer": "Tối thiểu 150 tín chỉ [1].",
                "contexts": [{"text": "Chương trình kỹ sư tối thiểu 150 tín chỉ."}],
                "sources": [{"citation_id": 1}],
            }

    corpus_calls = 0

    def fake_corpus() -> dict:
        nonlocal corpus_calls
        corpus_calls += 1
        return {"fingerprint": "corpus-hash", "documents": 1, "chunk_strategy": "legal", "chunks": 5}

    monkeypatch.setattr(answers, "rag_chain", FakeChain())
    monkeypatch.setattr(run_info, "snapshot_corpus", fake_corpus)
    monkeypatch.setattr(
        run_info,
        "git_info",
        lambda: {"commit": "cafebabe", "branch": "feat/eval-report-run-config", "dirty": False},
    )
    monkeypatch.setattr(
        run_info,
        "llm_snapshot",
        lambda: {"provider": "openai", "model": "gpt-4.1-mini", "configured": True},
    )
    monkeypatch.setattr(settings, "openai_api_key", "sk-secret-answers-777")
    monkeypatch.setattr(settings, "openai_compatible_api_key", "sk-secret-answers-666")
    monkeypatch.setattr(settings, "reranker_api_key", "sk-secret-answers-555")

    # D-01 Phương án A: không truyền --output thì không ghi file và không chạm DB snapshot_corpus.
    assert answers.main(["--dataset", str(example), "--top-k", "4"]) == 0
    assert corpus_calls == 0

    output_path = tmp_path / "answers_report.json"
    assert answers.main(["--dataset", str(example), "--top-k", "4", "--output", str(output_path)]) == 0
    assert corpus_calls == 1

    raw = output_path.read_text(encoding="utf-8")
    assert "sk-secret-answers-777" not in raw
    assert "sk-secret-answers-666" not in raw
    assert "sk-secret-answers-555" not in raw

    payload = json.loads(raw)
    assert payload["created_at"]
    assert isinstance(payload["elapsed_seconds"], float)
    assert payload["git"]["commit"] == "cafebabe"
    assert payload["dataset"] == {
        "path": str(example),
        "name": "eval_schema_v2_example",
        "sha256": run_info.dataset_sha256(example),
        "cases": 4,
    }
    assert payload["corpus"]["fingerprint"] == "corpus-hash"
    assert set(payload["config"]) == {*run_info.CONFIG_FIELDS, *run_info.DERIVED_CONFIG_FIELDS}
    assert payload["llm"] == {"provider": "openai", "model": "gpt-4.1-mini", "configured": True}
    assert payload["summary"]["cases"] == 4
    assert payload["summary"]["top_k"] == 4
    assert len(payload["results"]) == 4
