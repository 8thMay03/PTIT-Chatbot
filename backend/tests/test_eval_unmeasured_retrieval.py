"""Đánh giá câu trả lời không được báo hit=0 khi truy xuất chưa được đo (A1 ticket 14, mục 7).

Khi LLM chưa cấu hình, chuỗi ném lỗi trước khi trả tập đoạn. Trước đây mọi ca như vậy được ghi
``retrieval_hit=False`` và ``reciprocal_rank=0.0``, nên bảng số liệu báo hit rate/MRR thấp giả —
trông như một bước hồi quy truy xuất không có thật.
"""

from __future__ import annotations

from app.llm import LLMConfigurationError
from evaluation.answers import evaluate, evaluate_case
from evaluation.dataset import EvalCase, EvidenceGroup


class _UnconfiguredChain:
    """Chuỗi ném lỗi như khi chưa cấu hình LLM (ticket 04)."""

    def answer(self, question: str, top_k: int = 4) -> dict:
        raise LLMConfigurationError("LLM provider is not configured: OpenAICompatibleProvider.")


class _WorkingChain:
    def __init__(self, contexts: list[dict], answer: str = "450 điểm TOEIC [1].") -> None:
        self.contexts = contexts
        self.answer_text = answer

    def answer(self, question: str, top_k: int = 4) -> dict:
        return {"answer": self.answer_text, "contexts": self.contexts, "sources": [{"citation_id": 1}]}


def _case() -> EvalCase:
    return EvalCase(id="toeic", query="?", evidence=(EvidenceGroup(terms=(("450",),)),))


def test_unmeasured_retrieval_is_none_not_a_miss() -> None:
    result = evaluate_case(_case(), _UnconfiguredChain(), top_k=4)

    assert result.retrieval_hit is None
    assert result.reciprocal_rank is None
    assert result.error is not None


def test_aggregate_metrics_exclude_unmeasured_cases() -> None:
    """Một ca đo được (hit, RR=1) + một ca lỗi: hit rate và MRR phải là 1.0, không phải 0.5."""
    hit = _WorkingChain([{"text": "Chuẩn đầu ra yêu cầu 450 điểm TOEIC."}])

    report = evaluate([_case()], hit, top_k=4)
    assert report["summary"]["retrieval_hit_rate"] == 1.0
    assert report["summary"]["retrieval_mrr"] == 1.0

    mixed = evaluate([_case(), _case()], _MixedChain(hit), top_k=4)

    assert mixed["summary"]["cases"] == 2
    assert mixed["summary"]["retrieval_cases"] == 1
    assert mixed["summary"]["retrieval_hit_rate"] == 1.0
    assert mixed["summary"]["retrieval_mrr"] == 1.0
    # Ca lỗi vẫn được đếm riêng, không bị giấu.
    assert mixed["summary"]["errors"] == 1


class _MixedChain:
    """Ca đầu trả lời được, ca sau ném lỗi — mô phỏng lỗi LLM thoáng qua."""

    def __init__(self, working: _WorkingChain) -> None:
        self._working = working
        self._calls = 0

    def answer(self, question: str, top_k: int = 4) -> dict:
        self._calls += 1
        if self._calls > 1:
            raise LLMConfigurationError("boom")
        return self._working.answer(question, top_k=top_k)


def test_all_cases_failing_reports_zero_with_an_explicit_denominator() -> None:
    """Toàn bộ lỗi: điểm số là 0 nhưng ``retrieval_cases`` nói rõ chưa đo được ca nào."""
    report = evaluate([_case(), _case()], _UnconfiguredChain(), top_k=4)

    assert report["summary"]["retrieval_cases"] == 0
    assert report["summary"]["retrieval_hit_rate"] == 0.0
    assert report["summary"]["errors"] == 2
