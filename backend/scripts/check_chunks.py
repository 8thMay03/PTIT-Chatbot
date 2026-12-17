"""Kiểm tra chất lượng chunk trên toàn kho sau RAG-06 (AC-01…AC-04) và task bảng (AC-02/AC-03/AC-05).

Quét index trong DB (mặc định) hoặc dry-run chunker trên một thư mục tài liệu
(không ghi DB). Mỗi phát hiện gắn mã lỗi:

- ``parent_spans_articles`` (lỗi): một parent chứa nội dung ≥ 2 Điều khác nhau.
- ``chunk_starts_mid_word`` (lỗi): chunk bắt đầu bằng chữ thường — dấu hiệu bị
  cắt giữa từ.
- ``chunk_too_short`` (lỗi): chunk ngắn hơn ``--min-chars`` (120) mà section/
  parent của nó không ngắn như vậy.
- ``noise_chunk`` (lỗi): chunk mục lục (chấm dẫn + số trang), quốc hiệu, khối
  chữ ký hoặc số trang còn sót trong index.
- ``search_text_missing_context`` (lỗi): ``search_text`` thiếu tên tài liệu hoặc
  ``section_path``.
- ``table_row_broken`` (lỗi): child chứa dòng bảng bị cắt/ghép dở.
- ``table_row_missing`` (lỗi): hàng bảng không nguyên vẹn trong bất kỳ child nào.
- ``table_chunk_missing_header`` (lỗi): child có hàng dữ liệu bảng nhưng thiếu header.

Ví dụ::

    python -m scripts.check_chunks                       # quét DB
    python -m scripts.check_chunks --data ..\\data       # dry-run cả kho tài liệu
    python -m scripts.check_chunks --db --strict         # exit 1 khi có lỗi
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from app.ingestion.chunker import POINT_LABEL, find_table_coverage_issues
from app.ingestion.cleaner import _drop_noise_lines, clean_text, is_noise_line

ERROR_CODES = frozenset(
    {
        "parent_spans_articles",
        "chunk_starts_mid_word",
        "chunk_too_short",
        "noise_chunk",
        "search_text_missing_context",
        "table_row_broken",
        "table_row_missing",
        "table_chunk_missing_header",
    }
)
DEFAULT_MIN_CHARS = 120

# Dòng tiêu đề Markdown (dùng chung cho việc bỏ tiêu đề và đo thân parent).
_ATX_PREFIX = re.compile(r"^\s{0,3}#{1,6}\s+")
# Mảnh cụt: ngoặc đóng/dấu câu mở đầu, hoặc cụm ngắn kết thúc bằng ")" trước mọi "(".
_TRUNCATED_HEAD = re.compile(r"^[)\],;.]")
# "<số>)", "<chữ>)" hoặc "Tổ hợp 3)": cụm ngắn (có thể có dấu cách) đóng ngoặc mà
# không có ngoặc mở đứng trước. Nhãn Điểm hợp lệ ("a)", "đ)", "i –") và nhãn số thứ
# tự đứng trước nó ("22. iii)") không phải mảnh cụt.
_TRUNCATED_LABEL = re.compile(r"^(?:[-*+]\s+)?([^()\n]{1,20})\)")
# Dấu đầu dòng Markdown đứng trước một đầu mục.
_BULLET = re.compile(r"^[-*+]\s+")
# Nhãn số thứ tự đứng trước nhãn Điểm: "22. iii)", "9. đ)".
_NUMBER_PREFIX = re.compile(r"^\d{1,3}(?:\.\d{1,3})*\.\s+")
# Heading "Điều N." ở đầu dòng trong parent (post RAG-05 mọi Điều đều là heading).
_ARTICLE_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+Điều\s+\d+\s*[.:]?", re.IGNORECASE)
_MAX_FINDINGS_PER_CODE = 20


@dataclass(frozen=True)
class Finding:
    code: str
    ref: str
    message: str

    @property
    def is_error(self) -> bool:
        return self.code in ERROR_CODES


def check_parent_spans_articles(ref: str, parent_text: str) -> Finding | None:
    """AC-01: một parent chỉ được chứa nội dung của một Điều."""
    count = sum(
        1
        for line in parent_text.splitlines()
        if _ARTICLE_HEADING.match(line)
    )
    if count > 1:
        return Finding("parent_spans_articles", ref, f"parent chứa {count} heading Điều")
    return None


def chunk_body(text: str) -> str:
    """Thân đoạn: bỏ dòng tiêu đề Markdown chép vào đầu và khoảng trắng/dòng trống sau nó."""
    lines = text.split("\n")
    if lines and _ATX_PREFIX.match(lines[0]):
        lines = lines[1:]
    return "\n".join(lines).strip()


def check_mid_word_start(
    ref: str,
    text: str,
    parent_text: str = "",
    document_text: str = "",
    preceding_text: str = "",
) -> Finding | None:
    """AC-02: thân đoạn không được bắt đầu giữa từ hoặc bằng mảnh ngoặc/dấu câu cụt.

    ``document_text`` là văn bản **trích xuất** của cả tài liệu. Đoạn con bắt đầu đúng
    ở đầu parent thì không thể kiểm tra ranh giới bên trong parent, nên phải đối chiếu
    với văn bản trích xuất: chỉ khi vị trí đó không phải đầu dòng/câu thật trong tài
    liệu mới là lỗi cắt dở.

    ``preceding_text`` là văn bản đứng ngay trước parent (parent trước của cùng
    section). Khi tài liệu chưa có ``document_text``, ngữ cảnh kiểm tra gồm **cả**
    parent của chính đoạn và phần đứng trước nó — không bao giờ chỉ phần trước.
    """
    body = chunk_body(text)
    if not body:
        return None
    first_line = body.split("\n", 1)[0].strip()
    if not first_line:
        return None
    # Mảnh cụt luôn thắng mọi miễn trừ (kể cả ``; ``): dạng ``<số>)`` chỉ hợp lệ khi nó
    # thật sự mở đầu một dòng mục trong ngữ cảnh.
    if _TRUNCATED_HEAD.match(first_line) or _is_truncated_label(first_line):
        if not _starts_parent_line(first_line, document_text or parent_text):
            return Finding(
                "chunk_starts_mid_word", ref, f"mở đầu bằng mảnh cụt: {first_line[:40]!r}"
            )
        return None
    if not first_line[0].islower():
        return None
    if POINT_LABEL.match(first_line) or first_line.startswith(("http://", "https://")):
        return None
    # Chữ thường hợp lệ khi nó vốn mở đầu một dòng trong tài liệu trích xuất, trong
    # parent của chính đoạn, trong phần đứng trước parent, hoặc ngay sau ``; `` thật.
    contexts = [document_text] if document_text else [parent_text, preceding_text]
    if any(_starts_parent_line(first_line, context) for context in contexts):
        return None
    if any(_starts_after_semicolon(first_line, context) for context in contexts if context):
        return None
    return Finding("chunk_starts_mid_word", ref, f"bắt đầu chữ thường: {first_line[:40]!r}")


def _starts_parent_line(first_line: str, parent_text: str) -> bool:
    """True khi ``first_line`` mở đầu một dòng của ``parent_text``.

    So khớp trên dạng NFC: văn bản **trích xuất** có thể ở NFD còn đoạn đã qua
    cleaner/chunker, nên so khớp thô sẽ trượt dù nội dung giống hệt.
    """
    if not parent_text:
        return False
    target = unicodedata.normalize("NFC", first_line)
    for line in parent_text.splitlines():
        if unicodedata.normalize("NFC", line.strip()).startswith(target):
            return True
    return False


def _is_truncated_label(first_line: str) -> bool:
    """Cụm ngắn kết thúc bằng ``)`` mà không có ``(`` đứng trước — mảnh ngoặc cụt.

    Đầu mục hợp lệ (``a)``, ``đ)``, ``i –``, ``+)``), kể cả khi đứng sau một nhãn số
    thứ tự (``22. iii)``), không phải mảnh cụt. Ngoặc đóng có chữ dài phía trước
    (``English Certificate)``) cũng bị coi là mảnh cụt vì không mở ngoặc ở đây.

    Dấu đầu dòng và nhãn số thứ tự được bỏ trước khi áp biểu thức, và biểu thức cũng
    chạy trên chính chuỗi đã bỏ đó — nhờ vậy ``22. Tổ hợp 3)`` (mảnh cụt nằm *sau*
    nhãn số) vẫn bị phát hiện.
    """
    text = _NUMBER_PREFIX.sub("", _BULLET.sub("", first_line))
    if POINT_LABEL.match(text):
        return False
    match = _TRUNCATED_LABEL.match(text)
    if not match:
        return False
    close = match.end() - 1
    return text.find("(") == -1 or text.find("(") > close


def _starts_after_semicolon(first_line: str, parent_text: str) -> bool:
    """True khi ``first_line`` đứng ngay sau ``; `` thật (ngoài ngoặc/liên kết) trong parent."""
    text = unicodedata.normalize("NFC", parent_text)
    target = unicodedata.normalize("NFC", first_line)
    position = text.find(target)
    while position >= 0:
        prefix = text[:position]
        if prefix.endswith("; ") and not _inside_brackets(prefix):
            return True
        position = text.find(target, position + 1)
    return False


def _inside_brackets(text: str) -> bool:
    """True khi ``text`` kết thúc bên trong một cặp ngoặc/liên kết Markdown đang mở."""
    depth = _bracket_depth(text)
    return bool(depth) and depth[-1] > 0


def _bracket_depth(text: str) -> list[int]:
    """Độ sâu ngoặc/liên kết Markdown tại từng vị trí (0 = ngoài mọi cặp đang mở)."""
    depth: list[int] = []
    stack: list[str] = []
    for char in text:
        depth.append(len(stack))
        if char in "([":
            stack.append(char)
        elif char in ")]" and stack and stack[-1] == {")": "(", "]": "["}[char]:
            stack.pop()
    return depth


def check_short_chunk(ref: str, text: str, parent_text: str, min_chars: int) -> Finding | None:
    """AC-02: chunk < min_chars chỉ hợp lệ khi cả section (parent) cũng ngắn.

    Đo phần thân parent (bỏ dòng heading đầu) — nhỏ hơn min_chars nghĩa là
    section quá ngắn để gộp thêm.
    """
    if len(text) >= min_chars:
        return None
    parent_body = chunk_body(parent_text)
    if len(parent_body) < min_chars:
        return None
    return Finding("chunk_too_short", ref, f"{len(text)} ký tự (parent thân {len(parent_body)} ký tự)")


def check_noise_chunk(ref: str, text: str) -> Finding | None:
    """AC-03 (RAG-06): index không còn chunk quốc hiệu/chữ ký/số trang/entry mục lục lạc.

    Hai đường phát hiện: từng dòng khớp mẫu nhiễu, hoặc chunk mà cleaner sẽ
    cắt bỏ một phần nội dung. Section "MỤC LỤC" được giữ (entry đã chuẩn hóa
    thành "… (trang N)") nên chunk mục lục không bị coi là nhiễu.
    """
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("|"):
            continue
        if is_noise_line(stripped):
            return Finding("noise_chunk", ref, f"dòng nhiễu: {stripped[:60]!r}")

    kept = [line for line in _drop_noise_lines(text.splitlines()) if line.strip()]
    original = [line for line in text.splitlines() if line.strip()]
    if original and len(kept) < len(original):
        dropped = [line.strip() for line in original if line not in kept]
        sample = dropped[0][:60] if dropped else ""
        return Finding("noise_chunk", ref, f"cleaner sẽ bỏ {len(original) - len(kept)} dòng: {sample!r}")
    return None


def check_search_text(ref: str, search_text: str, document_title: str, section_path: str) -> Finding | None:
    """AC-04: search_text phải chứa tên tài liệu và section_path."""
    if not search_text:
        return Finding("search_text_missing_context", ref, "search_text rỗng")
    missing = []
    if document_title and document_title.strip() not in search_text:
        missing.append("tên tài liệu")
    if section_path and section_path.strip() not in search_text:
        missing.append("section_path")
    if missing:
        return Finding("search_text_missing_context", ref, f"thiếu {' + '.join(missing)}")
    return None


@dataclass
class ChunkView:
    """Thông tin tối thiểu script cần cho mỗi chunk con (từ DB hoặc dry-run)."""

    ref: str
    document_title: str
    text: str
    search_text: str
    section_path: str
    parent_ref: str
    parent_text: str
    # Văn bản **trích xuất** của cả tài liệu, để đối chiếu ranh giới khi đoạn con bắt
    # đầu đúng ở đầu parent (bên trong parent không còn dấu vết của chỗ nối).
    document_text: str = ""


@dataclass
class TableDocGroup:
    """Một tài liệu kèm văn bản đã cleaner và các child để kiểm tra bảng."""

    ref: str
    cleaned_text: str
    children: list[tuple[str, str]]


_TABLE_ISSUE_CODES = {
    "missing": "table_row_missing",
    "broken": "table_row_broken",
    "missing_header": "table_chunk_missing_header",
}


def check_table_documents(groups: list[TableDocGroup]) -> list[Finding]:
    """AC-02/AC-03: mọi hàng bảng còn nguyên vẹn, child có hàng phải có header."""
    findings: list[Finding] = []
    for group in groups:
        for issue in find_table_coverage_issues(
            group.cleaned_text, [text for _, text in group.children]
        ):
            if issue.child_index < 0:
                ref = group.ref
            else:
                ref = group.children[issue.child_index][0]
            findings.append(Finding(_TABLE_ISSUE_CODES[issue.kind], ref, issue.excerpt))
    return findings


def check_chunks(views: list[ChunkView], min_chars: int = DEFAULT_MIN_CHARS) -> list[Finding]:
    findings: list[Finding] = []
    seen_parents: set[str] = set()
    # Parent trước trong cùng tài liệu + section: dự phòng khi ChunkView không mang
    # văn bản trích xuất của cả tài liệu.
    previous_parent: dict[tuple[str, str], str] = {}
    for view in views:
        key = (view.ref.split("::", 1)[0], view.section_path)
        preceding = previous_parent.get(key, "")
        if view.parent_ref not in seen_parents:
            seen_parents.add(view.parent_ref)
            finding = check_parent_spans_articles(view.parent_ref, view.parent_text)
            if finding:
                findings.append(finding)
            previous_parent[key] = view.parent_text
        for finding in (
            check_mid_word_start(
                view.ref, view.text, view.parent_text, view.document_text, preceding
            ),
            check_short_chunk(view.ref, view.text, view.parent_text, min_chars),
            check_noise_chunk(view.ref, view.text),
            check_search_text(view.ref, view.search_text, view.document_title, view.section_path),
        ):
            if finding:
                findings.append(finding)
    return findings


# ---------------------------------------------------------------------------
# Nguồn dữ liệu: DB hoặc dry-run
# ---------------------------------------------------------------------------


def views_from_db() -> tuple[list[ChunkView], dict, list[TableDocGroup]]:
    """Quét index trong DB; nhóm bảng cần parsed_text đã lưu của từng tài liệu."""
    from sqlalchemy import select
    from sqlalchemy.orm import undefer

    from app.db.models import Chunk, Document
    from app.db.session import SessionLocal

    views: list[ChunkView] = []
    children_by_document: dict[str, list[tuple[str, str]]] = {}
    with SessionLocal() as session:
        documents = {
            document.id: (
                document.title or Path(document.source_path).stem,
                document.parsed_text,
            )
            for document in session.scalars(
                select(Document).options(undefer(Document.parsed_text))
            )
        }
        stats = {"documents": len(documents), "chunks": 0}
        # Các kiểm tra cấu trúc (bảng, Điều/Khoản) chỉ áp cho bộ legal; bộ fixed cố ý cắt ngang.
        legal_chunks = select(Chunk).where(Chunk.chunk_strategy == "legal")
        for chunk in session.scalars(legal_chunks.order_by(Chunk.document_id, Chunk.chunk_index)):
            metadata = chunk.chunk_metadata or {}
            stats["chunks"] += 1
            children_by_document.setdefault(chunk.document_id, []).append(
                (chunk.id, chunk.text)
            )
            views.append(
                ChunkView(
                    ref=chunk.id,
                    document_title=documents.get(chunk.document_id, ("", None))[0],
                    text=chunk.text,
                    search_text=chunk.search_text or "",
                    section_path=str(metadata.get("section_path") or ""),
                    parent_ref=str(metadata.get("parent_id") or chunk.id),
                    parent_text=str(metadata.get("parent_text") or chunk.text),
                    document_text=documents.get(chunk.document_id, ("", ""))[1] or "",
                )
            )
    groups = [
        TableDocGroup(
            ref=document_id,
            cleaned_text=clean_text(parsed_text),
            children=children,
        )
        for document_id, (_, parsed_text) in documents.items()
        if parsed_text
        for children in [children_by_document.get(document_id, [])]
        if children
    ]
    return views, stats, groups


def views_from_data(data_dir: Path) -> tuple[list[ChunkView], dict, list[TableDocGroup]]:
    """Dry-run: chạy đúng lộ trình nạp (trích xuất + chia đoạn) nhưng không ghi DB."""
    from app.core.config import settings
    from app.ingestion.loaders import load_documents
    from app.ingestion.pipeline import _chunk_records, _document_record

    views: list[ChunkView] = []
    groups: list[TableDocGroup] = []
    stats = {"documents": 0, "chunks": 0}
    for document in load_documents(data_dir):
        record = _document_record(document)
        cleaned = clean_text(document.text)
        chunk_records, _payload = _chunk_records(
            record.id, record.source_path, record.title or document.path.stem, document.text
        )
        stats["documents"] += 1
        children = [(chunk_record.id, chunk_record.text) for chunk_record in chunk_records]
        if children:
            groups.append(
                TableDocGroup(
                    ref=record.title or document.path.stem,
                    cleaned_text=cleaned,
                    children=children,
                )
            )
        for chunk_record in chunk_records:
            metadata = chunk_record.metadata or {}
            stats["chunks"] += 1
            views.append(
                ChunkView(
                    ref=chunk_record.id,
                    document_title=record.title or document.path.stem,
                    text=chunk_record.text,
                    search_text=chunk_record.search_text,
                    section_path=str(metadata.get("section_path") or ""),
                    parent_ref=str(metadata.get("parent_id") or chunk_record.id),
                    parent_text=str(metadata.get("parent_text") or chunk_record.text),
                    document_text=document.text,
                )
            )
    stats["settings"] = {
        "parent_size": settings.chunk_size,
        "child_size": settings.child_chunk_size,
        "min_child_chars": settings.min_child_chunk_chars,
    }
    return views, stats, groups


def print_report(views: list[ChunkView], findings: list[Finding], min_chars: int) -> None:
    parents = {view.parent_ref for view in views}
    by_code: dict[str, list[Finding]] = {}
    for finding in findings:
        by_code.setdefault(finding.code, []).append(finding)

    print(f"chunks={len(views)} parents={len(parents)} min_chars={min_chars}")
    if not findings:
        print("OK: không phát hiện vi phạm.")
        return
    for code in sorted(by_code):
        items = by_code[code]
        print(f"\n[{code}] {len(items)} vi phạm")
        for finding in items[:_MAX_FINDINGS_PER_CODE]:
            print(f"  - {finding.ref}: {finding.message}")
        if len(items) > _MAX_FINDINGS_PER_CODE:
            print(f"  … và {len(items) - _MAX_FINDINGS_PER_CODE} vi phạm khác")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Kiểm tra chất lượng chunk trên toàn kho (RAG-06).")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--db", action="store_true", help="Quét index trong DB (mặc định).")
    source.add_argument("--data", type=Path, help="Dry-run chunker trên thư mục tài liệu, không ghi DB.")
    parser.add_argument("--min-chars", type=int, default=DEFAULT_MIN_CHARS, help="Ngưỡng chunk ngắn (mặc định 120).")
    parser.add_argument("--strict", action="store_true", help="Trả mã 1 khi có lỗi.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.data is not None:
        backend_dir = Path(__file__).resolve().parents[1]
        data_dir = args.data if args.data.is_absolute() else (backend_dir / args.data).resolve()
        views, stats, groups = views_from_data(data_dir)
    else:
        views, stats, groups = views_from_db()

    findings = check_chunks(views, min_chars=args.min_chars)
    findings.extend(check_table_documents(groups))
    print(f"nguồn={'data/' + str(args.data) if args.data else 'db'} documents={stats['documents']}")
    print_report(views, findings, args.min_chars)
    has_errors = any(finding.is_error for finding in findings)
    if args.strict and has_errors:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
