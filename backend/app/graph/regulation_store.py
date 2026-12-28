"""Ghi đồ thị quy chế vào Neo4j từ kết quả trích đã lưu trong PostgreSQL.

    (:ThucThe {khoa, ten, loai})-[:BI_XU_LY_BANG|YEU_CAU|... {trich, chunk_id, doan_cha, ...}]->(:ThucThe)

Mỗi quan hệ trích được là một quan hệ trong đồ thị, giữ đoạn gốc và câu trích. Nút và quan hệ của đồ
thị chương trình đào tạo dùng nhãn khác nên hai đồ thị dựng lại không đụng nhau.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy.orm import Session

from app.graph.client import GraphClient
from app.graph.curriculum_store import chunk_hash
from app.graph.extraction import (
    ChunkRelations,
    ExtractionModel,
    ExtractionReport,
    extract,
    load_chunks,
    scope_document_ids,
)
from app.graph.regulation import ENTITY_LABELS, RELATION_TYPES, entity_key

ENTITY = "ThucThe"
RELATION_LABELS = {code: code.upper() for code in RELATION_TYPES}
# Dùng trong mẫu Cypher ``-[r:A|B]-``; lấy từ hằng số, không phải dữ liệu người dùng.
RELATION_PATTERN = "|".join(RELATION_LABELS.values())
SCHEMA = [
    f"CREATE CONSTRAINT thuc_the_khoa IF NOT EXISTS FOR (n:{ENTITY}) REQUIRE n.khoa IS UNIQUE",
    *(
        f"CREATE INDEX {code}_doan IF NOT EXISTS FOR ()-[r:{label}]-() ON (r.doan_cha)"
        for code, label in RELATION_LABELS.items()
    ),
]


@dataclass
class RegulationReport:
    documents: list[str] = field(default_factory=list)
    extraction: ExtractionReport = field(default_factory=ExtractionReport)
    relations: int = 0
    counts: dict[str, int] = field(default_factory=dict)


def build_rows(items: list[ChunkRelations]) -> dict[str, list[dict]]:
    """Dòng ghi vào Neo4j, nhóm theo loại quan hệ."""
    rows: dict[str, list[dict]] = {code: [] for code in RELATION_TYPES}
    for item in items:
        for relation in item.relations:
            head, tail = entity_key(relation.source), entity_key(relation.target)
            if head == tail:
                continue  # hai tên chỉ khác nhau ở từ dẫn, hoặc được bí danh gộp làm một
            rows[relation.relation].append(
                {
                    "dau": head,
                    "cuoi": tail,
                    "thuoc_tinh": {
                        "ten_dau": relation.source,
                        "loai_dau": relation.source_type,
                        "ten_cuoi": relation.target,
                        "loai_cuoi": relation.target_type,
                        "trich": relation.quote,
                        "chunk_id": item.chunk.id,
                        "chunk_hash": chunk_hash(item.chunk.text),
                        "doan_cha": item.chunk.parent,
                        "document_id": item.chunk.document_id,
                    },
                }
            )
    return rows


def write_document(client: GraphClient, document_id: str, items: list[ChunkRelations]) -> int:
    """Thay toàn bộ quan hệ của một tài liệu trong một giao dịch."""
    rows = build_rows(items)

    def work(tx: Any) -> None:
        _delete_document(tx, document_id)
        for code, batch in rows.items():
            tx.run(
                f"""
                UNWIND $rows AS row
                MERGE (a:{ENTITY} {{khoa: row.dau}})
                MERGE (b:{ENTITY} {{khoa: row.cuoi}})
                CREATE (a)-[r:{RELATION_LABELS[code]}]->(b) SET r = row.thuoc_tinh
                """,
                rows=batch,
            ).consume()
        _finish(tx)

    client.write(work)
    return sum(len(batch) for batch in rows.values())


def _delete_document(tx: Any, document_id: str) -> None:
    tx.run(f"MATCH (:{ENTITY})-[r:{RELATION_PATTERN}]->() WHERE r.document_id = $id DELETE r", id=document_id).consume()


def _finish(tx: Any) -> None:
    """Dọn thực thể mồ côi; tên và loại hiển thị là cách gọi gặp nhiều nhất để dựng lại ra cùng kết quả."""
    tx.run(f"MATCH (n:{ENTITY}) WHERE NOT (n)--() DELETE n").consume()
    for prop, name in (("ten", "ten"), ("loai", "loai")):
        tx.run(
            f"""
            MATCH (n:{ENTITY})-[r:{RELATION_PATTERN}]-()
            WITH n, CASE WHEN startNode(r) = n THEN r.{prop}_dau ELSE r.{prop}_cuoi END AS gia_tri, count(*) AS so_lan
            ORDER BY so_lan DESC, gia_tri
            WITH n, collect(gia_tri)[0] AS gia_tri SET n.{name} = gia_tri
            """
        ).consume()
    tx.run("MERGE (v:TrangThai {id: 'quy_che'}) SET v.phien_ban = coalesce(v.phien_ban, 0) + 1").consume()


def remove_documents(client: GraphClient, keep: Callable[[str], bool]) -> int:
    def work(tx: Any) -> int:
        rows = tx.run(f"MATCH (:{ENTITY})-[r:{RELATION_PATTERN}]->() RETURN DISTINCT r.document_id AS id").data()
        stale = [row["id"] for row in rows if not keep(row["id"])]
        for document_id in stale:
            _delete_document(tx, document_id)
        if stale:
            _finish(tx)
        return len(stale)

    return client.write(work)


def build(
    client: GraphClient,
    session_factory: Callable[[], Session],
    model: ExtractionModel,
    *,
    document_ids: list[str] | None = None,
    workers: int = 4,
    on_progress: Callable[[int, int], None] | None = None,
) -> RegulationReport:
    """Trích phần còn thiếu rồi dựng đồ thị. ``document_ids=None``: mọi tài liệu trong phạm vi.

    Trích xong hết mới ghi: một tài liệu trích dở không được thay bản đầy đủ đang có trong đồ thị.
    """
    client.schema(SCHEMA)
    with session_factory() as session:
        scope = scope_document_ids(session)
        targets = scope if document_ids is None else [item for item in document_ids if item in scope]
        chunks = load_chunks(session, targets)
    report = RegulationReport(documents=targets)
    report.extraction = extract(session_factory, model, chunks, workers=workers, on_progress=on_progress)
    failed = {chunk.document_id for chunk in chunks if chunk.id in report.extraction.errors}
    for document_id in targets:
        if document_id not in failed:
            items = [item for item in report.extraction.chunks if item.chunk.document_id == document_id]
            report.relations += write_document(client, document_id, items)
    if document_ids is None:
        remove_documents(client, lambda document_id: document_id in scope)
    else:
        remove_documents(client, lambda document_id: document_id in scope or document_id not in document_ids)
    report.counts = graph_counts(client)
    return report


def graph_counts(client: GraphClient) -> dict[str, int]:
    rows = client.write(
        lambda tx: tx.run(
            f"""
            CALL {{ MATCH (n:{ENTITY}) RETURN coalesce(n.loai, '?') AS loai, count(*) AS so
                   UNION ALL
                   MATCH (:{ENTITY})-[r:{RELATION_PATTERN}]->() RETURN type(r) AS loai, count(r) AS so }}
            RETURN loai, so
            """
        ).data()
    )
    return {ENTITY_LABELS.get(row["loai"], row["loai"]): row["so"] for row in rows}


def near_duplicates(items: list[ChunkRelations], threshold: float = 0.88) -> list[tuple[str, str, int, int, float]]:
    """Cặp tên thực thể gần giống nhau, để người duyệt quyết định có thêm vào tệp bí danh hay không.

    Tên chỉ khác nhau ở con số ("lần 1"/"lần 2", "2,50"/"3,20") là hai mức khác nhau nên không nêu ra.
    """
    counts: Counter[str] = Counter()
    for item in items:
        for relation in item.relations:
            counts[entity_key(relation.source)] += 1
            counts[entity_key(relation.target)] += 1
    names = sorted(counts)
    words = {name: set(name.split()) for name in names}
    pairs = []
    for index, first in enumerate(names):
        for second in names[index + 1 :]:
            if words[first] == words[second]:
                pairs.append((first, second, counts[first], counts[second], 1.0))
                continue
            difference = words[first] ^ words[second]
            if len(words[first] & words[second]) < 2 or any(any(c.isdigit() for c in word) for word in difference):
                continue
            ratio = SequenceMatcher(None, first, second, autojunk=False).ratio()
            if ratio >= threshold:
                pairs.append((first, second, counts[first], counts[second], round(ratio, 2)))
    return sorted(pairs, key=lambda pair: (-pair[4], -(pair[2] + pair[3]), pair[0]))
