"""Test cho script kiểm tra chunk RAG-06 (mã lỗi gắn với AC-01…AC-04)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import settings
from scripts.check_chunks import (
    ChunkView,
    TableDocGroup,
    check_chunks,
    check_mid_word_start,
    check_noise_chunk,
    check_parent_spans_articles,
    check_search_text,
    check_short_chunk,
    check_table_documents,
    views_from_data,
)


def _view(**overrides) -> ChunkView:
    defaults = dict(
        ref="doc::parent-0::child-0",
        document_title="Sổ tay D26",
        text="##### Điều 33. Cảnh báo kết quả học tập\n\nSinh viên bị cảnh báo khi chưa đạt điều kiện.",
        search_text="Sổ tay D26 > Quy chế > Điều 33. Cảnh báo kết quả học tập\nSinh viên bị cảnh báo khi chưa đạt điều kiện.",
        section_path="Quy chế > Điều 33. Cảnh báo kết quả học tập",
        parent_ref="doc::parent-0",
        parent_text="##### Điều 33. Cảnh báo kết quả học tập\n\nSinh viên bị cảnh báo khi chưa đạt điều kiện.",
    )
    defaults.update(overrides)
    return ChunkView(**defaults)


def test_clean_view_produces_no_findings() -> None:
    assert check_chunks([_view()]) == []


def test_parent_with_two_article_headings_is_flagged() -> None:
    finding = check_parent_spans_articles(
        "doc::parent-0",
        "##### Điều 1. Học phí\n\nNội dung.\n\n##### Điều 2. BHYT\n\nNội dung khác.",
    )

    assert finding is not None
    assert finding.code == "parent_spans_articles"


def test_chunk_starting_with_lowercase_is_flagged() -> None:
    assert check_mid_word_start("c", "ụng ......40") is not None
    assert check_mid_word_start("c", "Sinh viên nộp hồ sơ.") is None


def test_short_chunk_allowed_when_parent_body_is_short() -> None:
    text = "##### Điều 4. Tham chiếu\n\nTheo quy định của Học viện."

    assert check_short_chunk("c", text, text, min_chars=120) is None


def test_short_chunk_in_long_parent_is_flagged() -> None:
    parent = "##### Điều 33. Cảnh báo\n\n" + "Nội dung rất dài. " * 60

    finding = check_short_chunk("c", "chunk ngắn", parent, min_chars=120)

    assert finding is not None
    assert finding.code == "chunk_too_short"


def test_noise_patterns_are_flagged() -> None:
    for text in (
        "# MỤC LỤC\n\nHọc phí .............. 12",
        "CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM",
        "TRƯỞNG PHÒNG\n\n(đã ký)\n\nNguyễn Chí Thành",
        "- 3 -",
    ):
        assert check_noise_chunk("c", text) is not None, text

    assert check_noise_chunk("c", "Sinh viên nộp học phí đúng hạn.") is None


def test_search_text_missing_document_title_is_flagged() -> None:
    finding = check_search_text(
        "c",
        search_text="Quy chế > Điều 33\nnội dung",
        document_title="Sổ tay D26",
        section_path="Quy chế > Điều 33",
    )

    assert finding is not None
    assert finding.code == "search_text_missing_context"


# ---------------------------------------------------------------------------
# S-06: mã lỗi bảng (table_row_*, table_chunk_missing_header)
# ---------------------------------------------------------------------------


_CLEAN_TABLE = "## T\n\n| A | B |\n| --- | --- |\n| 1 | x |\n| 2 | y |"


def test_table_missing_row_is_flagged() -> None:
    group = TableDocGroup(ref="doc1", cleaned_text=_CLEAN_TABLE, children=[("c0", "không có bảng")])

    findings = check_table_documents([group])

    assert any(finding.code == "table_row_missing" for finding in findings)
    assert all(finding.is_error for finding in findings)


def test_table_broken_row_is_flagged() -> None:
    group = TableDocGroup(
        ref="doc1",
        cleaned_text=_CLEAN_TABLE,
        children=[("c0", "## T\n\n| A |\n| 1 | x")],
    )

    findings = check_table_documents([group])

    assert any(finding.code == "table_row_broken" for finding in findings)


def test_table_chunk_missing_header_is_flagged() -> None:
    group = TableDocGroup(
        ref="doc1",
        cleaned_text=_CLEAN_TABLE,
        children=[("c0", "| 1 | x |\n| 2 | y |")],
    )

    findings = check_table_documents([group])

    assert [finding.code for finding in findings] == ["table_chunk_missing_header"]


def test_table_clean_chunks_produce_no_findings() -> None:
    children = [
        ("c0", "## T\n\n| A | B |\n| --- | --- |\n| 1 | x |"),
        ("c1", "## T\n\n| A | B |\n| --- | --- |\n| 2 | y |"),
    ]
    group = TableDocGroup(ref="doc1", cleaned_text=_CLEAN_TABLE, children=children)

    assert check_table_documents([group]) == []


def test_views_from_data_groups_table_children_by_document(tmp_path: Path) -> None:
    source = tmp_path / "bang-diem.md"
    source.write_text(
        "## Điểm\n\n| Môn | Điểm |\n| --- | --- |\n| Toán | 9 |\n| Lý | 8 |\n",
        encoding="utf-8",
    )

    _views, stats, groups = views_from_data(tmp_path)

    assert stats["documents"] == 1
    assert len(groups) == 1
    assert groups[0].children
    assert check_table_documents(groups) == []


def test_views_from_data_dry_run_builds_clean_views(tmp_path: Path) -> None:
    source = tmp_path / "huong-dan-bhyt.md"
    source.write_text(
        "# Quy trình BHYT\n\n"
        "Sinh viên khai báo thông tin bảo hiểm y tế bắt buộc trong tháng đầu khóa học "
        "thông qua hệ thống một cửa của Học viện.",
        encoding="utf-8",
    )

    views, stats, groups = views_from_data(tmp_path)

    assert stats["documents"] == 1
    assert stats["chunks"] == len(views) == 1
    assert views[0].search_text.startswith("huong-dan-bhyt > Quy trình BHYT\n")
    assert check_chunks(views) == []
    assert check_table_documents(groups) == []


# ---------------------------------------------------------------------------
# Kiểm tra đầu đoạn trên thân đoạn (bỏ dòng tiêu đề chép kèm)
# ---------------------------------------------------------------------------


def test_lowercase_body_after_heading_is_flagged() -> None:
    finding = check_mid_word_start(
        "c",
        "#### Học kỳ 4\n\nkiện tốt nghiệp phải hoàn thành trước ngày 30 tháng 6.",
    )

    assert finding is not None
    assert finding.code == "chunk_starts_mid_word"


def test_truncated_parenthesis_body_is_flagged() -> None:
    for body in (
        "3) (3 tín chỉ) - Hình họa (Tổ hợp tự chọn 3) (3 tín chỉ)",
        ") và nộp hồ sơ trước hạn quy định của Học viện.",
        "] được áp dụng cho mọi sinh viên.",
        ", đạt chuẩn ngoại ngữ trước khi xét tốt nghiệp.",
    ):
        finding = check_mid_word_start("c", f"#### Học kỳ 4\n\n{body}")

        assert finding is not None, body
        assert finding.code == "chunk_starts_mid_word"


def test_uppercase_vietnamese_body_is_not_flagged() -> None:
    for body in (
        "Điều kiện xét tốt nghiệp do Học viện quy định.",
        "Đề nghị sinh viên nộp hồ sơ đúng hạn.",
        "Đối với sinh viên khóa 2026, học phí nộp theo học kỳ.",
        "Ứng viên nộp hồ sơ trực tuyến.",
        "Ăn ở tại ký túc xá theo quy định.",
        "Ơn nghĩa của thầy cô luôn được ghi nhớ.",
        "Ưu tiên sinh viên có hoàn cảnh khó khăn.",
    ):
        assert check_mid_word_start("c", f"#### Học kỳ 4\n\n{body}") is None, body


def test_valid_point_and_roman_starts_are_not_flagged() -> None:
    for body in (
        "a) Thời gian đăng ký học phần bắt đầu từ tuần 1.",
        "đ) Trách nhiệm của sinh viên trong học kỳ.",
        "ii – Phát huy truyền thống của Học viện.",
        "https://daotao.ptit.edu.vn/huong-dan",
    ):
        assert check_mid_word_start("c", f"#### Học kỳ 4\n\n{body}") is None, body


def test_lowercase_line_that_already_starts_a_parent_line_is_not_flagged() -> None:
    parent = "#### Học kỳ 4\n\ncác học phần tự chọn được chia theo tổ hợp\nvà sinh viên chọn một tổ hợp."
    text = "#### Học kỳ 4\n\nvà sinh viên chọn một tổ hợp."

    assert check_mid_word_start("c", text, parent) is None


def test_lowercase_continuation_inside_a_sentence_is_flagged() -> None:
    parent = "#### Học kỳ 4\n\nSinh viên hoàn thành các học phần kiện tốt nghiệp đúng hạn."
    text = "#### Học kỳ 4\n\nkiện tốt nghiệp đúng hạn."

    finding = check_mid_word_start("c", text, parent)

    assert finding is not None
    assert finding.code == "chunk_starts_mid_word"


def test_truncated_label_without_open_paren_is_flagged() -> None:
    # Không có "(" nào: ")" phải được coi là đứng trước mọi "(" (tức là mảnh cụt).
    for body in (
        "3) - Hình họa (Tổ hợp tự chọn 3) (3 tín chỉ)",
        "Tổ hợp 3) - Thiết kế hình động 3D",
    ):
        finding = check_mid_word_start("c", f"#### Học kỳ 4\n\n{body}")

        assert finding is not None, body
        assert finding.code == "chunk_starts_mid_word"


def test_truncated_label_with_spaces_before_paren_is_flagged() -> None:
    for body in (
        "Tổ hợp 3) - Thiết kế hình động 3D (3 tín chỉ)",
        "chọn 1) và chọn 2)",
        "English Certificate)",
    ):
        finding = check_mid_word_start("c", f"#### Học kỳ 4\n\n{body}")

        assert finding is not None, body
        assert finding.code == "chunk_starts_mid_word"


def test_truncated_label_that_is_a_real_point_label_is_not_flagged() -> None:
    # Nhãn Điểm hợp lệ, kể cả khi đứng sau một nhãn số thứ tự, không phải mảnh cụt.
    for body in (
        "a) Thời gian đăng ký học phần bắt đầu từ tuần 1.",
        "đ) Trách nhiệm của sinh viên trong học kỳ.",
        "22. iii) Chỗ ở: Miễn 100% phí lưu trú tại ký túc xá.",
        "9. đ) Số tiền học lại, học cải thiện được quy định riêng.",
        "- b) Hộ cận nghèo theo chuẩn quy định của Chính phủ.",
        "+) Đối với các thí sinh đã có tài khoản đăng ký.",
    ):
        assert check_mid_word_start("c", f"#### Học kỳ 4\n\n{body}") is None, body


def test_lowercase_after_semicolon_in_parent_is_not_flagged() -> None:
    parent = (
        "#### Điều 5. Quyền của sinh viên\n\n"
        "Sinh viên được góp ý kiến và giám sát hoạt động giáo dục; "
        "đề đạt nguyện vọng lên Thủ trưởng cơ sở giáo dục."
    )
    text = (
        "#### Điều 5. Quyền của sinh viên\n\n"
        "đề đạt nguyện vọng lên Thủ trưởng cơ sở giáo dục."
    )

    assert check_mid_word_start("c", text, parent) is None


def test_lowercase_after_semicolon_inside_parenthesis_is_flagged() -> None:
    parent = (
        "#### Điều 5. Quyền của sinh viên\n\n"
        "Sinh viên được hưởng chế độ (học bổng; miễn giảm học phí) theo quy định."
    )
    text = "#### Điều 5. Quyền của sinh viên\n\nmiễn giảm học phí) theo quy định."

    finding = check_mid_word_start("c", text, parent)

    assert finding is not None
    assert finding.code == "chunk_starts_mid_word"


def test_lowercase_after_period_or_dash_in_parent_is_flagged() -> None:
    # Các miễn trừ cũ (sau ".", "!", "?", ":", "-", "*", "+") đã bị bỏ.
    for parent in (
        "#### Mục\n\nSinh viên nộp hồ sơ. và nhận kết quả sau ba ngày.",
        "#### Mục\n\nSinh viên nộp hồ sơ - và nhận kết quả sau ba ngày.",
        "#### Mục\n\nSinh viên nộp hồ sơ: và nhận kết quả sau ba ngày.",
    ):
        finding = check_mid_word_start("c", "#### Mục\n\nvà nhận kết quả sau ba ngày.", parent)

        assert finding is not None, parent
        assert finding.code == "chunk_starts_mid_word"


def test_child_starting_its_parent_checks_the_extracted_document() -> None:
    # Mảnh cắt dở rơi đúng chỗ nối giữa hai parent của cùng section: nó là dòng đầu
    # của parent sau nên kiểm tra bên trong parent sau không phát hiện được. Phải đối
    # chiếu với văn bản trích xuất của cả tài liệu.
    document_text = (
        "#### Điều 5. Quyền của sinh viên\n\n"
        "Sinh viên được góp ý kiến và giám sát hoạt động giáo dục và các điều kiện đảm bảo chất lượng "
        "giáo dục; trực tiếp hoặc thông qua đại diện hợp pháp kiến nghị các giải pháp."
    )
    parent = (
        "#### Điều 5. Quyền của sinh viên\n\n"
        "giáo dục; trực tiếp hoặc thông qua đại diện hợp pháp kiến nghị các giải pháp."
    )
    text = parent

    finding = check_mid_word_start("c", text, parent, document_text)

    assert finding is not None
    assert finding.code == "chunk_starts_mid_word"


def test_child_starting_its_parent_at_a_real_line_start_is_not_flagged() -> None:
    document_text = (
        "#### Điều 5. Quyền của sinh viên\n\nSinh viên được góp ý kiến.\n"
        "đề đạt nguyện vọng lên Thủ trưởng."
    )
    parent = "#### Điều 5. Quyền của sinh viên\n\nđề đạt nguyện vọng lên Thủ trưởng."

    assert check_mid_word_start("c", parent, parent, document_text) is None


def test_first_parent_of_a_section_is_not_flagged_for_lowercase_start() -> None:
    parent = "#### Chuẩn đầu ra\n\ncó thể sử dụng các định nghĩa, khái niệm cơ bản làm nền tảng."

    assert check_mid_word_start("c", parent, parent) is None


def test_check_chunks_passes_the_extracted_document_text() -> None:
    document_text = (
        "#### Điều 5. Quyền\n\nSinh viên được góp ý kiến và giám sát hoạt động giáo dục "
        "và các điều kiện đảm bảo chất lượng giáo dục; trực tiếp hoặc thông qua đại diện kiến nghị."
    )
    view = _view(
        ref="doc::parent-1::child-0",
        parent_ref="doc::parent-1",
        section_path="Quy chế > Điều 5. Quyền",
        text="#### Điều 5. Quyền\n\ngiáo dục; trực tiếp hoặc thông qua đại diện kiến nghị.",
        parent_text="#### Điều 5. Quyền\n\ngiáo dục; trực tiếp hoặc thông qua đại diện kiến nghị.",
        search_text="Sổ tay D26 > Quy chế > Điều 5. Quyền\ngiáo dục; trực tiếp.",
        document_text=document_text,
    )

    codes = [finding.code for finding in check_chunks([view])]

    assert "chunk_starts_mid_word" in codes


def test_without_document_text_the_own_parent_still_counts() -> None:
    """Hồi quy 4a: thiếu ``document_text`` thì kiểm tra cả parent của chính đoạn."""
    previous_parent = "#### Điều 5\n\nSinh viên có quyền học tập và nghiên cứu."
    own_parent = "#### Điều 5\n\ncó khả năng giao tiếp tốt.\nCác nội dung khác."
    child = "#### Điều 5\n\ncó khả năng giao tiếp tốt."

    first = _view(
        ref="doc::parent-0::child-0",
        parent_ref="doc::parent-0",
        section_path="Quy chế > Điều 5",
        text=previous_parent,
        parent_text=previous_parent,
        search_text="Sổ tay D26 > Quy chế > Điều 5\nSinh viên có quyền học tập.",
    )
    second = _view(
        ref="doc::parent-1::child-0",
        parent_ref="doc::parent-1",
        section_path="Quy chế > Điều 5",
        text=child,
        parent_text=own_parent,
        search_text="Sổ tay D26 > Quy chế > Điều 5\ncó khả năng giao tiếp tốt.",
    )

    codes = [finding.code for finding in check_chunks([first, second])]

    assert "chunk_starts_mid_word" not in codes
    # Gọi trực tiếp với parent của chính nó cũng không báo lỗi.
    assert check_mid_word_start("c", child, own_parent) is None


def test_without_document_text_every_child_sees_the_preceding_parent() -> None:
    """Mọi đoạn con của một parent, không chỉ đoạn con đầu, đối chiếu với parent liền trước."""
    previous_parent = (
        "#### Điều 5\n\nSinh viên có quyền học tập và nghiên cứu.\n"
        "có khả năng giao tiếp tốt.\nvà làm việc nhóm hiệu quả."
    )
    own_parent = "#### Điều 5\n\nCác nội dung khác của Điều 5.\nPhần còn lại của Điều 5."
    views = [
        _view(
            ref="doc::parent-0::child-0",
            parent_ref="doc::parent-0",
            section_path="Quy chế > Điều 5",
            text=previous_parent,
            parent_text=previous_parent,
            search_text="Sổ tay D26 > Quy chế > Điều 5\nSinh viên có quyền học tập.",
        ),
        *(
            _view(
                ref=f"doc::parent-1::child-{index}",
                parent_ref="doc::parent-1",
                section_path="Quy chế > Điều 5",
                text=f"#### Điều 5\n\n{body}",
                parent_text=own_parent,
                search_text=f"Sổ tay D26 > Quy chế > Điều 5\n{body}",
            )
            for index, body in enumerate(
                ("có khả năng giao tiếp tốt.", "và làm việc nhóm hiệu quả.")
            )
        ),
    ]

    findings = [finding for finding in check_chunks(views) if finding.code == "chunk_starts_mid_word"]

    assert findings == []


def test_truncated_fragment_after_semicolon_is_still_flagged() -> None:
    """Hồi quy 4b: dạng ``<số>)`` chỉ hợp lệ khi nó mở đầu một dòng mục thật."""
    parent = "#### Học kỳ 4\n\nSinh viên chọn tổ hợp; 3) (3 tín chỉ) - Hình họa"
    child = "#### Học kỳ 4\n\n3) (3 tín chỉ) - Hình họa"

    finding = check_mid_word_start("c", child, parent)

    assert finding is not None
    assert finding.code == "chunk_starts_mid_word"


def test_truncated_fragment_that_is_a_real_list_line_is_not_flagged() -> None:
    parent = "#### Học kỳ 4\n\n3) (3 tín chỉ) - Hình họa\nTiếp theo"
    child = "#### Học kỳ 4\n\n3) (3 tín chỉ) - Hình họa"

    assert check_mid_word_start("c", child, parent) is None


def test_truncated_label_after_a_number_prefix_is_flagged() -> None:
    """Hồi quy 4c: biểu thức phải chạy trên chuỗi đã bỏ nhãn số, không phải chuỗi gốc."""
    finding = check_mid_word_start("c", "#### Mục\n\n22. Tổ hợp tự chọn số 3) (3 tín chỉ)")

    assert finding is not None
    assert finding.code == "chunk_starts_mid_word"


def test_views_from_data_reports_no_findings_on_sample_documents(tmp_path: Path) -> None:
    (tmp_path / "chuong-trinh.md").write_text(
        "# Chương trình đào tạo\n\n"
        "#### Học kỳ 4\n"
        "- Tư tưởng Hồ Chí Minh (2 tín chỉ)\n"
        "- **Các học phần tự chọn:**\n"
        + "\n".join(
            f"  - Học phần tự chọn {index} (Tổ hợp tự chọn {index % 4 + 1}) (3 tín chỉ)"
            for index in range(1, 17)
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "quy-che.md").write_text(
        "# Quy chế\n\n## Điều 1. Phạm vi\n\n"
        "Điều kiện xét tốt nghiệp do Học viện quy định chi tiết tại quy chế này.\n",
        encoding="utf-8",
    )

    views, _stats, groups = views_from_data(tmp_path)

    assert check_chunks(views) == []
    assert check_table_documents(groups) == []


@pytest.mark.corpus
def test_sample_documents_folder_has_no_violations(tmp_path: Path) -> None:
    """Rà soát không ghi DB trên **mọi** tệp Markdown của thư mục tài liệu mẫu.

    Thư mục mẫu trộn ``.md`` với PDF/DOCX (bản scan chưa OCR thì không đọc được), nên
    chỉ sao các tệp ``.md`` — giữ nguyên đường dẫn tương đối — sang ``tmp_path`` rồi
    dry-run trên đó; nhờ vậy không tệp Markdown nào bị bỏ sót.
    """
    sample = Path(settings.documents_path) / "crawled"
    if not sample.is_dir():
        pytest.skip("Thiếu thư mục tài liệu mẫu data/crawled (thư mục bị gitignore).")
    markdown_files = sorted(sample.rglob("*.md"))
    if not markdown_files:
        pytest.skip("Thư mục tài liệu mẫu không có tệp Markdown nào.")
    for source in markdown_files:
        target = tmp_path / source.relative_to(sample)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

    views, stats, groups = views_from_data(tmp_path)

    assert stats["documents"] == len(markdown_files)
    assert check_chunks(views) == []
    assert check_table_documents(groups) == []


@pytest.mark.corpus
def test_converted_corpus_has_no_violations() -> None:
    """Rà soát không ghi DB trên kho tài liệu đã trích xuất (backend/storage/converted)."""
    converted = Path(settings.converted_documents_path)
    if not converted.is_dir() or not any(converted.glob("*.md")):
        pytest.skip("Thiếu kho tài liệu đã trích xuất backend/storage/converted.")

    views, stats, groups = views_from_data(converted)

    assert stats["documents"] > 0
    assert check_chunks(views) == []
    assert check_table_documents(groups) == []
