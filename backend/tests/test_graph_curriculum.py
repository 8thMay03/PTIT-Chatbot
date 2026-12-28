"""Trích xuất chương trình đào tạo bằng luật và ghi vào Neo4j.

Phần ghi/đọc cần một Neo4j **riêng cho kiểm thử** (dữ liệu bị xóa): đặt ``NEO4J_TEST_URI`` và
``NEO4J_TEST_PASSWORD``; không có thì tự bỏ qua, không bao giờ dùng Neo4j của ứng dụng.
"""

from dataclasses import replace

from app.graph import curriculum_store
from app.graph.catalog import load_programmes
from app.graph.curriculum import (
    ELECTIVE,
    REQUIRED,
    SLOT,
    count_course_lines,
    parse_curriculum,
)
from app.graph.curriculum_store import (
    SourceChunk,
    SourceDocument,
    build_rows,
    chunk_hash,
)
from tests.graph_fixtures import MARKDOWN, SINGLE_BLOCK, make_source, neo4j_client  # noqa: F401
from tests.test_graph_catalog import SOURCES, needs_sources


def test_parser_reads_kind_credits_and_specialisation() -> None:
    parsed = parse_curriculum(MARKDOWN)

    assert parsed.specialisations == ["An ninh mạng", "Điều tra số"]
    assert [(c.specialisation, c.semester, c.name, c.credits, c.kind) for c in parsed.courses] == [
        ("An ninh mạng", 1, "Giải tích 1", 3.0, REQUIRED),
        ("An ninh mạng", 1, "Giáo dục quốc phòng", 7.5, REQUIRED),
        ("An ninh mạng", 2, "Toán rời rạc 2", 3.0, REQUIRED),
        ("An ninh mạng", 2, "Học phần tự chọn 1", 3.0, SLOT),
        ("An ninh mạng", 2, "Lập trình web", 3.0, ELECTIVE),
        ("Điều tra số", 1, "Giải tích 1", 3.0, REQUIRED),
        ("Điều tra số", 2, "Pháp chứng số", 2.0, REQUIRED),
    ]
    assert [text for _, text in parsed.unparsed] == ["- Nghiên cứu người chơi"]


def test_offsets_point_at_the_course_line() -> None:
    for line in parse_curriculum(MARKDOWN).courses:
        assert MARKDOWN[line.start : line.end].startswith(f"- {line.name}")


def test_single_block_is_the_programme_itself() -> None:
    parsed = parse_curriculum(SINGLE_BLOCK)

    assert parsed.specialisations == []
    assert {c.specialisation for c in parsed.courses} == {None}


def test_identical_semesters_are_mapped_to_their_own_chunk() -> None:
    """Hai học kỳ giống hệt nhau được bộ chia đoạn ghi cùng vị trí: phải phân biệt bằng mục."""
    text = "## Cấu trúc chương trình\n\n### A\n\n#### Học kỳ 5\n\n- Triết học (2 tín chỉ)\n\n#### Học kỳ 6\n\n- Triết học (2 tín chỉ)\n"
    start = text.index("- Triết học")
    chunks = [
        SourceChunk(f"c{n}", start, start + 24, "- Triết học (2 tín chỉ)", f"X > Cấu trúc chương trình > A > Học kỳ {n}")
        for n in (5, 6)
    ]

    rows, without_chunk = build_rows(SourceDocument("d", "f.md", text, chunks), parse_curriculum(text))

    assert [(r["thuoc_tinh"]["hoc_ky"], r["thuoc_tinh"]["chunk_id"]) for r in rows] == [(5, "c5"), (6, "c6")]
    assert without_chunk == []


def test_line_without_a_chunk_is_reported_not_written() -> None:
    source = make_source(MARKDOWN)
    source.chunks = [chunk for chunk in source.chunks if "Pháp chứng số" not in chunk.text]

    rows, without_chunk = build_rows(source, parse_curriculum(MARKDOWN))

    assert len(rows) == 6
    assert without_chunk == ["Pháp chứng số (học kỳ 2)"]


@needs_sources
def test_real_documents_match_independent_line_count() -> None:
    broken = {}
    for path in SOURCES:
        text = path.read_text(encoding="utf-8")
        difference = count_course_lines(text) - len(parse_curriculum(text).courses)
        if difference:
            broken[path.name] = difference
    # Nguồn của chương trình điện ảnh số có 7 học phần bị tách tên khỏi số tín chỉ.
    assert broken == {"ctdt_chuong-trinh-cong-nghe-cong-nghiep-van-hoa-dinh-huong-dien-anh-so.md": 7}


# ==========================================
# Ghi/đọc Neo4j thật
# ==========================================
def _programmes(count: int):
    return [p for p in load_programmes()][:count]


def _relations(client) -> list[dict]:
    return client.write(
        lambda tx: tx.run(
            "MATCH (p)-[r:CO_HOC_PHAN]->(h) RETURN p.id AS cha, h.ten AS ten, r.chunk_id AS doan, "
            "r.hoc_ky AS hoc_ky, r.loai AS loai, r.document_id AS tai_lieu ORDER BY cha, r.thu_tu"
        ).data()
    )


def test_write_is_idempotent_and_scoped_to_one_document(neo4j_client) -> None:  # noqa: F811
    first, second = _programmes(2)
    one = replace(make_source(MARKDOWN), document_id="d1", file_name=first.file_name)
    two = replace(make_source(SINGLE_BLOCK), document_id="d2", file_name=second.file_name)

    curriculum_store.write_document(neo4j_client, one, first)
    curriculum_store.write_document(neo4j_client, two, second)
    before = _relations(neo4j_client)
    curriculum_store.write_document(neo4j_client, one, first)

    assert _relations(neo4j_client) == before
    assert len([r for r in before if r["tai_lieu"] == "d1"]) == 7
    counts = curriculum_store.graph_counts(neo4j_client)
    # Giải tích 1 dùng chung hai chương trình là một nút.
    assert counts["HocPhan"] == len({r["ten"] for r in before if r["loai"] != SLOT})


def test_rechunk_replaces_relations_and_removes_orphans(neo4j_client) -> None:  # noqa: F811
    first, second = _programmes(2)
    curriculum_store.write_document(neo4j_client, make_source(MARKDOWN, "d1", first.file_name), first)
    curriculum_store.write_document(neo4j_client, make_source(SINGLE_BLOCK, "d2", second.file_name), second)

    changed = MARKDOWN.replace("- Pháp chứng số (2 tín chỉ)", "- Phân tích mã độc (3 tín chỉ)")
    source = make_source(changed, "d1", first.file_name, prefix="moi")
    curriculum_store.write_document(neo4j_client, source, first)

    rows = _relations(neo4j_client)
    assert all(r["doan"].startswith("moi") for r in rows if r["tai_lieu"] == "d1")
    names = {r["ten"] for r in rows}
    assert "Phân tích mã độc" in names and "Pháp chứng số" not in names
    # Phần của tài liệu khác còn nguyên.
    assert any(r["tai_lieu"] == "d2" and r["ten"] == "Giải tích 1" for r in rows)
    orphans = neo4j_client.write(
        lambda tx: tx.run("MATCH (h:HocPhan) WHERE NOT (h)<--() RETURN count(h) AS so").data()
    )
    assert orphans == [{"so": 0}]


def test_removed_document_leaves_shared_courses(neo4j_client) -> None:  # noqa: F811
    first, second = _programmes(2)
    curriculum_store.write_document(neo4j_client, make_source(MARKDOWN, "d1", first.file_name), first)
    curriculum_store.write_document(neo4j_client, make_source(SINGLE_BLOCK, "d2", second.file_name), second)

    assert curriculum_store.remove_documents(neo4j_client, lambda _id, owner: owner != "d1") == 1

    rows = _relations(neo4j_client)
    assert {r["tai_lieu"] for r in rows} == {"d2"}
    assert "Giải tích 1" in {r["ten"] for r in rows}


def test_chunk_hash_changes_with_content() -> None:
    assert chunk_hash("a") != chunk_hash("b")
