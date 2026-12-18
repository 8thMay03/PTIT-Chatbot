"""Câu hỏi liên quan sinh từ tập để bốc của lượt hỏi (.scratch/cau-hoi-lien-quan-tu-doan/spec.md)."""

from __future__ import annotations

import random

from app.generation.answer_control import generate_related_questions, pick_related_chunks
from app.retrieval.audience import MISMATCH


def _chunk(
    chunk_id: str,
    *,
    document_id: str = "d1",
    section_path: str | None = "Điều 1",
    legal_article: str | None = None,
    text: str | None = None,
    audience_match: str | None = None,
) -> dict:
    chunk = {
        "chunk_id": chunk_id,
        "document_id": document_id,
        "text": text if text is not None else f"Nội dung {chunk_id}",
    }
    if section_path is not None:
        chunk["section_path"] = section_path
    if legal_article is not None:
        chunk["legal_article"] = legal_article
    if audience_match is not None:
        chunk["audience_match"] = audience_match
    return chunk


def _picked_ids(pool: list[dict], count: int, seed: int = 0) -> list[str]:
    return [chunk["chunk_id"] for chunk in pick_related_chunks(pool, count, random.Random(seed))]


def test_pick_related_chunks_drops_mismatched_applicability() -> None:
    pool = [
        _chunk("mismatch", document_id="d1", audience_match=MISMATCH),
        _chunk("eligible", document_id="d2"),
    ]

    assert _picked_ids(pool, 2) == ["eligible"]


def test_pick_related_chunks_keeps_only_higher_ranked_chunk_of_same_article_section() -> None:
    pool = [
        _chunk("first", document_id="d1", section_path="Điều 1"),
        _chunk("second", document_id="d1", section_path="Điều 1"),
    ]

    assert _picked_ids(pool, 2) == ["first"]


def test_pick_related_chunks_keeps_same_article_number_from_different_documents() -> None:
    pool = [
        _chunk("doc-a", document_id="d1", section_path="Điều 1"),
        _chunk("doc-b", document_id="d2", section_path="Điều 1"),
    ]

    assert _picked_ids(pool, 2) == ["doc-a", "doc-b"]


def test_pick_related_chunks_uses_legal_article_when_section_path_is_missing() -> None:
    pool = [
        _chunk("first", document_id="d1", section_path=None, legal_article="Điều 1"),
        _chunk("second", document_id="d1", section_path=None, legal_article="Điều 1"),
        _chunk("other", document_id="d1", section_path=None, legal_article="Điều 2"),
    ]

    assert _picked_ids(pool, 3) == ["first", "other"]


def test_pick_related_chunks_drops_duplicate_text_after_normalization() -> None:
    pool = [
        _chunk("first", document_id="d1", section_path="Điều 1", text="  Học phí   thu theo tín chỉ "),
        _chunk("second", document_id="d2", section_path="Điều 9", text="học phí thu theo tín chỉ"),
    ]

    assert _picked_ids(pool, 2) == ["first"]


def test_pick_related_chunks_returns_everything_when_pool_is_smaller_than_count() -> None:
    pool = [_chunk("a", document_id="d1"), _chunk("b", document_id="d2")]

    assert _picked_ids(pool, 5) == ["a", "b"]


def test_pick_related_chunks_returns_empty_for_empty_pool() -> None:
    assert pick_related_chunks([], 3, random.Random(0)) == []


def test_pick_related_chunks_sorts_sampled_chunks_by_original_rank() -> None:
    pool = [
        _chunk("a", document_id="d1"),
        _chunk("b", document_id="d2"),
        _chunk("c", document_id="d3"),
    ]

    # seed 5 bốc "c" rồi "b"; kết quả phải trả theo hạng gốc "b", "c".
    assert _picked_ids(pool, 2, seed=5) == ["b", "c"]


class _FakeProvider:
    """LLM giả ghi lại messages; trả nguyên ``reply``."""

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[list[dict]] = []

    def is_configured(self) -> bool:
        return True

    def generate(self, messages, **kwargs) -> str:
        self.calls.append(messages)
        return self.reply


def test_generate_related_questions_numbers_chunks_and_keeps_question_order() -> None:
    provider = _FakeProvider('["Học phí đóng khi nào?", "Có miễn giảm không?", "Lịch thi ra sao?"]')
    chunks = [
        {"chunk_id": "c1", "text": "Đoạn một nói về học phí."},
        {"chunk_id": "c2", "text": "Đoạn hai nói về miễn giảm."},
        {"chunk_id": "c3", "text": "Đoạn ba nói về lịch thi."},
    ]

    questions = generate_related_questions("Học phí tính thế nào?", chunks, provider=provider)

    assert questions == ["Học phí đóng khi nào?", "Có miễn giảm không?", "Lịch thi ra sao?"]
    assert len(provider.calls) == 1
    system, user = provider.calls[0]
    assert "câu hỏi liên quan" in system["content"]
    assert "câu hỏi tiếp theo" not in system["content"]
    assert "JSON" in system["content"] and "3" in system["content"]
    assert "Học phí tính thế nào?" in user["content"]
    assert "[1] Đoạn một nói về học phí." in user["content"]
    assert "[2] Đoạn hai nói về miễn giảm." in user["content"]
    assert "[3] Đoạn ba nói về lịch thi." in user["content"]
    assert "Câu trả lời:" not in user["content"]


def test_generate_related_questions_without_chunks_does_not_call_llm() -> None:
    provider = _FakeProvider('["Không được gọi?"]')

    assert generate_related_questions("Học phí tính thế nào?", [], provider=provider) == []
    assert provider.calls == []
