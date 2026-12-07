"""Bất biến của hai bộ test chuyên biệt trên Sổ tay D26 (schema v2) — không cần DB.

- `ptit_d26_multihop.json`: câu multi-hop, mỗi câu 2-3 nhóm bằng chứng ở các chunk khác nhau, kèm
  vài câu near_miss.
- `ptit_d26_global.json`: câu global; khác `ptit_d26_v2`, mỗi câu có nhóm bằng chứng cho từng ý
  chính để đo coverage@k, cùng `required_claims` cho chấm câu trả lời.

Việc kiểm bằng chứng trên chunk thật (và việc các nhóm multi-hop rơi vào chunk khác nhau) chạy bằng
skill `eval-testcase-v2` (`.claude/skills/eval-testcase-v2/scripts/corpus.py check`), vì cần index
Postgres.
"""

from collections import Counter
from pathlib import Path

import pytest

from evaluation.dataset import load_cases, normalize_text

FIXTURES = Path(__file__).parent / "fixtures"
DOC_ID = "Sổ tay sinh viên D26 _1_.pdf"
MULTIHOP = load_cases(FIXTURES / "ptit_d26_multihop.json")
GLOBAL = load_cases(FIXTURES / "ptit_d26_global.json")
BASELINE = load_cases(FIXTURES / "ptit_d26_v2.json")


def test_multihop_set_shape() -> None:
    assert MULTIHOP.schema_version == 2
    assert MULTIHOP.name == "ptit_d26_multihop_v1"
    assert MULTIHOP.corpus["documents"] == [DOC_ID]
    answerable = [case for case in MULTIHOP.cases if case.answerable]
    assert len(answerable) >= 30
    assert {case.query_type for case in answerable} == {"multi_hop"}
    assert all(2 <= len(case.evidence) <= 3 for case in answerable)
    categories = {case.unanswerable_category for case in MULTIHOP.cases if not case.answerable}
    assert categories == {"near_miss"}


def test_global_set_shape() -> None:
    assert GLOBAL.schema_version == 2
    assert GLOBAL.name == "ptit_d26_global_v1"
    assert GLOBAL.corpus["documents"] == [DOC_ID]
    assert len(GLOBAL.cases) >= 20
    assert all(case.answerable and case.query_type == "global" for case in GLOBAL.cases)
    for case in GLOBAL.cases:
        assert len(case.evidence) >= 5, case.id
        assert len(case.required_claims) >= 5, case.id


@pytest.mark.parametrize("dataset", [MULTIHOP, GLOBAL], ids=lambda dataset: dataset.name)
def test_splits_and_unique_queries(dataset) -> None:
    splits = Counter(case.split for case in dataset.cases)
    assert set(splits) == {"dev", "test"}
    assert 0.25 <= splits["dev"] / len(dataset.cases) <= 0.4
    queries = Counter(normalize_text(case.query) for case in dataset.cases)
    assert [query for query, count in queries.items() if count > 1] == []


def test_no_query_repeats_an_existing_d26_set() -> None:
    seen = {normalize_text(case.query) for case in BASELINE.cases}
    focus = MULTIHOP.cases + GLOBAL.cases
    assert [case.id for case in focus if normalize_text(case.query) in seen] == []
    assert len({case.id for case in focus}) == len(focus)


ANSWERABLE = [case for case in MULTIHOP.cases + GLOBAL.cases if case.answerable]


@pytest.mark.parametrize("case", ANSWERABLE, ids=lambda case: case.id)
def test_evidence_is_doc_scoped_and_not_leaked_by_query(case) -> None:
    assert case.ground_truth
    assert all(group.doc_id == DOC_ID and group.terms for group in case.evidence)
    # Nếu mọi slot của một nhóm đều nằm trong câu hỏi thì context chỉ nhắc lại câu hỏi cũng "trúng".
    query = normalize_text(case.query)
    for group in case.evidence:
        assert not all(any(normalize_text(term) in query for term in slot) for slot in group.terms), group
