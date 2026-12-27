"""Crawl a curated demo subset of documents from https://daotao.ptit.edu.vn/.

Outputs clean Markdown files (ready for the PTIT RAG ingestion pipeline) and
official attached PDF/DOCX documents organized by dataset folder under
``data/crawled/``, plus a ``manifest.json`` with source URLs and publish dates.

Usage (from ``backend/``):
    python -m scripts.crawl_daotao
    python -m scripts.crawl_daotao --output ../data/crawled
    python -m scripts.crawl_daotao --download-ctdt-pdf
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, NavigableString, Tag

BASE_URL = "https://daotao.ptit.edu.vn"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)

# Curated WordPress post IDs for demo (verified on daotao.ptit.edu.vn)
REGULATION_POST_IDS: list[int] = [
    3283,  # Quy chế đào tạo trình độ đại học theo tín chỉ (QĐ 838/QĐ-HV)
    3284,  # Quy định tổ chức đào tạo tiếng Anh trình độ đại học (đại trà)
    3285,  # Quy định tổ chức đào tạo tiếng Anh trình độ đại học (Chất lượng cao)
    5208,  # Quy định quản lý văn bằng, chứng chỉ (bản mới 2026-07-15)
    5970,  # Mẫu văn bằng của Học viện (2026-10-22)
    3296,  # Quy định về công tác học liệu (2023-12-08)
    4003,  # Quy chế tuyển sinh đại học của Học viện (2026-03-13)
]

# Older version of 5208 kept in a subfolder for versioning / replacement demos
VERSION_DEMO_POST_IDS: list[int] = [
    3298,  # Quy định quản lý văn bằng, chứng chỉ (bản cũ 2024-01-05)
]

ANNOUNCEMENT_POST_IDS: list[int] = [
    5998,  # Thông báo có bằng tốt nghiệp tháng 12.2026
    5996,  # Thông báo Lịch trả Chứng chỉ TOEIC quốc tế (đợt thi 29/11/2026)
    5990,  # Thông báo Lịch thi cấp chứng chỉ TOEIC quốc tế đợt thi tháng 11/2026
    5981,  # Thông báo Kế hoạch tổ chức thi Chứng chỉ TOEIC quốc tế tháng 11/2026
    5979,  # Thông báo Đăng ký học liệu tiếng Anh Course 1,2,3,3 Plus lớp riêng HK1 2026-2027
    5968,  # Thông báo lịch trả tài khoản học trực tuyến ED Course 0 & Course 0 CLC 2026-2027
    5759,  # Thông báo Tổ chức đào tạo lớp tiếng Anh bổ trợ (Course 0) khóa 2026
    5634,  # Thông báo lịch kiểm tra phân loại trình độ tiếng Anh đầu vào khóa 2026
    5627,  # Thông báo Đăng ký học liệu tiếng Anh Course 1 CLC khóa D26 HK1 2026-2027
    5446,  # Thông báo công nhận và cấp bằng tốt nghiệp tháng 8.2026
]

# Curated undergraduate program slugs (mix of Standard & High-Quality programs)
CTDT_SLUGS: list[str] = [
    "nganh-cong-nghe-thong-tin",
    "nganh-cong-nghe-thong-tin-he-clc",
    "nganh-an-toan-thong-tin-2025",
    "chuong-trinh-an-toan-thong-tin-chat-luong-cao",
    "nganh-khoa-hoc-may-tinh",
    "chuong-trinh-tri-tue-nhan-tao",
    "nganh-ky-thuat-dien-tu-vien-thong-2025",
    "nganh-marketing-2025",
]

ALLOWED_ATTACHMENT_EXTS = {".pdf", ".docx"}
SKIP_ATTACHMENT_PATTERNS = (
    "danh-sach",
    "danh_sach",
    "ds-sv",
    "ds_sv",
    "ds-thi",
    "phong-thi",
    "ket-qua-kiem-tra",
    "thong-bao-co-bang",
    "cap-bang-tot-nghiep",
    "cong-nhan-tot-nghiep",
)

# Minimum plain-text characters in a post body to emit a standalone Markdown file.
# Posts that are just a 1-2 line wrapper around an attached PDF only keep the PDF.
MIN_MARKDOWN_CHARS_WHEN_PDF_EXISTS = 450


@dataclass
class CrawledRecord:
    dataset: str
    kind: str
    title: str
    source_url: str
    published_date: str | None
    files: list[str] = field(default_factory=list)
    attachments_skipped: list[str] = field(default_factory=list)
    notes: str = ""


def clean_spaces(text: str) -> str:
    return re.sub(r"[ \t\r\f\v]+", " ", text.replace("\xa0", " ")).strip()


def normalize_inline_markdown(text: str) -> str:
    """Normalize inline spacing and punctuation without leaving WYSIWYG artifacts."""
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([,.;:!?\)])", r"\1", text)
    text = re.sub(r"(\()\s+", r"\1", text)
    return text.strip()


def slugify(text: str, max_len: int = 85) -> str:
    normalized = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    if len(slug) > max_len:
        slug = slug[:max_len].rstrip("-")
    return slug or "document"


def table_to_markdown(table: Tag) -> str:
    """Convert an HTML table to GFM Markdown, respecting rowspan and colspan."""
    grid: list[list[str]] = []
    # Track active rowspans: col_idx -> (remaining_rows, cell_text)
    spans: dict[int, tuple[int, str]] = {}

    for tr in table.find_all("tr"):
        cells = tr.find_all(["th", "td"], recursive=False)
        if not cells:
            cells = tr.find_all(["th", "td"])
        if not cells:
            continue

        row: list[str] = []
        col_idx = 0

        def fill_pending_spans() -> None:
            nonlocal col_idx
            while col_idx in spans:
                rem, val = spans[col_idx]
                row.append(val)
                if rem <= 1:
                    del spans[col_idx]
                else:
                    spans[col_idx] = (rem - 1, val)
                col_idx += 1

        for cell in cells:
            fill_pending_spans()
            cell_text = " ".join(clean_spaces(s) for s in cell.stripped_strings)
            cell_text = cell_text.replace("|", "\\|")
            try:
                rowspan = max(1, int(cell.get("rowspan") or 1))
            except ValueError:
                rowspan = 1
            try:
                colspan = max(1, int(cell.get("colspan") or 1))
            except ValueError:
                colspan = 1

            for c in range(colspan):
                val = cell_text if c == 0 else ""
                row.append(val)
                if rowspan > 1:
                    # Leave continuation cells blank or repeat key label for readability
                    spans[col_idx] = (rowspan - 1, "")
                col_idx += 1

        fill_pending_spans()
        if any(row):
            grid.append(row)

    if not grid:
        return ""

    col_count = max(len(r) for r in grid)
    padded = [r + [""] * (col_count - len(r)) for r in grid]
    header = "| " + " | ".join(padded[0]) + " |"
    sep = "| " + " | ".join(["---"] * col_count) + " |"
    body = ["| " + " | ".join(r) + " |" for r in padded[1:]]
    return "\n".join([header, sep, *body])


def inline_to_markdown(node: Tag | NavigableString) -> str:
    if isinstance(node, NavigableString):
        return str(node).replace("\xa0", " ")
    if not isinstance(node, Tag):
        return ""
    name = node.name.lower()
    if name in {"script", "style", "noscript", "svg", "iframe"}:
        return ""
    if name == "br":
        return "\n"
    inner = "".join(inline_to_markdown(child) for child in node.children)
    if name in {"strong", "b", "em", "i", "u", "span"}:
        return inner
    if name == "a":
        href = (node.get("href") or "").strip()
        label = clean_spaces(inner)
        if not label:
            return ""
        if href.startswith(("http://", "https://")) and label != href:
            return f" [{label}]({href}) "
        return f" {label} "
    return inner


def element_to_markdown(node: Tag, heading_offset: int = 0) -> str:
    blocks: list[str] = []

    def walk(el: Tag | NavigableString, list_depth: int = 0) -> None:
        if isinstance(el, NavigableString):
            txt = clean_spaces(str(el))
            if txt:
                blocks.append(txt)
            return
        if not isinstance(el, Tag):
            return
        name = el.name.lower()
        if name in {"script", "style", "noscript", "svg", "iframe", "button", "form"}:
            return
        if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            level = min(6, max(1, int(name[1]) + heading_offset))
            txt = clean_spaces(el.get_text(" ", strip=True))
            if txt:
                blocks.append(f"{'#' * level} {txt}")
            return
        if name == "table":
            md_table = table_to_markdown(el)
            if md_table:
                blocks.append(md_table)
            return
        if name in {"ul", "ol"}:
            items: list[str] = []
            for idx, li in enumerate(el.find_all("li", recursive=False), start=1):
                prefix = f"{idx}." if name == "ol" else "-"
                indent = "  " * list_depth
                nested_lists = li.find_all(["ul", "ol"], recursive=False)
                parts = []
                for child in li.children:
                    if isinstance(child, Tag) and child.name.lower() in {"ul", "ol"}:
                        continue
                    parts.append(inline_to_markdown(child))
                line = normalize_inline_markdown("".join(parts))
                if line:
                    items.append(f"{indent}{prefix} {line}")
                for nl in nested_lists:
                    sub_md = element_to_markdown(nl, heading_offset=heading_offset)
                    if sub_md:
                        for sub_line in sub_md.splitlines():
                            items.append(f"  {indent}{sub_line}")
            if items:
                blocks.append("\n".join(items))
            return
        if name in {"p", "blockquote"}:
            txt = inline_to_markdown(el)
            lines = [normalize_inline_markdown(line) for line in txt.splitlines()]
            cleaned = "\n".join(line for line in lines if line)
            if cleaned:
                if name == "blockquote":
                    cleaned = "\n".join(f"> {line}" for line in cleaned.splitlines())
                blocks.append(cleaned)
            return
        has_block_child = any(
            isinstance(c, Tag)
            and c.name.lower()
            in {"p", "div", "section", "article", "table", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"}
            for c in el.children
        )
        if has_block_child:
            for child in el.children:
                walk(child, list_depth=list_depth)
        else:
            txt = inline_to_markdown(el)
            lines = [normalize_inline_markdown(line) for line in txt.splitlines()]
            cleaned = "\n".join(line for line in lines if line)
            if cleaned:
                blocks.append(cleaned)

    walk(node)
    text = "\n\n".join(b for b in blocks if b.strip())
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_attachments(soup: BeautifulSoup, page_url: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = urljoin(page_url, (a.get("href") or "").strip())
        parsed = urlparse(href)
        ext = Path(parsed.path).suffix.lower()
        if ext in ALLOWED_ATTACHMENT_EXTS and href not in seen:
            seen.add(href)
            label = clean_spaces(a.get_text(" ", strip=True))
            found.append((label, href))
    return found


def should_skip_attachment(url: str, label: str, allow_lists: bool = False) -> bool:
    if allow_lists:
        return False
    haystack = f"{slugify(label)} {url.lower()}"
    return any(pat in haystack for pat in SKIP_ATTACHMENT_PATTERNS)


def download_file(client: httpx.Client, url: str, dest: Path) -> Path | None:
    resp = client.get(url)
    resp.raise_for_status()
    content = resp.content
    if len(content) < 512:
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)
    return dest


def format_markdown_doc(
    *,
    title: str,
    source_url: str,
    published_date: str | None,
    category: str,
    body_markdown: str,
    attachments: Iterable[tuple[str, str]] = (),
) -> str:
    header_lines = [
        f"# {title}",
        "",
        f"- **Nguồn:** {source_url}",
        f"- **Nhóm tài liệu:** {category}",
    ]
    if published_date:
        header_lines.append(f"- **Ngày đăng:** {published_date}")
    header_lines.extend(["", "---", "", body_markdown.strip()])
    att_list = list(attachments)
    if att_list:
        header_lines.extend(["", "## Tài liệu đính kèm", ""])
        for label, url in att_list:
            header_lines.append(f"- [{label or Path(urlparse(url).path).name}]({url})")
    return "\n".join(header_lines).strip() + "\n"


def crawl_wp_post(
    client: httpx.Client,
    post_id: int,
    *,
    dataset: str,
    out_dir: Path,
    category_label: str,
    root_dir: Path,
    download_attachments: bool = True,
    allow_list_attachments: bool = False,
) -> CrawledRecord:
    resp = client.get(f"{BASE_URL}/wp-json/wp/v2/posts/{post_id}")
    resp.raise_for_status()
    data = resp.json()

    title = clean_spaces(html_lib.unescape((data.get("title") or {}).get("rendered") or f"Post {post_id}"))
    source_url = data.get("link") or f"{BASE_URL}/?p={post_id}"
    published_date = (data.get("date") or "")[:10] or None
    content_html = (data.get("content") or {}).get("rendered") or ""

    soup = BeautifulSoup(content_html, "html.parser")
    attachments = extract_attachments(soup, source_url)
    body_md = element_to_markdown(soup, heading_offset=1)
    plain_text_len = len(clean_spaces(soup.get_text(" ", strip=True)))

    base_slug = slugify(title)
    date_prefix = f"{published_date}_" if published_date else ""
    record = CrawledRecord(
        dataset=dataset,
        kind="wp_post",
        title=title,
        source_url=source_url,
        published_date=published_date,
    )

    downloaded_attachments: list[tuple[str, str]] = []
    if download_attachments:
        for idx, (label, att_url) in enumerate(attachments, start=1):
            if should_skip_attachment(att_url, label, allow_lists=allow_list_attachments):
                record.attachments_skipped.append(att_url)
                continue
            ext = Path(urlparse(att_url).path).suffix.lower() or ".pdf"
            suffix = f"-{idx}" if len(attachments) > 1 else ""
            att_path = out_dir / f"{date_prefix}{base_slug}{suffix}{ext}"
            try:
                saved = download_file(client, att_url, att_path)
                if saved is not None:
                    record.files.append(saved.relative_to(root_dir).as_posix())
                    downloaded_attachments.append((label, att_url))
            except Exception as exc:
                record.notes += f"Attachment download failed ({att_url}): {exc}; "
    else:
        record.attachments_skipped.extend(url for _, url in attachments)

    # Save Markdown when the post itself has substantive text (or has no downloaded PDF)
    should_save_md = (
        not downloaded_attachments or plain_text_len >= MIN_MARKDOWN_CHARS_WHEN_PDF_EXISTS
    )
    if should_save_md and body_md:
        md_content = format_markdown_doc(
            title=title,
            source_url=source_url,
            published_date=published_date,
            category=category_label,
            body_markdown=body_md,
            attachments=attachments,
        )
        md_path = out_dir / f"{date_prefix}{base_slug}.md"
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(md_content, encoding="utf-8")
        record.files.insert(0, md_path.relative_to(root_dir).as_posix())
    elif downloaded_attachments:
        record.notes += "Short wrapper post skipped .md; official attached document downloaded."

    return record


def _pair_credit_courses(lines: list[str]) -> list[str]:
    """Pair lines like ['3 tín chỉ', 'Giải tích 1'] into ['Giải tích 1 (3 tín chỉ)']."""
    credit_re = re.compile(r"^\d+(?:[.,]\d+)?\s*tín\s*chỉ$", re.IGNORECASE)
    result: list[str] = []
    i = 0
    while i < len(lines):
        cur = clean_spaces(lines[i])
        if not cur:
            i += 1
            continue
        if credit_re.match(cur) and i + 1 < len(lines):
            nxt = clean_spaces(lines[i + 1])
            if nxt and not credit_re.match(nxt):
                result.append(f"{nxt} ({cur})")
                i += 2
                continue
        result.append(cur)
        i += 1
    return result


def parse_ctdt_curriculum(section: Tag) -> str:
    """Convert the #cau_truc_chuong_trinh tab structure into readable Markdown."""
    lines: list[str] = ["## Cấu trúc chương trình"]

    spec_tabs: list[str] = []
    for ul in section.find_all("ul", recursive=True):
        tab_links = [
            clean_spaces(li.get_text(" ", strip=True))
            for li in ul.find_all("li", recursive=False)
            if li.get_text(strip=True)
        ]
        if tab_links and not any(t.lower().startswith(("học kỳ", "kỳ ")) for t in tab_links):
            spec_tabs = tab_links
            break

    tab_contents = section.select("div.tab-content")
    if not tab_contents:
        return element_to_markdown(section, heading_offset=1)

    for spec_idx, tab_div in enumerate(tab_contents):
        spec_name = spec_tabs[spec_idx] if spec_idx < len(spec_tabs) else f"Định hướng / Chuyên ngành {spec_idx + 1}"
        lines.append(f"\n### {spec_name}")

        sem_labels: list[str] = []
        for ul in tab_div.find_all("ul", recursive=True):
            lbls = [
                clean_spaces(li.get_text(" ", strip=True))
                for li in ul.find_all("li", recursive=False)
                if li.get_text(strip=True)
            ]
            if lbls and any("kỳ" in t.lower() or "năm" in t.lower() for t in lbls):
                sem_labels = lbls
                break

        sem_divs = tab_div.select("div.current-tab")
        if not sem_divs:
            fallback = element_to_markdown(tab_div, heading_offset=2)
            if fallback:
                lines.append(fallback)
            continue

        for sem_idx, sem_div in enumerate(sem_divs):
            sem_title = sem_labels[sem_idx] if sem_idx < len(sem_labels) else f"Học kỳ {sem_idx + 1}"
            lines.append(f"\n#### {sem_title}")

            elective_blocks: list[list[str]] = []
            for pop in sem_div.select(".popover"):
                pop_lines = [clean_spaces(l) for l in pop.get_text("\n").splitlines() if clean_spaces(l)]
                # Strip the popover title "Các học phần tự chọn"
                pop_lines = [l for l in pop_lines if l.lower() != "các học phần tự chọn"]
                paired = _pair_credit_courses(pop_lines)
                # Deduplicate while preserving order
                deduped = list(dict.fromkeys(paired))
                if deduped:
                    elective_blocks.append(deduped)
                pop.decompose()

            raw_lines = [clean_spaces(l) for l in sem_div.get_text("\n").splitlines() if clean_spaces(l)]
            # Drop repeated semester header line (e.g. "Học kỳ 1")
            if raw_lines and raw_lines[0].lower() == sem_title.lower():
                raw_lines = raw_lines[1:]
            courses = _pair_credit_courses(raw_lines)

            for c in courses:
                lines.append(f"- {c}")
            for eb in elective_blocks:
                lines.append("- **Các học phần tự chọn:**")
                for item in eb:
                    lines.append(f"  - {item}")

    return "\n".join(lines).strip()


def crawl_ctdt_page(
    client: httpx.Client,
    slug: str,
    *,
    dataset: str,
    out_dir: Path,
    root_dir: Path,
    download_pdf: bool = False,
) -> CrawledRecord:
    url = f"{BASE_URL}/chuong-trinh-dao-tao/{slug}/"
    resp = client.get(url)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    h1 = soup.find("h1")
    title = clean_spaces(h1.get_text(" ", strip=True)) if h1 else slug

    meta_pairs: list[tuple[str, str]] = []
    meta_keys = ("Mã ngành", "Thời gian học", "Kỳ nhập học", "Cơ sở", "Trình độ đào tạo", "Loại hình đào tạo")
    body_text_lines = [clean_spaces(line) for line in soup.get_text("\n").splitlines() if clean_spaces(line)]
    for i, line in enumerate(body_text_lines[:-1]):
        if line in meta_keys:
            val = body_text_lines[i + 1]
            if val not in meta_keys and (line, val) not in meta_pairs:
                meta_pairs.append((line, val))

    section_specs = [
        ("tong_quan", "Tổng quan"),
        ("chuan_dau_ra", "Chuẩn đầu ra"),
        ("cau_truc_chuong_trinh", "Cấu trúc chương trình"),
        ("nghe_nghiep", "Cơ hội nghề nghiệp"),
        ("hoc_phi", "Học phí"),
        ("dieu_kien_tuyen_sinh", "Điều kiện tuyển sinh"),
        ("quy_trinh_nhap_hoc", "Quy trình nhập học"),
    ]

    md_parts: list[str] = []
    if meta_pairs:
        table_lines = [
            "## Thông tin chung",
            "",
            "| Thông tin | Giá trị |",
            "| --- | --- |",
            *[f"| {k} | {v.replace('|', '/')} |" for k, v in meta_pairs],
        ]
        md_parts.append("\n".join(table_lines))

    for sec_id, sec_title in section_specs:
        sec = soup.find("section", id=sec_id)
        if not sec:
            continue
        if sec_id == "cau_truc_chuong_trinh":
            md_parts.append(parse_ctdt_curriculum(sec))
        else:
            first_h = sec.find(["h2", "h3", "h4"])
            if first_h and clean_spaces(first_h.get_text(" ", strip=True)).lower() == sec_title.lower():
                first_h.decompose()
            content = element_to_markdown(sec, heading_offset=1)
            if content:
                md_parts.append(f"## {sec_title}\n\n{content}")

    attachments = extract_attachments(soup, url)

    body_md = "\n\n".join(p for p in md_parts if p.strip())
    full_md = format_markdown_doc(
        title=f"Chương trình đào tạo: {title}",
        source_url=url,
        published_date=None,
        category="Chương trình đào tạo Đại học chính quy",
        body_markdown=body_md,
        attachments=attachments,
    )

    md_path = out_dir / f"ctdt_{slug}.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(full_md, encoding="utf-8")

    record = CrawledRecord(
        dataset=dataset,
        kind="ctdt_page",
        title=title,
        source_url=url,
        published_date=None,
        files=[md_path.relative_to(root_dir).as_posix()],
    )

    if download_pdf:
        for idx, (label, att_url) in enumerate(attachments, start=1):
            ext = Path(urlparse(att_url).path).suffix.lower() or ".pdf"
            suffix = f"-{idx}" if len(attachments) > 1 else ""
            att_path = out_dir / f"ctdt_{slug}{suffix}{ext}"
            try:
                saved = download_file(client, att_url, att_path)
                if saved is not None:
                    record.files.append(saved.relative_to(root_dir).as_posix())
            except Exception as exc:
                record.notes += f"PDF download failed ({att_url}): {exc}; "

    return record


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Crawl demo documents from daotao.ptit.edu.vn")
    default_out = Path(__file__).resolve().parents[2] / "data" / "crawled"
    parser.add_argument("--output", type=Path, default=default_out, help="Output root directory")
    parser.add_argument(
        "--download-ctdt-pdf",
        action="store_true",
        help="Also download full PDF attachments linked on CTDT pages",
    )
    parser.add_argument(
        "--download-announcement-pdf",
        action="store_true",
        help="Also download scanned PDF attachments on announcement posts",
    )
    args = parser.parse_args()

    out_root: Path = args.output.resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    records: list[CrawledRecord] = []

    with httpx.Client(
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        timeout=30.0,
    ) as client:
        print("1/4 Crawling Quy chế - Quy định (hiện hành)...")
        reg_dir = out_root / "quy-che-quy-dinh"
        for pid in REGULATION_POST_IDS:
            rec = crawl_wp_post(
                client,
                pid,
                dataset="quy-che-quy-dinh",
                out_dir=reg_dir,
                category_label="Quy chế - Quy định đào tạo",
                root_dir=out_root,
                allow_list_attachments=True,
            )
            records.append(rec)
            print(f"  [OK] #{pid} {rec.title} -> {rec.files}")

        print("\n2/4 Crawling bản cũ cho kịch bản demo cập nhật phiên bản...")
        ver_dir = out_root / "quy-che-quy-dinh" / "version-demo-old"
        for pid in VERSION_DEMO_POST_IDS:
            rec = crawl_wp_post(
                client,
                pid,
                dataset="quy-che-quy-dinh-old",
                out_dir=ver_dir,
                category_label="Quy chế - Quy định (Bản cũ phục vụ demo cập nhật phiên bản)",
                root_dir=out_root,
                allow_list_attachments=True,
            )
            records.append(rec)
            print(f"  [OK] #{pid} {rec.title} -> {rec.files}")

        print("\n3/4 Crawling Thông báo học vụ & Lịch thi gần nhất...")
        ann_dir = out_root / "thong-bao-hoc-vu"
        for pid in ANNOUNCEMENT_POST_IDS:
            rec = crawl_wp_post(
                client,
                pid,
                dataset="thong-bao-hoc-vu",
                out_dir=ann_dir,
                category_label="Thông báo học vụ & Lịch thi",
                root_dir=out_root,
                download_attachments=args.download_announcement_pdf,
                allow_list_attachments=False,
            )
            records.append(rec)
            print(f"  [OK] #{pid} {rec.title} -> {rec.files}")

        print("\n4/4 Crawling Chương trình đào tạo đại học tiêu biểu...")
        ctdt_dir = out_root / "chuong-trinh-dao-tao"
        for slug in CTDT_SLUGS:
            rec = crawl_ctdt_page(
                client,
                slug,
                dataset="chuong-trinh-dao-tao",
                out_dir=ctdt_dir,
                root_dir=out_root,
                download_pdf=args.download_ctdt_pdf,
            )
            records.append(rec)
            print(f"  [OK] {slug} ({rec.title}) -> {rec.files}")

    manifest = {
        "source": BASE_URL,
        "crawled_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_items": len(records),
        "total_files": sum(len(r.files) for r in records),
        "records": [asdict(r) for r in records],
    }
    manifest_path = out_root / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"\nDone! Saved {manifest['total_files']} files from {manifest['total_items']} items "
        f"into {out_root}\nManifest: {manifest_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
