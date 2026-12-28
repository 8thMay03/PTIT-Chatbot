"""Ghi đồ thị chương trình đào tạo vào Neo4j từ tài liệu và đoạn trong PostgreSQL.

    (:Nganh)-[:CO_CHUONG_TRINH]->(:ChuongTrinh)-[:CO_CHUYEN_NGANH]->(:ChuyenNganh)
    (:ChuongTrinh|ChuyenNganh)-[:CO_HOC_PHAN {hoc_ky, tin_chi, loai, chunk_id, ...}]->(:HocPhan|OTuChon)

Mỗi dòng học phần trong tài liệu là đúng một quan hệ ``CO_HOC_PHAN``. ``OTuChon`` là ô "Học phần tự
chọn 1": có tín chỉ nhưng không phải một học phần. Cập nhật theo từng tài liệu trong một giao dịch,
nên học phần dùng chung với chương trình khác không bị ảnh hưởng.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from app.db.models import Chunk, Document
from app.graph.catalog import Programme, course_key, load_programmes
from app.graph.client import GraphClient
from app.graph.curriculum import (
    SLOT,
    CourseLine,
    CurriculumParse,
    clean_specialisation,
    count_course_lines,
    parse_curriculum,
)
from app.graph.names import clean_course_name, name_key
from app.retrieval.validity import INACTIVE_DOCUMENT_STATUSES

SCHEMA = [
    "CREATE CONSTRAINT nganh_khoa IF NOT EXISTS FOR (n:Nganh) REQUIRE n.khoa IS UNIQUE",
    "CREATE CONSTRAINT chuong_trinh_id IF NOT EXISTS FOR (n:ChuongTrinh) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT chuyen_nganh_id IF NOT EXISTS FOR (n:ChuyenNganh) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT hoc_phan_khoa IF NOT EXISTS FOR (n:HocPhan) REQUIRE n.khoa IS UNIQUE",
    "CREATE CONSTRAINT o_tu_chon_khoa IF NOT EXISTS FOR (n:OTuChon) REQUIRE n.khoa IS UNIQUE",
    "CREATE INDEX co_hoc_phan_tai_lieu IF NOT EXISTS FOR ()-[r:CO_HOC_PHAN]-() ON (r.document_id)",
]


def chunk_hash(text: str) -> str:
    """Dấu vân tay nội dung đoạn: id đoạn có thể được dùng lại cho nội dung khác sau khi chia lại."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class SourceChunk:
    id: str
    start: int
    end: int
    text: str
    section_path: str


@dataclass
class SourceDocument:
    """Tài liệu chương trình đào tạo đã nạp, kèm các đoạn có vị trí trong văn bản."""

    document_id: str
    file_name: str
    text: str
    chunks: list[SourceChunk]


@dataclass
class DocumentReport:
    programme: str
    file_name: str
    source_lines: int = 0
    relations: int = 0
    unparsed: list[tuple[int, str]] = field(default_factory=list)
    without_chunk: list[str] = field(default_factory=list)


@dataclass
class RebuildReport:
    documents: list[DocumentReport] = field(default_factory=list)
    # Có trong bảng chương trình nhưng không có tài liệu dùng được trong kho.
    missing: list[str] = field(default_factory=list)
    # Có cấu trúc chương trình nhưng chưa khai báo trong bảng.
    unknown: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)


def load_sources(session: Session, document_ids: list[str] | None = None) -> tuple[list[SourceDocument], list[str]]:
    """Tài liệu chương trình còn hiệu lực có trong bảng, và tên tệp có cấu trúc nhưng ngoài bảng."""
    known = {programme.file_name for programme in load_programmes()}
    query = (
        select(Document)
        .options(undefer(Document.parsed_text))
        .where(Document.status.not_in(INACTIVE_DOCUMENT_STATUSES))
        .where(Document.parsed_text.contains("## Cấu trúc chương trình"))
        .order_by(Document.created_at, Document.id)
    )
    if document_ids is not None:
        query = query.where(Document.id.in_(document_ids))
    sources: dict[str, SourceDocument] = {}
    unknown: list[str] = []
    for document in session.scalars(query):
        name = document.file_name or document.source_path.rsplit("/", 1)[-1]
        if name not in known:
            unknown.append(name)
            continue
        rows = session.execute(
            select(Chunk.id, Chunk.start_offset, Chunk.end_offset, Chunk.text, Chunk.chunk_metadata)
            .where(Chunk.document_id == document.id)
            .where(Chunk.chunk_strategy == "legal")
        ).all()
        # Cùng tên ở hai nhóm: bản tải lên sau được dùng.
        chunks = [
            SourceChunk(row[0], row[1] or 0, row[2] or 0, row[3], (row[4] or {}).get("section_path") or "")
            for row in rows
        ]
        sources[name] = SourceDocument(document.id, name, document.parsed_text or "", chunks)
    return list(sources.values()), unknown


def find_chunk(chunks: list[SourceChunk], line: CourseLine) -> SourceChunk | None:
    """Đoạn chứa dòng học phần: đúng mục học kỳ và chuyên ngành, rồi mới xét vị trí.

    Vị trí một mình chưa đủ: hai học kỳ có nội dung giống hệt nhau được bộ chia đoạn ghi cùng vị trí.
    """

    def in_section(chunk: SourceChunk) -> bool:
        parts = [part.strip() for part in chunk.section_path.split(" > ")]
        if parts[-1].casefold() != f"học kỳ {line.semester}":
            return False
        return line.specialisation is None or (
            len(parts) > 1 and clean_specialisation(parts[-2]) == line.specialisation
        )

    def covers(chunk: SourceChunk) -> bool:
        return chunk.start <= line.start and line.end <= chunk.end

    holding = [chunk for chunk in chunks if line.name in " ".join(chunk.text.split())]
    candidates = [chunk for chunk in holding if in_section(chunk)] or [chunk for chunk in holding if covers(chunk)]
    if not candidates:
        return None
    return min(candidates, key=lambda chunk: (not covers(chunk), len(chunk.text), chunk.id))


def build_rows(source: SourceDocument, parsed: CurriculumParse) -> tuple[list[dict], list[str]]:
    """Dòng ghi vào Neo4j, và các dòng không tìm được đoạn gốc (không ghi vì không trích dẫn được)."""
    rows: list[dict] = []
    without_chunk: list[str] = []
    for line in parsed.courses:
        chunk = find_chunk(source.chunks, line)
        if chunk is None:
            without_chunk.append(f"{line.name} (học kỳ {line.semester})")
            continue
        slot = line.kind == SLOT
        rows.append(
            {
                "cha": _specialisation_id(source.file_name, line.specialisation) if line.specialisation else None,
                "khoa": f"{source.file_name}::{name_key(line.name)}" if slot else course_key(line.name),
                "o_tu_chon": slot,
                "thuoc_tinh": {
                    "thu_tu": line.order,
                    "hoc_ky": line.semester,
                    "tin_chi": line.credits,
                    "loai": line.kind,
                    "ten_goc": line.name,
                    "ten": line.name if slot else clean_course_name(line.name),
                    "chunk_id": chunk.id,
                    "chunk_hash": chunk_hash(chunk.text),
                    "document_id": source.document_id,
                },
            }
        )
    return rows, without_chunk


def _specialisation_id(file_name: str, name: str) -> str:
    return f"{file_name}::{name_key(name)}"


def write_document(client: GraphClient, source: SourceDocument, programme: Programme) -> DocumentReport:
    parsed = parse_curriculum(source.text)
    rows, without_chunk = build_rows(source, parsed)
    specialisations = [
        {"id": _specialisation_id(source.file_name, name), "ten": name, "thu_tu": index}
        for index, name in enumerate(parsed.specialisations)
    ]

    def work(tx: Any) -> None:
        _delete_programme_content(tx, programme.file_name)
        tx.run(
            """
            MERGE (n:Nganh {khoa: $khoa}) SET n.ten = $nganh
            FOREACH (_ IN CASE WHEN $ma IS NULL THEN [] ELSE [1] END | SET n.ma = $ma)
            MERGE (c:ChuongTrinh {id: $id})
            SET c.ten = $ten, c.he = $he, c.khoa_tu = $khoa_tu, c.khoa_den = $khoa_den, c.document_id = $document_id
            WITH n, c
            OPTIONAL MATCH (c)<-[old:CO_CHUONG_TRINH]-(other:Nganh) WHERE other <> n
            DELETE old
            MERGE (n)-[:CO_CHUONG_TRINH]->(c)
            """,
            khoa=programme.major_key,
            nganh=programme.major,
            ma=programme.major_code,
            id=programme.file_name,
            ten=programme.name,
            he=programme.system,
            khoa_tu=programme.cohort_from,
            khoa_den=programme.cohort_to,
            document_id=source.document_id,
        ).consume()
        tx.run(
            """
            MATCH (c:ChuongTrinh {id: $id})
            UNWIND $rows AS row
            CREATE (c)-[:CO_CHUYEN_NGANH]->(:ChuyenNganh {id: row.id, ten: row.ten, thu_tu: row.thu_tu})
            """,
            id=programme.file_name,
            rows=specialisations,
        ).consume()
        for slot, label in ((False, "HocPhan"), (True, "OTuChon")):
            for nested, parent in ((False, "ChuongTrinh"), (True, "ChuyenNganh")):
                batch = [r for r in rows if r["o_tu_chon"] is slot and (r["cha"] is not None) is nested]
                # Nhãn lấy từ hằng số ở trên, không phải dữ liệu người dùng.
                tx.run(
                    f"""
                    UNWIND $rows AS row
                    MATCH (p:{parent} {{id: coalesce(row.cha, $id)}})
                    MERGE (h:{label} {{khoa: row.khoa}})
                    CREATE (p)-[r:CO_HOC_PHAN]->(h) SET r = row.thuoc_tinh
                    """,
                    rows=batch,
                    id=programme.file_name,
                ).consume()
        _finish(tx)

    client.write(work)
    return DocumentReport(
        programme=programme.name,
        file_name=programme.file_name,
        source_lines=count_course_lines(source.text),
        relations=len(rows),
        unparsed=parsed.unparsed,
        without_chunk=without_chunk,
    )


def _delete_programme_content(tx: Any, programme_id: str) -> None:
    tx.run("MATCH (c:ChuongTrinh {id: $id})-[r:CO_HOC_PHAN]->() DELETE r", id=programme_id).consume()
    tx.run(
        "MATCH (:ChuongTrinh {id: $id})-[:CO_CHUYEN_NGANH]->(s:ChuyenNganh) DETACH DELETE s", id=programme_id
    ).consume()


def _finish(tx: Any) -> None:
    """Dọn nút mồ côi, chọn tên hiển thị ổn định và tăng phiên bản đồ thị."""
    tx.run("MATCH (h) WHERE (h:HocPhan OR h:OTuChon) AND NOT (h)<-[:CO_HOC_PHAN]-() DELETE h").consume()
    tx.run("MATCH (n:Nganh) WHERE NOT (n)-[:CO_CHUONG_TRINH]->() DELETE n").consume()
    # Tên hiển thị = cách viết gặp nhiều nhất, để cập nhật từng tài liệu hay dựng lại đều ra một tên.
    tx.run(
        """
        MATCH (h)<-[r:CO_HOC_PHAN]-() WHERE h:HocPhan OR h:OTuChon
        WITH h, r.ten AS ten, count(*) AS so_lan ORDER BY so_lan DESC, ten
        WITH h, collect(ten)[0] AS ten SET h.ten = ten
        """
    ).consume()
    tx.run(
        "MERGE (v:TrangThai {id: 'chuong_trinh'}) SET v.phien_ban = coalesce(v.phien_ban, 0) + 1"
    ).consume()


def remove_documents(client: GraphClient, keep: Callable[[str, str | None], bool]) -> int:
    """Xóa chương trình mà ``keep(id, document_id)`` trả False. Trả số chương trình đã xóa."""

    def work(tx: Any) -> int:
        rows = tx.run("MATCH (c:ChuongTrinh) RETURN c.id AS id, c.document_id AS document_id").data()
        stale = [row["id"] for row in rows if not keep(row["id"], row["document_id"])]
        for programme_id in stale:
            _delete_programme_content(tx, programme_id)
            tx.run("MATCH (c:ChuongTrinh {id: $id}) DETACH DELETE c", id=programme_id).consume()
        if stale:
            _finish(tx)
        return len(stale)

    return client.write(work)


def sync_document(client: GraphClient, session: Session, document_id: str) -> DocumentReport | None:
    """Cập nhật phần của một tài liệu. None: tài liệu không còn là chương trình đào tạo dùng được."""
    client.schema(SCHEMA)
    sources, _ = load_sources(session, [document_id])
    if not sources:
        remove_documents(client, lambda _id, owner: owner != document_id)
        return None
    programmes = {programme.file_name: programme for programme in load_programmes()}
    return write_document(client, sources[0], programmes[sources[0].file_name])


def rebuild(client: GraphClient, session: Session, on_progress: Callable[[int, int], None] | None = None) -> RebuildReport:
    """Dựng lại toàn bộ đồ thị chương trình đào tạo; chạy lại cho cùng kết quả."""
    client.schema(SCHEMA)
    sources, unknown = load_sources(session)
    programmes = {programme.file_name: programme for programme in load_programmes()}
    present = {source.file_name for source in sources}
    remove_documents(client, lambda programme_id, _owner: programme_id in present)
    report = RebuildReport(
        missing=[f"{p.name} ({p.file_name})" for p in programmes.values() if p.file_name not in present],
        unknown=unknown,
    )
    for index, source in enumerate(sources, start=1):
        report.documents.append(write_document(client, source, programmes[source.file_name]))
        if on_progress is not None:
            on_progress(index, len(sources))
    report.counts = graph_counts(client)
    return report


def graph_counts(client: GraphClient) -> dict[str, int]:
    rows = client.write(
        lambda tx: tx.run(
            """
            CALL { MATCH (n) WHERE n:Nganh OR n:ChuongTrinh OR n:ChuyenNganh OR n:HocPhan OR n:OTuChon
                   RETURN labels(n)[0] AS loai, count(*) AS so
                   UNION ALL
                   MATCH ()-[r:CO_HOC_PHAN]->() RETURN 'CO_HOC_PHAN' AS loai, count(r) AS so }
            RETURN loai, so
            """
        ).data()
    )
    return dict(Counter({row["loai"]: row["so"] for row in rows}))
