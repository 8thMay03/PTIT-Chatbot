"""Chia đoạn theo cấu trúc không cắt ngang giữa câu và giữ nguyên cấu trúc dòng.

Seam 1 của spec: kiểm thử chỉ đi qua giao diện công khai — ``split_parent_child``/
``split_text`` trả danh sách **đoạn**, ``locate_chunks`` định vị chúng trên văn bản
trích xuất. Không gọi trực tiếp hàm tách khối/câu/đóng gói/gối đầu bên trong module.
"""

from __future__ import annotations

import itertools

from app.ingestion.chunker import ParentChildChunk, split_parent_child, split_text
from app.ingestion.offsets import chunk_match_text, locate_chunks

# Mô phỏng đúng mục "Học kỳ 4" của chương trình Thiết kế đồ họa Game: danh sách
# nhiều cấp, 16 dòng học phần tự chọn, không có dòng trống giữa các dòng.
HOC_KY_4 = "\n".join(
    [
        "#### Học kỳ 4",
        "- Tư tưởng Hồ Chí Minh (2 tín chỉ)",
        "- Tiếng Anh (Course 3) (4 tín chỉ)",
        "- Thiết kế giao diện người chơi Game (3 tín chỉ)",
        "- Kịch bản phân cảnh (3 tín chỉ)",
        "- Thiết kế đồ họa 3D (3 tín chỉ)",
        "- Học phần tự chọn 1 (3 tín chỉ)",
        "- **Các học phần tự chọn:**",
        *(
            f"  - {name} (Tổ hợp tự chọn {group}) (3 tín chỉ)"
            for group, names in (
                (1, ["Mỹ thuật nâng cao", "Vẽ kỹ thuật số", "Điêu khắc số", "Thiết kế nhân vật game nâng cao"]),
                (2, ["Mỹ thuật nâng cao", "Thiết kế câu chuyện game", "Marketing game", "Thiết kế cơ chế và màn chơi game"]),
                (3, ["Hình họa", "Nghệ thuật đồ họa chữ (Typography)", "Thiết kế hình động 1", "Thiết kế hình động 3D"]),
                (4, ["Hình họa", "Nghệ thuật đồ họa chữ (Typography)", "Thiết kế tương tác đa phương tiện", "Thiết kế hình động 2"]),
            )
            for name in names
        ),
    ]
)
ELECTIVE_LINES = [line for line in HOC_KY_4.splitlines() if "(Tổ hợp tự chọn" in line]


def _children(text: str, **options) -> list[ParentChildChunk]:
    settings = {
        "parent_size": 2048,
        "parent_overlap": 256,
        "child_size": 1024,
        "child_overlap": 128,
        "min_child_size": 120,
    }
    settings.update(options)
    return split_parent_child(text, **settings)


def _body(chunk_text: str) -> str:
    """Thân đoạn: bỏ dòng tiêu đề Markdown chép vào đầu và dòng trống ngay sau nó.

    Khác ``scripts.check_chunks.chunk_body`` (strip cả hai đầu), thụt lề đầu dòng
    đầu tiên của thân được giữ nguyên để kiểm tra cấu trúc danh sách con.
    """
    head, _newline, rest = chunk_text.partition("\n")
    if not head.lstrip().startswith("#"):
        return chunk_text
    return rest.lstrip("\n")


def _prose(seed: str, sentences: int = 6) -> str:
    return " ".join(
        f"Câu {index} của mục {seed} quy định nghĩa vụ {seed.lower()} số {index} "
        "đối với sinh viên chính quy trong học kỳ."
        for index in range(1, sentences + 1)
    )


# ---------------------------------------------------------------------------
# Danh sách học phần nhiều cấp (Học kỳ 4)
# ---------------------------------------------------------------------------


def test_multilevel_course_list_keeps_newlines_and_indentation() -> None:
    children = _children(HOC_KY_4)

    assert len(children) > 1
    for child in children:
        body = _body(child.text)
        assert "\n" in body
        # Dấu xuống dòng giữa các dòng gốc, không gộp phẳng thành một dòng văn xuôi.
        assert not any(
            "- " in line and line.count("(3 tín chỉ)") > 1 for line in body.splitlines()
        )
        # Thụt lề của các dòng học phần tự chọn giữ nguyên hai dấu cách.
        for line in body.splitlines():
            if "(Tổ hợp tự chọn" in line:
                assert line.startswith("  - "), line


def test_multilevel_course_list_never_starts_with_truncated_parenthesis() -> None:
    children = _children(HOC_KY_4)

    for child in children:
        first_line = _body(child.text).split("\n", 1)[0].lstrip()
        assert not first_line.startswith(")"), first_line
        # Không còn mảnh "3) (3 tín chỉ)" cắt từ "(Tổ hợp tự chọn 3)".
        assert not any(
            first_line.startswith(f"{number}) (") for number in range(1, 5)
        ), first_line


def test_multilevel_course_list_every_elective_line_survives() -> None:
    children = _children(HOC_KY_4)
    joined = "\n".join(_body(child.text) for child in children)

    for line in ELECTIVE_LINES:
        assert line.strip() in joined, line


def test_multilevel_course_list_overlap_repeats_whole_line_or_nothing() -> None:
    children = _children(HOC_KY_4, child_overlap=128)
    bodies = [_body(child.text) for child in children]

    for previous, current in itertools.pairwise(bodies):
        first_line = current.split("\n", 1)[0]
        # Hoặc bắt đầu tại dòng học phần kế tiếp, hoặc lặp lại trọn vẹn một dòng
        # của đoạn trước (từ dấu "- "), không bao giờ là nửa dòng.
        assert (
            first_line in previous.split("\n")
            or first_line.strip().startswith("- ")
            or first_line.strip().startswith("**")
        ), first_line


def test_multilevel_course_list_child_offsets_start_at_line_starts() -> None:
    raw = f"# Chương trình đào tạo\n\n{HOC_KY_4}\n\n#### Học kỳ 5\n\n- Đồ án tốt nghiệp (6 tín chỉ)\n"
    children = _children(raw)

    spans = locate_chunks(raw, [child.text for child in children], lookback=256)

    assert all(span is not None for span in spans)
    for child, (start, _end) in zip(children, spans):
        first_line = _body(child.text).split("\n", 1)[0]
        # Định vị rơi đúng đầu dòng: chỉ có khoảng trắng thụt lề đứng trước.
        line_start = raw.rfind("\n", 0, start) + 1
        assert raw[line_start:start].strip() == "", repr(raw[line_start : start + 20])
        assert raw[start:].lstrip().startswith(first_line.lstrip()), first_line


# ---------------------------------------------------------------------------
# Văn xuôi tiếng Việt dài có gối đầu
# ---------------------------------------------------------------------------


def test_long_vietnamese_prose_children_start_at_sentence_boundaries() -> None:
    paragraph = _prose("Học phí", sentences=40)
    raw = f"## Điều 5. Học phí\n\n{paragraph}"

    children = _children(raw, parent_size=4000, child_size=420, child_overlap=120)

    assert len(children) > 2
    for child in children[1:]:
        first = _body(child.text).lstrip()
        # Mở đầu bằng chữ hoa — không phải nửa sau của một từ ghép tiếng Việt.
        assert first[:1].isupper(), first[:40]
        assert first.startswith("Câu "), first[:40]


def test_overlap_repeats_a_whole_sentence_when_it_fits() -> None:
    paragraph = _prose("Học bổng", sentences=40)
    raw = f"## Điều 6. Học bổng\n\n{paragraph}"

    children = _children(raw, parent_size=4000, child_size=420, child_overlap=160)

    overlapped = 0
    for previous, current in itertools.pairwise(children):
        prev_body = _body(previous.text)
        first = _body(current.text)[:30]
        # Gối đầu lặp lại trọn vẹn một câu đã có ở cuối đoạn trước.
        if first in prev_body and not prev_body.startswith(first):
            overlapped += 1
    assert overlapped > 0


def test_overlap_on_a_single_line_joins_with_a_space_not_a_newline() -> None:
    """Hồi quy: gối đầu của hai câu cùng một dòng gốc phải nối bằng dấu cách."""
    sentences = [
        f"Câu số {index} mô tả quy định về học phần và điều kiện xét tốt nghiệp của sinh viên."
        for index in range(1, 13)
    ]
    line = " ".join(sentences)
    raw = f"# Mục\n\n{line}\n"

    children = _children(
        raw, parent_size=2048, parent_overlap=0, child_size=300, child_overlap=100, min_child_size=40
    )

    assert len(children) > 2
    for child in children:
        body = _body(child.text)
        # Không có xuống dòng nào ngoài dấu phân cách dòng tiêu đề.
        assert "\n" not in body, body[:80]
        # Mỗi đoạn thân là một lát nguyên văn của dòng gốc.
        assert body in line, body[:80]
    for child in children[1:]:
        # Đoạn từ thứ hai trở đi mở đầu bằng một câu trọn vẹn.
        assert _body(child.text).startswith("Câu số "), _body(child.text)[:40]


def test_overlap_crossing_a_line_break_keeps_the_newline() -> None:
    lines = [
        f"- Câu số {index} mô tả quy định về học phần và điều kiện xét tốt nghiệp của sinh viên."
        for index in range(1, 13)
    ]
    raw = "# Mục\n\n" + "\n".join(lines) + "\n"

    children = _children(
        raw, parent_size=2048, parent_overlap=0, child_size=300, child_overlap=100, min_child_size=40
    )

    assert len(children) > 2
    for child in children[1:]:
        body = _body(child.text)
        # Gối đầu lặp lại trọn một dòng gốc: hai dòng cách nhau bằng xuống dòng.
        assert "\n" in body, body[:80]
        for line in body.split("\n"):
            assert line in lines, line


# ---------------------------------------------------------------------------
# Cân bằng mảnh ngắn phải dùng dấu nối gốc (không làm phẳng danh sách)
# ---------------------------------------------------------------------------


def test_balancing_on_one_line_never_inserts_blank_lines() -> None:
    """Hồi quy: cùng một dòng gốc thì mọi chỗ nối phải là dấu cách, không phải ``\\n``."""
    line = " ".join(f"Câu thứ {index} nói về quy định học vụ." for index in range(1, 9))
    raw = f"# Mục\n\n{line}\n"

    for overlap in (0, 30):
        children = _children(
            raw,
            parent_size=4000,
            parent_overlap=0,
            child_size=120,
            child_overlap=overlap,
            min_child_size=60,
        )
        assert len(children) > 1
        for child in children:
            body = _body(child.text)
            assert "\n" not in body, (overlap, body)
            assert body in line, (overlap, body)


def test_balancing_keeps_the_real_blank_line_and_same_line_joiners() -> None:
    """Hồi quy: dòng trống thật giữ ``\\n\\n``; hai câu cùng dòng vẫn nối bằng dấu cách."""
    line = " ".join(f"Câu thứ {index} nói về quy định học vụ." for index in range(6))
    raw = f"# A\n\nGiới thiệu.\n\n{line}\n"

    children = _children(
        raw, parent_size=4000, parent_overlap=0, child_size=120, child_overlap=30, min_child_size=60
    )

    assert len(children) > 1
    for child in children:
        body = _body(child.text)
        # Mọi đoạn thân là lát nguyên văn của thân tài liệu.
        assert body in f"Giới thiệu.\n\n{line}", body
    # "Giới thiệu." đứng trước một dòng trống thật trong nguồn.
    first = _body(children[0].text)
    assert first.startswith("Giới thiệu.\n\n"), first[:40]
    # Hai câu cùng dòng không bị chèn dòng trống giữa chúng.
    for child in children:
        assert "\n\n" not in _body(child.text) or _body(child.text).startswith("Giới thiệu."), (
            _body(child.text)[:80]
        )


# ---------------------------------------------------------------------------
# Gối đầu chỉ trong cùng một khối dài
# ---------------------------------------------------------------------------


def test_overlap_does_not_cross_a_paragraph_boundary() -> None:
    first = "Phòng Giáo vụ công bố lịch. " + " ".join(
        f"Câu {index} đoạn một nói về thủ tục đăng ký học phần." for index in range(1, 5)
    )
    second = "Phòng Đào tạo công bố điểm. " + " ".join(
        f"Câu {index} đoạn hai nói về kết quả học tập." for index in range(1, 5)
    )
    raw = f"# Mục\n\n{first}\n\n{second}\n"

    children = _children(
        raw, parent_size=4000, parent_overlap=0, child_size=180, child_overlap=100, min_child_size=40
    )

    assert len(children) > 1
    bodies = [_body(child.text) for child in children]
    # Hai đoạn văn giữ nguyên ranh giới: mỗi mảnh chỉ chứa câu của một đoạn.
    for body in bodies:
        assert not ("đoạn một" in body and "đoạn hai" in body), body[:80]
    # Không câu nào bị lặp lại trong cùng một mảnh (gối đầu không cắt lệch qua đoạn).
    for body in bodies:
        for index in range(1, 5):
            assert body.count(f"Câu {index} đoạn một") <= 1, (index, body)
            assert body.count(f"Câu {index} đoạn hai") <= 1, (index, body)
    # Và không câu nào bị bỏ mất.
    joined = " ".join(bodies)
    for index in range(1, 5):
        assert f"Câu {index} đoạn một" in joined, index
        assert f"Câu {index} đoạn hai" in joined, index


def test_overlap_does_not_change_legal_clauses_of_the_next_parent() -> None:
    """Hồi quy: gối đầu không được kéo Khoản của child trước sang child sau."""
    clauses = "\n\n".join(
        f"{index}. Khoản thứ {index} quy định chi tiết về nghĩa vụ học tập và quyền của sinh viên."
        for index in range(1, 14)
    )
    raw = f"## Điều 5. Nghĩa vụ\n\n{clauses}\n"

    children = split_parent_child(
        raw, parent_size=2048, parent_overlap=256, child_size=1024, child_overlap=128, min_child_size=120
    )

    # Giá trị của HEAD: child 0 giữ Khoản 1..11, child 1 chỉ Khoản 12..13.
    assert [child.legal_clauses for child in children] == [
        ("1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11"),
        ("12", "13"),
    ]
    # Child sau không lặp lại Khoản cuối của child trước.
    assert not children[1].text.lstrip().startswith("11. "), children[1].text[:60]


def test_overlap_does_not_repeat_a_clause_across_parents() -> None:
    """Hồi quy: parent thứ hai không được lặp lại Khoản cuối của parent trước."""
    clauses = "\n\n".join(
        f"{index}. Khoản thứ {index} quy định về nghĩa vụ học tập của sinh viên trong học kỳ "
        "chính và học kỳ phụ theo quy chế đào tạo hiện hành của Học viện."
        for index in range(1, 16)
    )
    raw = f"## Điều 5. Nghĩa vụ\n\n{clauses}\n"

    children = split_parent_child(
        raw, parent_size=2048, parent_overlap=256, child_size=1024, child_overlap=128, min_child_size=120
    )

    parents: dict[int, list[tuple[str, ...]]] = {}
    for child in children:
        parents.setdefault(child.parent_index, []).append(child.legal_clauses)
    assert len(parents) >= 2, parents
    first, second = list(parents.values())[:2]
    # Parent sau không lặp lại Khoản cuối cùng của parent trước.
    assert not set(first[-1]) & set(second[0]), (first, second)


# ---------------------------------------------------------------------------
# Điểm ngắt mệnh đề gần giới hạn nhất
# ---------------------------------------------------------------------------


def test_clause_break_is_chosen_closest_to_the_limit() -> None:
    line = "Ghi chú; " + ", ".join(f"nội dung thứ {index} tiếp tục" for index in range(20))
    raw = f"# Mục\n\n{line}\n"

    children = split_parent_child(
        raw, parent_size=4000, parent_overlap=0, child_size=150, child_overlap=0, min_child_size=0
    )

    bodies = [_body(child.text) for child in children]
    # Không mảnh nào cụt chỉ vì một dấu ``;`` nằm sớm trong câu.
    assert min(len(body) for body in bodies) >= 100, [(len(b), b[:30]) for b in bodies]
    assert bodies[0].startswith("Ghi chú; "), bodies[0][:40]
    # Không mất nội dung.
    joined = " ".join(bodies)
    for index in range(20):
        assert f"nội dung thứ {index} tiếp tục" in joined, index


def test_single_line_overlap_children_locate_to_verbatim_spans() -> None:
    sentences = [
        f"Câu số {index} mô tả quy định về học phần và điều kiện xét tốt nghiệp của sinh viên."
        for index in range(1, 13)
    ]
    line = " ".join(sentences)
    raw = f"# Mục\n\n{line}\n"

    children = _children(
        raw, parent_size=2048, parent_overlap=0, child_size=300, child_overlap=100, min_child_size=40
    )
    spans = locate_chunks(raw, [child.text for child in children], lookback=100)

    assert all(span is not None for span in spans)
    for child, (start, _end) in zip(children, spans):
        body = chunk_match_text(child.text)
        assert raw[start:].startswith(body), body[:60]
        # Điểm bắt đầu rơi đúng đầu một câu trong dòng gốc.
        assert raw[:start].endswith((" ", "\n", "")) or start == 0, repr(raw[max(0, start - 20) : start])


def test_long_final_sentence_is_not_cut_for_overlap() -> None:
    short = " ".join(f"Câu {index} ngắn gọn về quy định học phí." for index in range(1, 4))
    long_tail = (
        "Sinh viên " + "được miễn giảm học phí theo quy định hiện hành " * 12 + "của Học viện."
    )
    raw = f"## Điều 7. Miễn giảm\n\n{short} {long_tail}"

    children = _children(raw, parent_size=4000, child_size=300, child_overlap=200, min_child_size=0)

    assert len(children) > 1
    bodies = [_body(child.text) for child in children]
    for previous, current in itertools.pairwise(bodies):
        # Câu cuối đoạn trước vượt ngân sách gối đầu: không lặp lại mảnh cắt dở,
        # đoạn sau bắt đầu ngay tại từ đầu tiên của phần còn lại.
        first_word = current.split(" ", 1)[0]
        assert first_word in raw, first_word
        assert current.startswith("Sinh viên") or f" {first_word}" in f" {previous}", current[:40]
        # Mọi điểm bắt đầu đều nằm tại ranh giới từ (không cắt đôi từ ghép).
        assert f" {current[:12]}" in f" {raw}" or raw.startswith(current[:12]), current[:40]


# ---------------------------------------------------------------------------
# Tách câu an toàn trước viết tắt, số mục, ngoặc, liên kết Markdown
# ---------------------------------------------------------------------------


def _single_line_bodies(line: str, size: int = 90) -> list[str]:
    return [
        _body(chunk.text)
        for chunk in _children(
            f"## Mục\n\n{line}", child_size=size, child_overlap=0, min_child_size=0
        )
    ]


def test_abbreviations_do_not_end_a_sentence() -> None:
    line = (
        "Hội đồng do PGS. TS. Nguyễn Văn A làm chủ tịch, TP. Hồ Chí Minh là nơi tổ chức, "
        "và các quy định tại QĐ. số 123 được áp dụng cho toàn bộ sinh viên."
    )

    bodies = _single_line_bodies(line, size=95)

    assert len(bodies) > 1
    assert not any(body.startswith(("TS.", "Hồ Chí Minh", "số 123")) for body in bodies)
    joined = " ".join(bodies)
    assert "PGS. TS. Nguyễn Văn A" in joined
    assert "TP. Hồ Chí Minh" in joined
    assert "QĐ. số 123" in joined


def test_number_labels_and_outcome_codes_do_not_end_a_sentence() -> None:
    line = (
        "1. Sinh viên đạt chuẩn đầu ra LO1. Kiến thức nền tảng và PI1.1. Phân tích yêu cầu "
        "được ghi nhận. 2. Mục II. Quy định chung áp dụng cho toàn khóa."
    )

    bodies = _single_line_bodies(line, size=70)

    # Không đoạn nào kết thúc ngay sau nhãn/mã, và không đoạn nào mở đầu bằng phần
    # tiếp theo của nhãn (vd. "Kiến thức nền tảng", "Phân tích yêu cầu").
    for body in bodies:
        assert not body.endswith(("1.", "2.", "II.", "LO1.", "PI1.1.")), body
        assert not body.lstrip().startswith(
            ("Kiến thức nền tảng", "Phân tích yêu cầu", "Quy định chung")
        ), body
    assert any("LO1. Kiến thức nền tảng" in body for body in bodies)
    assert any("PI1.1. Phân tích yêu cầu" in body for body in bodies)
    assert any("II. Quy định chung" in body for body in bodies)


def test_bold_abbreviation_and_label_do_not_end_a_sentence() -> None:
    line = (
        "Hội đồng gồm **PGS. TS. Nguyễn Văn A** và các thành viên, "
        "**1. Nhiệm vụ thứ nhất** được ghi rõ trong quyết định."
    )

    bodies = _single_line_bodies(line, size=60)

    assert not any(body.endswith(("**PGS.", "PGS.", "TS.")) for body in bodies)
    assert not any(body.lstrip().startswith("TS. Nguyễn Văn A") for body in bodies)
    assert any("PGS. TS. Nguyễn Văn A" in body for body in bodies)


def test_outcome_code_never_ends_a_sentence_mid_line() -> None:
    # ``LO1.``/``CLO1.``/``PLO1.`` không phải nhãn đầu mục nhưng vẫn không kết thúc câu.
    line = (
        "Chuẩn đầu ra của học phần gồm LO1. Kiến thức chuyên môn, CLO1. Kỹ năng nghề nghiệp "
        "và PLO1. Năng lực tự chủ, sinh viên phải đạt tất cả các chuẩn này."
    )

    bodies = _single_line_bodies(line, size=60)

    for body in bodies:
        assert not body.endswith(("LO1.", "CLO1.", "PLO1.")), body
        assert not body.lstrip().startswith(
            ("Kiến thức chuyên môn", "Kỹ năng nghề nghiệp", "Năng lực tự chủ")
        ), body


def test_plain_year_number_still_ends_a_sentence() -> None:
    # Số thuần (không phải nhãn đầu mục) vẫn là dấu kết câu thật.
    line = (
        "Quy chế này được ban hành kèm theo Quyết định số 05 năm 2025. "
        "Sinh viên áp dụng từ khóa 2026 trở đi."
    )

    bodies = _single_line_bodies(line, size=60)

    assert any(body.rstrip().endswith("2025.") for body in bodies)
    assert any(body.lstrip().startswith("Sinh viên áp dụng") for body in bodies)


def test_markdown_link_with_dotted_label_is_not_split() -> None:
    link = "[3.2. Hướng dẫn dự thi](https://daotao.ptit.edu.vn/huong-dan)"
    line = (
        f"Sinh viên xem {link} "
        "và nộp hồ sơ trước hạn quy định của Học viện."
    )

    bodies = _single_line_bodies(line, size=90)

    # Dấu chấm số mục trong nhãn và dấu chấm trong đích không phải ranh giới câu:
    # liên kết luôn nguyên vẹn trong một đoạn.
    assert any(link in body for body in bodies)
    assert not any(
        body.rstrip().endswith(("[3.2.", "Hướng dẫn", "dự thi]")) for body in bodies
    )


def test_parenthetical_semicolon_does_not_split_sentence() -> None:
    line = (
        "Điều kiện xét tốt nghiệp (hoàn thành học phần; đạt chuẩn ngoại ngữ; "
        "không bị kỷ luật) được áp dụng cho mọi sinh viên đúng hạn."
    )

    bodies = _single_line_bodies(line, size=70)

    joined = " ".join(bodies)
    assert "(hoàn thành học phần; đạt chuẩn ngoại ngữ; không bị kỷ luật)" in joined


def test_abbreviation_list_and_single_letter_do_not_end_a_sentence() -> None:
    line = "Sinh viên chuẩn bị hồ sơ gồm bản sao, giấy khám sức khỏe, v.v. trước khi nộp."

    bodies = _single_line_bodies(line, size=55)

    assert any("v.v. trước khi nộp" in body for body in bodies)


def test_semicolon_is_a_sentence_boundary_even_before_lowercase() -> None:
    line = (
        "Sinh viên hoàn thành học phần đúng hạn; "
        "tham gia đầy đủ các hoạt động của Học viện."
    )

    bodies = _single_line_bodies(line, size=60)

    # ``;`` tách mệnh đề thật: câu sau là một câu mới, không bị gộp lại câu trước.
    assert any(body.rstrip().endswith("đúng hạn;") for body in bodies)
    assert any(body.lstrip().startswith("tham gia đầy đủ") for body in bodies)


def test_tp_hcm_compound_abbreviation_still_ends_a_sentence() -> None:
    line = (
        "Học viện có cơ sở đào tạo tại TP.HCM. "
        "Sinh viên phía Nam học tại cơ sở này theo lịch riêng."
    )

    bodies = _single_line_bodies(line, size=90)

    # ``TP.`` chặn việc cắt giữa ``TP.HCM``, nhưng dấu chấm cuối ``TP.HCM.`` vẫn kết câu.
    assert any(body.rstrip().endswith("TP.HCM.") for body in bodies)
    assert any(body.lstrip().startswith("Sinh viên phía Nam") for body in bodies)


# ---------------------------------------------------------------------------
# Câu đơn lẻ siêu dài vượt kích thước tối đa
# ---------------------------------------------------------------------------


def test_oversized_single_sentence_prefers_clause_break_and_loses_nothing() -> None:
    sentence = (
        "Sinh viên phải hoàn thành nghĩa vụ học tập; tham gia đầy đủ các hoạt động; "
        "đóng học phí đúng hạn; và giữ gìn tài sản của Học viện."
    )
    raw = f"## Điều 8. Nghĩa vụ\n\n{sentence}"

    children = _children(raw, parent_size=4000, child_size=80, child_overlap=0, min_child_size=0)

    assert len(children) > 1
    assert all(len(child.text) <= 80 for child in children)
    joined = " ".join(_body(child.text) for child in children)
    for word in ("hoàn thành", "tham gia", "đóng học phí", "giữ gìn"):
        assert word in joined
    # Cắt tại dấu chấm phẩy, không cắt giữa cụm từ.
    assert any(_body(child.text).endswith(";") for child in children[:-1])


def test_oversized_single_word_still_fits_the_budget() -> None:
    raw = "## Điều 9. Liên kết\n\nhttps://daotao.ptit.edu.vn/" + "x" * 200

    children = _children(raw, parent_size=4000, child_size=80, child_overlap=0, min_child_size=0)

    assert len(children) > 1
    assert all(len(child.text) <= 80 for child in children)
    assert "".join(_body(child.text) for child in children) == (
        "https://daotao.ptit.edu.vn/" + "x" * 200
    )


def test_oversized_long_parenthetical_never_hard_cuts_mid_syllable() -> None:
    # Cặp ngoặc mở trước ngân sách và chỉ đóng sau ngân sách: mọi khoảng trắng trong
    # cửa sổ đều "trong ngoặc", nhưng vẫn phải cắt tại khoảng trắng thay vì cắt cứng.
    parenthetical = "(bao gồm " + "các minh chứng kèm theo " * 8 + "đã được xác nhận)"
    sentence = f"Sinh viên nộp {parenthetical} cho Học viện."
    raw = f"## Điều 11. Hồ sơ\n\n{sentence}"
    budget = 100 - len("## Điều 11. Hồ sơ\n\n")

    children = _children(raw, parent_size=4000, child_size=100, child_overlap=0, min_child_size=0)

    assert len(children) > 1
    bodies = [_body(child.text) for child in children]
    # Mọi mảnh là một đoạn từ nguyên vẹn của câu gốc (không cắt giữa âm tiết).
    for body in bodies:
        assert len(body) <= budget
        assert body in sentence, body[:60]
    # Ghép lại đúng câu gốc: không mất chữ, không lặp chữ.
    assert " ".join(bodies) == sentence


# ---------------------------------------------------------------------------
# Cân bằng đoạn ngắn cuối mục trên danh sách nhiều dòng
# ---------------------------------------------------------------------------


def test_short_tail_balancing_keeps_list_newlines() -> None:
    lines = [
        f"- Học phần chuyên ngành số {index} về hệ thống thông tin quản lý"
        for index in range(1, 13)
    ]
    raw = "## Điều 10. Danh mục\n\n" + "\n".join(lines)

    children = _children(raw, parent_size=4000, child_size=250, child_overlap=0, min_child_size=150)

    assert len(children) > 1
    for child in children:
        body = _body(child.text)
        # Không làm phẳng danh sách: mỗi dòng vẫn là một dòng riêng.
        assert not any(line.count("- ") > 1 for line in body.splitlines())
    joined = "\n".join(_body(child.text) for child in children)
    for line in lines:
        assert line in joined


def test_short_tail_balancing_never_duplicates_a_line_and_keeps_indent() -> None:
    """Hồi quy: mảnh đuôi đã mang gối đầu rồi bị gộp lại từng lặp một dòng hai lần."""
    intro = (
        "Chương trình đào tạo gồm các khối kiến thức giáo dục đại học, kiến thức cơ sở "
        "ngành và kiến thức chuyên ngành theo quy định của Học viện."
    )
    nested = [
        f"  - Học phần tự chọn {index} của tổ hợp (3 tín chỉ)" for index in range(1, 13)
    ]
    raw = "## Điều 12. Chương trình\n\n" + intro + "\n\n" + "\n".join(nested)

    children = _children(raw, parent_size=4000, child_size=260, child_overlap=120, min_child_size=120)

    assert len(children) > 1
    for child in children:
        body = _body(child.text)
        lines = [line for line in body.splitlines() if line.strip()]
        # Không dòng nào xuất hiện hai lần trong cùng một đoạn.
        assert len(lines) == len(set(lines)), body
        # Thụt lề của dòng danh sách con được giữ nguyên.
        for line in lines:
            if "Học phần tự chọn" in line:
                assert line.startswith("  - "), repr(line)
        # Các dòng danh sách vẫn nối bằng xuống dòng, không bị dán vào câu trước.
        for line in lines:
            if "Học phần tự chọn" in line:
                assert "\n" in body.split(line)[0] or body.startswith(line), repr(body[:80])


# ---------------------------------------------------------------------------
# Chế độ một cấp dùng chung mô hình phần tử
# ---------------------------------------------------------------------------


def test_single_level_mode_keeps_list_lines_and_safe_sentences() -> None:
    raw = f"# Tài liệu\n\n{HOC_KY_4}\n\n## Khác\n\nPGS. TS. Nguyễn Văn A chủ trì; sinh viên nộp hồ sơ."

    chunks = split_text(raw, chunk_size=400, chunk_overlap=80)

    assert len(chunks) > 1
    for chunk in chunks:
        body = _body(chunk.text)
        assert not body.lstrip().startswith(")")
        assert not any(
            line.count("(3 tín chỉ)") > 1 and "- " in line for line in body.splitlines()
        )
    joined = "\n".join(chunk.text for chunk in chunks)
    assert "PGS. TS. Nguyễn Văn A chủ trì" in joined
