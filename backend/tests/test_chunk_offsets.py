import unicodedata

from app.ingestion.chunker import split_parent_child, split_text
from app.ingestion.offsets import chunk_match_text, locate_chunks, span_token_coverage


def _paragraph(seed: str, sentences: int = 6) -> str:
    return " ".join(
        f"Câu {i} của mục {seed} quy định nghĩa vụ {seed.lower()} số {i} đối với sinh viên chính quy."
        for i in range(sentences)
    )


def _assert_located(raw: str, chunk_texts: list[str], spans, *, min_coverage: float = 0.95) -> None:
    assert len(spans) == len(chunk_texts)
    for text, span in zip(chunk_texts, spans):
        assert span is not None, text[:80]
        start, end = span
        assert 0 <= start < end <= len(raw)
        assert span_token_coverage(raw, text, start, end) >= min_coverage, text[:80]


def test_heading_copied_into_chunk_is_not_part_of_span() -> None:
    raw = f"# Quy chế\n\n## Điều 1. Phạm vi\n\n{_paragraph('A')}\n\n## Điều 2. Đối tượng\n\n{_paragraph('B')}\n"
    chunks = split_text(raw, 2000, 0)

    spans = locate_chunks(raw, [chunk.text for chunk in chunks])

    _assert_located(raw, [chunk.text for chunk in chunks], spans)
    for chunk, (start, end) in zip(chunks, spans):
        assert raw[start:end] == chunk_match_text(chunk.text)
        assert not raw[start:end].startswith("#")


def test_spans_follow_document_order_for_parent_child_chunks() -> None:
    raw = "\n\n".join(f"## Điều {i}. Nội dung\n\n{_paragraph(f'M{i}', 12)}" for i in range(1, 6))
    chunks = split_parent_child(raw, parent_size=700, parent_overlap=150, child_size=300, child_overlap=60)

    spans = locate_chunks(raw, [chunk.text for chunk in chunks], lookback=150)

    _assert_located(raw, [chunk.text for chunk in chunks], spans)
    for previous, current in zip(spans, spans[1:]):
        assert current[0] >= previous[0] - 150


def _table(rows: int) -> str:
    header = "|TT|Tên môn học/học phần|Số TC|Học kỳ|\n|-|-|-|-|\n"
    body = "\n".join(f"|{i}|Học phần chuyên ngành số {i} về hệ thống|3|HK{i % 8 + 1}|" for i in range(1, rows + 1))
    return header + body


def test_table_continuation_span_starts_at_its_rows_not_the_repeated_header() -> None:
    raw = (
        "## NĂM HỌC THỨ NHẤT\n\n" + _table(30) + "\n\n## NĂM HỌC THỨ HAI\n\n" + _table(30).replace("chuyên ngành", "cơ sở")
    )
    chunks = split_text(raw, 600, 0)
    assert len(chunks) > 4

    spans = locate_chunks(raw, [chunk.text for chunk in chunks])

    _assert_located(raw, [chunk.text for chunk in chunks], spans)
    header_starts = 0
    for chunk, (start, _end) in zip(chunks, spans):
        body = chunk_match_text(chunk.text)
        if raw[start:].startswith("|TT|"):
            header_starts += 1
        else:
            # Mảnh sau bắt đầu ở hàng dữ liệu đầu tiên của nó, không phải hàng tiêu đề chép lại.
            assert raw[start:].startswith(body.split("\n")[2])
    # Chỉ mảnh đầu của mỗi bảng được bắt đầu tại hàng tiêu đề.
    assert header_starts == 2


def test_html_table_chunk_with_inserted_tbody_is_located() -> None:
    rows = "".join(
        f"<tr><td>{i}</td><td>Quy định về học bổng khuyến khích học tập loại {i}</td></tr>" for i in range(60)
    )
    raw = f"## Học bổng\n\n<table><tr><th>TT</th><th>Nội dung</th></tr>{rows}</table>\n\n## Khác\n\n{_paragraph('K')}"
    chunks = split_text(raw, 900, 0)
    assert any("<tbody>" in chunk.text for chunk in chunks) or len(chunks) > 2

    spans = locate_chunks(raw, [chunk.text for chunk in chunks])

    _assert_located(raw, [chunk.text for chunk in chunks], spans, min_coverage=0.9)


def test_toc_lines_rewritten_by_clean_text_are_located() -> None:
    raw = (
        "# MỤC LỤC\n\nLời nói đầu ........................ 3\nQuy chế đào tạo .................... 15\n"
        "Quy định công tác sinh viên ........ 42\n\n# Lời nói đầu\n\n" + _paragraph("L")
    )
    chunks = split_text(raw, 900, 0)
    assert any("(trang 15)" in chunk.text for chunk in chunks)

    spans = locate_chunks(raw, [chunk.text for chunk in chunks])

    _assert_located(raw, [chunk.text for chunk in chunks], spans)


def test_offsets_index_the_original_nfd_string() -> None:
    nfc = f"## Điều 1\n\n{_paragraph('Học phí')}\n\n## Điều 2\n\n{_paragraph('Khen thưởng')}"
    raw = unicodedata.normalize("NFD", nfc)
    assert len(raw) != len(nfc)
    chunks = split_text(nfc, 2000, 0)

    spans = locate_chunks(raw, [chunk.text for chunk in chunks])

    for chunk, (start, end) in zip(chunks, spans):
        assert unicodedata.normalize("NFC", raw[start:end]) == chunk_match_text(chunk.text)


def test_offsets_survive_characters_that_change_length_when_casefolded() -> None:
    raw = "Sinh viên nộp ﬁle đăng ký qua cổng thông tin. Straße und Maß gelten nicht hier. Hạn chót là ngày 15."
    chunk = "Straße und Maß gelten nicht hier. Hạn chót là ngày 15."

    (span,) = locate_chunks(raw, [chunk])

    assert raw[span[0] : span[1]] == chunk


def test_parent_overlap_allows_starting_before_previous_chunk() -> None:
    raw = _paragraph("Gối", 20)

    def word_start(position: int) -> int:
        return raw.index(" ", position) + 1

    first = raw[word_start(600) : word_start(1000) - 1]
    second = raw[word_start(480) : word_start(900) - 1]  # bắt đầu trước đoạn liền trước ~120 ký tự

    spans = locate_chunks(raw, [first, second], lookback=150)

    assert raw[spans[0][0] : spans[0][1]] == first.strip()
    assert raw[spans[1][0] : spans[1][1]] == second.strip()


def test_repeated_passages_do_not_pull_cursor_away() -> None:
    office = "- Văn phòng Khoa: Tầng 3-4, nhà A1, Cơ sở đào tạo Hà Đông; Điện thoại: 024.3854"
    sections = [f"## {name}\n\n{office}{i}\n\n{_paragraph(name, 3)}" for i, name in enumerate(["Khoa A", "Khoa B", "Khoa C"])]
    raw = "\n\n".join(sections)
    chunks = split_text(raw, 2000, 0)

    spans = locate_chunks(raw, [chunk.text for chunk in chunks])

    _assert_located(raw, [chunk.text for chunk in chunks], spans)
    assert [span[0] for span in spans] == sorted(span[0] for span in spans)
    for chunk, (start, end) in zip(chunks, spans):
        assert raw[start:end] == chunk_match_text(chunk.text)


def test_unlocatable_chunk_is_none_and_next_chunk_still_located() -> None:
    raw = f"## Điều 1\n\n{_paragraph('X')}\n\n## Điều 2\n\n{_paragraph('Y')}"
    good = split_text(raw, 2000, 0)
    missing = "Nội dung hoàn toàn không có trong tài liệu gốc về ký túc xá và bãi đỗ xe máy."

    spans = locate_chunks(raw, [good[0].text, missing, good[1].text])

    assert spans[0] is not None
    assert spans[1] is None
    assert raw[spans[2][0] : spans[2][1]] == chunk_match_text(good[1].text)


def test_chunk_without_words_is_located_verbatim() -> None:
    raw = "## TƯƠNG LAI\n\n★\n\n## Khác\n\nNội dung."

    (span,) = locate_chunks(raw, ["## TƯƠNG LAI\n\n★"])

    assert raw[span[0] : span[1]] == "★"


def test_empty_inputs() -> None:
    assert locate_chunks("", ["abc"]) == [None]
    assert locate_chunks("abc", []) == []
