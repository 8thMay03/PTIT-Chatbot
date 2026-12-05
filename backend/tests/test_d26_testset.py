"""Bất biến của bộ test case `ptit_d26_v2.json` (Sổ tay D26, schema v2) — không cần DB.

Việc kiểm bằng chứng trên chunk thật chạy bằng skill `eval-testcase-v2`
(`.claude/skills/eval-testcase-v2/scripts/corpus.py check`), vì cần index Postgres.
"""

from collections import Counter
from pathlib import Path

import pytest

from scripts.eval_dataset import QUERY_TYPES, load_cases, normalize_text

DATASET_PATH = Path(__file__).parent / "fixtures" / "ptit_d26_v2.json"
DOC_ID = "Sổ tay sinh viên D26 _1_.pdf"
DATASET = load_cases(DATASET_PATH)
CASES = DATASET.cases


def test_dataset_is_valid_v2_with_expected_size() -> None:
    assert DATASET.schema_version == 2
    assert DATASET.name == "ptit_d26_v2"
    assert DATASET.corpus["documents"] == [DOC_ID]
    assert 140 <= len(CASES) <= 200
    answerable = [case for case in CASES if case.answerable]
    assert 100 <= len(answerable) <= 130
    assert len(CASES) - len(answerable) >= 30


def test_covers_every_query_type_and_unanswerable_category() -> None:
    types = Counter(case.query_type for case in CASES if case.answerable)
    assert set(types) == set(QUERY_TYPES)
    assert types["multi_hop"] >= 8 and types["comparison"] >= 10 and types["conditional"] >= 10
    categories = Counter(case.unanswerable_category for case in CASES if not case.answerable)
    assert set(categories) == {"in_domain_missing", "near_miss", "out_of_domain"}


def test_every_case_has_split_and_dev_share_is_about_a_third() -> None:
    splits = Counter(case.split for case in CASES)
    assert set(splits) == {"dev", "test"}
    assert 0.25 <= splits["dev"] / len(CASES) <= 0.4


def test_queries_are_unique() -> None:
    queries = Counter(normalize_text(case.query) for case in CASES)
    assert [query for query, count in queries.items() if count > 1] == []


@pytest.mark.parametrize("case", [case for case in CASES if case.answerable], ids=lambda case: case.id)
def test_answerable_case_has_truth_and_doc_scoped_evidence(case) -> None:
    assert case.ground_truth
    if case.query_type == "global":
        assert not case.evidence and len(case.required_claims) >= 3
        return
    assert case.evidence
    assert all(group.doc_id == DOC_ID for group in case.evidence)
    assert all(group.terms for group in case.evidence)


@pytest.mark.parametrize("case", [case for case in CASES if case.answerable and case.evidence], ids=lambda case: case.id)
def test_no_group_is_satisfied_by_the_query_alone(case) -> None:
    # Nếu mọi slot của một nhóm đều nằm trong câu hỏi thì context chỉ nhắc lại câu hỏi cũng "trúng".
    query = normalize_text(case.query)
    for group in case.evidence:
        assert not all(any(normalize_text(term) in query for term in slot) for slot in group.terms), group
