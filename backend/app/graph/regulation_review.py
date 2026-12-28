"""Chọn đoạn để trích thử, xuất bảng quan hệ cho người đọc duyệt và ước tính chi phí."""

from __future__ import annotations

import csv
import random
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from app.graph.extraction import (
    CHARS_PER_TOKEN,
    ChunkRelations,
    ExtractionReport,
    RegulationChunk,
    estimate_tokens,
)
from app.graph.regulation import ENTITY_LABELS, RELATION_TYPES

TRIAL_SIZE = 20
SAMPLE_SIZE = 100
# Các phần mà bảng trích thử phải trải đều.
TOPICS = {
    "kỷ luật": ("kỷ luật", "khiển trách", "cảnh cáo", "đình chỉ", "buộc thôi học"),
    "thi": ("thi kết thúc học phần", "phòng thi", "thi hộ", "phúc tra", "hoãn thi", "kỳ thi"),
    "học bổng": ("học bổng",),
    "rèn luyện": ("rèn luyện",),
    "thực tập": ("thực tập", "đồ án tốt nghiệp"),
    "thủ tục": ("thủ tục", "nộp đơn", "hồ sơ gồm", "làm đơn"),
}
_HEADERS = ["dung_sai", "ghi_chu", "loai_dau", "dau", "quan_he", "loai_cuoi", "cuoi", "cau_trich", "muc", "doan_goc", "chunk_id"]


def _flat(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def _holds(chunk: RegulationChunk, groups: Iterable[list[str]]) -> bool:
    text = _flat(chunk.text)
    return any(all(_flat(term) in text for term in terms) for terms in groups)


def select_trial_chunks(
    chunks: list[RegulationChunk],
    count: int = TRIAL_SIZE,
    *,
    preferred: Iterable[list[str]] = (),
    avoided: Iterable[list[str]] = (),
) -> list[tuple[str, RegulationChunk]]:
    """``(chủ đề, đoạn)``: lấy vòng tròn từng chủ đề, trong mỗi chủ đề ưu tiên đoạn ``preferred``.

    ``preferred``/``avoided`` là các nhóm cụm từ bằng chứng của câu đo ``dev``/``test``: lược đồ
    được chỉnh trên bảng này nên không được nhìn vào bằng chứng của ``test``.
    """
    preferred, avoided = list(preferred), list(avoided)
    usable: dict[str, RegulationChunk] = {}
    for chunk in chunks:
        if not _holds(chunk, avoided):
            usable.setdefault(_flat(chunk.text), chunk)  # sổ tay có đoạn bị lặp
    queues: dict[str, list[RegulationChunk]] = {}
    for topic, words in TOPICS.items():
        scored = []
        for chunk in usable.values():
            text = _flat(f"{chunk.section_path} {chunk.text}")
            hits = sum(text.count(word) for word in words)
            if hits:
                scored.append((not _holds(chunk, preferred), -hits, chunk.index, chunk))
        queues[topic] = [item[-1] for item in sorted(scored, key=lambda item: item[:3])]
    chosen: list[tuple[str, RegulationChunk]] = []
    taken: set[str] = set()
    while len(chosen) < count and any(queues.values()):
        for topic, queue in queues.items():
            while queue and queue[0].id in taken:
                queue.pop(0)
            if queue and len(chosen) < count:
                chunk = queue.pop(0)
                taken.add(chunk.id)
                chosen.append((topic, chunk))
    return chosen


def sample_relations(items: list[ChunkRelations], size: int = SAMPLE_SIZE, seed: int = 1) -> list[ChunkRelations]:
    """``size`` quan hệ ngẫu nhiên, mỗi phần tử mang đúng một quan hệ. Cùng ``seed`` cho cùng mẫu."""
    flat = [ChunkRelations(item.chunk, [relation], item.rejected) for item in items for relation in item.relations]
    return random.Random(seed).sample(flat, min(size, len(flat)))


def _cell(value: str) -> str:
    # Ô bắt đầu bằng các ký tự này bị Excel hiểu là công thức.
    return f"'{value}" if value[:1] in "=+-@" else value


def write_relations(path: Path, items: list[ChunkRelations]) -> int:
    """Bảng CSV mở được bằng Excel; hai cột đầu để trống cho người chấm."""
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(_HEADERS)
        for item in items:
            for relation in item.relations:
                row = [
                    ENTITY_LABELS[relation.source_type],
                    relation.source,
                    RELATION_TYPES[relation.relation].label,
                    ENTITY_LABELS[relation.target_type],
                    relation.target,
                    relation.quote,
                    item.chunk.section_path,
                    item.chunk.text,
                    item.chunk.id,
                ]
                writer.writerow(["", "", *(_cell(value) for value in row)])
                count += 1
    return count


@dataclass(frozen=True)
class CostEstimate:
    chunks: int
    input_tokens: int
    output_tokens: int

    def usd(self, price_in: float, price_out: float) -> float:
        """Giá tính theo USD cho một triệu token."""
        return (self.input_tokens * price_in + self.output_tokens * price_out) / 1_000_000


def estimate_cost(chunks: list[RegulationChunk], trial: ExtractionReport) -> CostEstimate:
    """Ước tính cho ``chunks``: đầu vào tính từ prompt thật, đầu ra suy từ số token mỗi đoạn trích thử."""
    unique = {(chunk.section_path, chunk.text): chunk for chunk in chunks}
    if trial.called:
        per_chunk = trial.output_tokens / trial.called
    else:
        per_chunk = 250 if not trial.chunks else 60 + 300 / CHARS_PER_TOKEN * trial.kept / len(trial.chunks)
    return CostEstimate(len(unique), sum(map(estimate_tokens, unique.values())), round(per_chunk * len(unique)))
