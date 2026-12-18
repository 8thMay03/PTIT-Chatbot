"""Multi-portal PTIT crawler (Priority 1 + Priority 2) for PTIT RAG Chatbot.

Crawls official student-facing documents across PTIT's WordPress ecosystem:
- daotao.ptit.edu.vn (new Dec-2026 regulations + full Vietnamese undergraduate CTDT)
- giaovu.ptit.edu.vn (exam schedules, tuition collection, course registration, English exemption,
  internship/graduation, KKHT scholarship, FAQ)
- student.ptit.edu.vn (official CTSV/One-stop/Scholarship/Campus-culture PDFs, tuition exemptions,
  supplementary tuition fee decisions, BHYT, training points, student forms & guides)
- ptit.edu.vn (2026-2027 tuition fee decision QD 1462, exam review/eligibility/CDR English from TTKT,
  S-Link training points, PTIT email guide, department contact directory)
- lib.ptit.edu.vn (library regulations and usage guide)

Outputs clean Markdown and official PDF/DOCX files organized by knowledge group under
``data/crawled/`` and writes ``manifest_extended.json`` (plus updates ``manifest.json``
without removing previously crawled records).

Usage (from ``backend/``):
    python -m scripts.crawl_ptit
    python -m scripts.crawl_ptit --output ../data/crawled
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from scripts.crawl_daotao import (
    ALLOWED_ATTACHMENT_EXTS,
    CTDT_SLUGS as EXISTING_CTDT_SLUGS,
    MIN_MARKDOWN_CHARS_WHEN_PDF_EXISTS,
    USER_AGENT,
    clean_spaces,
    crawl_ctdt_page,
    download_file,
    element_to_markdown,
    extract_attachments,
    format_markdown_doc,
    slugify,
)

# Skip attachments containing student personal lists (PII) or advisor-only guides.
EXTENDED_SKIP_PATTERNS = (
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
    "dssv",
    "cshcm",
    "hdsd-cvht",
    "hdsd_drl_can-su",
    "mau-don-sinh-vien.doc",  # legacy .doc unsupported by Docling
)


@dataclass
class ExtendedRecord:
    dataset: str
    priority: int
    portal: str
    kind: str
    title: str
    source_url: str
    published_date: str | None
    expiry_date: str | None = None
    audience: str = "Đại học chính quy - Cơ sở phía Bắc"
    files: list[str] = field(default_factory=list)
    attachments_skipped: list[str] = field(default_factory=list)
    notes: str = ""


@dataclass(frozen=True)
class WpPostTarget:
    portal: str
    post_id: int
    dataset: str
    category_label: str
    priority: int
    endpoint: str = "posts"
    download_attachments: bool = True
    allow_list_attachments: bool = False
    expiry_date: str | None = None
    audience: str = "Đại học chính quy - Cơ sở phía Bắc"


@dataclass(frozen=True)
class DirectPdfTarget:
    portal: str
    title: str
    pdf_url: str
    source_url: str
    published_date: str
    dataset: str
    priority: int
    filename: str
    audience: str = "Đại học chính quy - Cơ sở phía Bắc"


@dataclass(frozen=True)
class HtmlPageTarget:
    portal: str
    url: str
    title: str
    dataset: str
    category_label: str
    priority: int
    filename: str
    selector: str
    published_date: str | None = None
    audience: str = "Đại học chính quy - Cơ sở phía Bắc"


# ---------------------------------------------------------------------------
# Priority 1 + Priority 2 Curated Targets (verified 2026-12-16)
# ---------------------------------------------------------------------------

WP_POST_TARGETS: list[WpPostTarget] = [
    # === PRIORITY 1 ===
    # 1. daotao.ptit.edu.vn — 3 new regulations published 2026-12-14
    WpPostTarget(
        portal="https://daotao.ptit.edu.vn",
        post_id=6068,
        dataset="quy-che-quy-dinh",
        category_label="Quy chế - Quy định đào tạo",
        priority=1,
        allow_list_attachments=True,
    ),
    WpPostTarget(
        portal="https://daotao.ptit.edu.vn",
        post_id=6071,
        dataset="quy-che-quy-dinh",
        category_label="Quy chế - Quy định đào tạo",
        priority=1,
        allow_list_attachments=True,
    ),
    WpPostTarget(
        portal="https://daotao.ptit.edu.vn",
        post_id=6074,
        dataset="quy-che-quy-dinh",
        category_label="Quy chế - Quy định đào tạo",
        priority=1,
        allow_list_attachments=True,
    ),
    # 2. Học phí (ptit.edu.vn + giaovu + student)
    WpPostTarget(
        portal="https://ptit.edu.vn",
        post_id=41449,
        dataset="hoc-phi",
        category_label="Học phí",
        priority=1,
        allow_list_attachments=True,
        audience="Đại học chính quy - Năm học 2026-2027",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33656,
        dataset="hoc-phi",
        category_label="Học phí",
        priority=1,
        expiry_date="2027-01-31",
        audience="Đại học chính quy đại trà - Cơ sở Hà Nội (HK1 2026-2027)",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33725,
        dataset="hoc-phi",
        category_label="Học phí",
        priority=1,
        expiry_date="2027-01-31",
        audience="Đại học chính quy - Cơ sở Hà Nội (HK1 2026-2027)",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33766,
        dataset="hoc-phi",
        category_label="Học phí",
        priority=1,
        expiry_date="2027-01-31",
        audience="Đại học chính quy - Cơ sở Hà Nội (HK1 2026-2027)",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33444,
        dataset="hoc-phi",
        category_label="Học phí",
        priority=1,
        expiry_date="2026-09-30",
        audience="Đại học chính quy - Học kỳ hè 2025-2026",
    ),
    WpPostTarget(
        portal="https://student.ptit.edu.vn",
        post_id=33455,
        dataset="hoc-phi",
        category_label="Học phí - Miễn giảm học phí",
        priority=1,
        allow_list_attachments=True,
        expiry_date="2027-01-31",
        audience="Đại học chính quy - HK1 2026-2027",
    ),
    # 3. Lịch thi & Khảo thí (giaovu + ptit.edu.vn/ttkt)
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33819,
        dataset="lich-thi-khao-thi",
        category_label="Lịch thi & Khảo thí",
        priority=1,
        expiry_date="2027-02-28",
        audience="Đại học chính quy khóa 2026 (HK1 2026-2027)",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33720,
        dataset="lich-thi-khao-thi",
        category_label="Lịch thi & Khảo thí",
        priority=1,
        expiry_date="2027-02-28",
        audience="Đại học chính quy khóa 2023, 2024, 2025 (HK1 2026-2027)",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33821,
        dataset="lich-thi-khao-thi",
        category_label="Lịch thi & Khảo thí",
        priority=1,
        expiry_date="2026-12-31",
        audience="Đại học chính quy khóa 2026 - Đợt 3 GDQP-AN",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33580,
        dataset="lich-thi-khao-thi",
        category_label="Lịch thi & Khảo thí",
        priority=1,
        expiry_date="2026-10-31",
        audience="Đại học chính quy - Thi lần 2 HK2 & kỳ hè 2025-2026",
    ),
    WpPostTarget(
        portal="https://ptit.edu.vn",
        post_id=44677,
        dataset="lich-thi-khao-thi",
        category_label="Lịch thi & Khảo thí",
        priority=1,
        expiry_date="2027-01-31",
        audience="Đại học chính quy - Phúc khảo HK1 2026-2027",
    ),
    WpPostTarget(
        portal="https://ptit.edu.vn",
        post_id=44558,
        dataset="lich-thi-khao-thi",
        category_label="Lịch thi & Khảo thí",
        priority=1,
        download_attachments=False,  # identical PDF already saved under hoc-phi #33766
        expiry_date="2027-02-28",
        audience="Đại học chính quy - Điều kiện dự thi HK1 2026-2027",
    ),
    WpPostTarget(
        portal="https://ptit.edu.vn",
        post_id=38965,
        dataset="lich-thi-khao-thi",
        category_label="Lịch thi & Khảo thí",
        priority=1,
        audience="Đại học chính quy - Xác nhận học phí vào phòng thi",
    ),
    WpPostTarget(
        portal="https://ptit.edu.vn",
        post_id=44579,
        dataset="lich-thi-khao-thi",
        category_label="Lịch thi & Khảo thí",
        priority=1,
        expiry_date="2027-01-31",
        audience="Đại học - Cơ sở phía Bắc (Thi CĐR Tiếng Anh Đợt 3/2026)",
    ),
    # 4. Thủ tục hành chính & Biểu mẫu sinh viên (student ova_doc)
    WpPostTarget(
        portal="https://student.ptit.edu.vn",
        post_id=32287,
        endpoint="ova_doc",
        dataset="thong-bao-hoc-vu",
        category_label="Thủ tục hành chính & Biểu mẫu sinh viên",
        priority=1,
        download_attachments=False,  # body has full text; attachment is legacy .doc
    ),
    WpPostTarget(
        portal="https://student.ptit.edu.vn",
        post_id=32593,
        endpoint="ova_doc",
        dataset="thong-bao-hoc-vu",
        category_label="Thủ tục hành chính & Biểu mẫu sinh viên",
        priority=1,
        allow_list_attachments=True,
    ),
    # === PRIORITY 2 ===
    # 5. Học vụ & Kế hoạch đào tạo (giaovu)
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=32990,
        dataset="thong-bao-hoc-vu",
        category_label="Thông báo học vụ & Kế hoạch đào tạo",
        priority=2,
        allow_list_attachments=True,
        audience="Đại học chính quy - Năm học 2025-2026",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33790,
        dataset="thong-bao-hoc-vu",
        category_label="Thông báo học vụ & Đăng ký học phần",
        priority=2,
        expiry_date="2027-02-28",
        audience="Đại học chính quy khóa 2024, 2025, 2026 - Học vượt HK2 2026-2027",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33728,
        dataset="thong-bao-hoc-vu",
        category_label="Thông báo học vụ & Đăng ký học phần",
        priority=2,
        expiry_date="2027-02-28",
        audience="Đại học chính quy - Đăng ký môn học HK2 2026-2027",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33615,
        dataset="thong-bao-hoc-vu",
        category_label="Thông báo học vụ & Đăng ký học phần",
        priority=2,
        expiry_date="2027-01-31",
        audience="Đại học chính quy - Học lại, cải thiện lớp riêng HK1 2026-2027",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33759,
        dataset="thong-bao-hoc-vu",
        category_label="Thông báo học vụ & Chuẩn đầu ra Tiếng Anh",
        priority=2,
        expiry_date="2027-02-28",
        audience="Đại học chính quy - Miễn học miễn thi & CĐR Tiếng Anh HK2 2026-2027",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33532,
        dataset="thong-bao-hoc-vu",
        category_label="Thông báo học vụ & Chuẩn đầu ra Tiếng Anh",
        priority=2,
        expiry_date="2026-12-31",
        audience="Đại học chính quy khóa 2026 - Chương trình Chất lượng cao",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33685,
        dataset="thong-bao-hoc-vu",
        category_label="Thông báo học vụ & Thực tập - Tốt nghiệp",
        priority=2,
        expiry_date="2027-06-30",
        audience="Đại học chính quy khóa 2023-2027 (Khối Kinh tế, TT, Báo chí, Cử nhân CNTT)",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33273,
        dataset="thong-bao-hoc-vu",
        category_label="Thông báo học vụ & Thực tập - Tốt nghiệp",
        priority=2,
        expiry_date="2027-06-30",
        audience="Đại học chính quy khóa 2022-2027 (Khối Kỹ thuật)",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33627,
        dataset="thong-bao-hoc-vu",
        category_label="Thông báo học vụ & Thực tập - Tốt nghiệp",
        priority=2,
        audience="Đại học chính quy - Nhận GCNTN tạm thời, bảng điểm toàn khóa",
    ),
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33806,
        dataset="thong-bao-hoc-vu",
        category_label="Thông báo học vụ & Thực tập - Tốt nghiệp",
        priority=2,
        audience="Đại học chính quy - Cấp bằng tốt nghiệp đợt 09/2026",
    ),
    # 6. Đời sống sinh viên (Học bổng, BHYT, Điểm rèn luyện, SHCD)
    WpPostTarget(
        portal="https://giaovu.ptit.edu.vn",
        post_id=33809,
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Học bổng",
        priority=2,
        audience="Đại học chính quy - Học bổng KKHT HK2 2025-2026",
    ),
    WpPostTarget(
        portal="https://student.ptit.edu.vn",
        post_id=33537,
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Học bổng",
        priority=2,
        audience="Đại học chính quy - Học bổng Nghị định 179/2026/NĐ-CP",
    ),
    WpPostTarget(
        portal="https://student.ptit.edu.vn",
        post_id=33371,
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Học bổng",
        priority=2,
        audience="Đại học chính quy - 20 CTĐT dự kiến hưởng học bổng NĐ 179",
    ),
    WpPostTarget(
        portal="https://student.ptit.edu.vn",
        post_id=33528,
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Bảo hiểm y tế",
        priority=2,
        allow_list_attachments=True,
        expiry_date="2027-02-28",
        audience="Đại học chính quy khóa 2023, 2024, 2025 - BHYT năm 2027",
    ),
    WpPostTarget(
        portal="https://student.ptit.edu.vn",
        post_id=33493,
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Bảo hiểm y tế",
        priority=2,
        allow_list_attachments=True,
        expiry_date="2027-01-31",
        audience="Đại học chính quy khóa 2026 - Gia hạn thẻ BHYT 2026-2027",
    ),
    WpPostTarget(
        portal="https://student.ptit.edu.vn",
        post_id=33487,
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Bảo hiểm",
        priority=2,
        allow_list_attachments=True,
        expiry_date="2027-01-31",
        audience="Đại học chính quy - Bảo hiểm thân thể tự nguyện",
    ),
    WpPostTarget(
        portal="https://student.ptit.edu.vn",
        post_id=33447,
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Sinh hoạt công dân",
        priority=2,
        allow_list_attachments=True,
        audience="Đại học chính quy khóa 2026 - Tuần sinh hoạt công dân đầu khóa",
    ),
    WpPostTarget(
        portal="https://student.ptit.edu.vn",
        post_id=33401,
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Điểm rèn luyện",
        priority=2,
        download_attachments=True,
        audience="Đại học chính quy - Đánh giá kết quả rèn luyện 2025-2026",
    ),
    WpPostTarget(
        portal="https://ptit.edu.vn",
        post_id=40108,
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Điểm rèn luyện",
        priority=2,
        allow_list_attachments=True,
        audience="Đại học chính quy - Đánh giá kết quả rèn luyện trên PTIT S-Link",
    ),
    # 7. Tuyển sinh ĐHCQ & Học bổng đầu vào (tuyensinh.ptit.edu.vn)
    WpPostTarget(
        portal="https://tuyensinh.ptit.edu.vn",
        post_id=5328,
        dataset="quy-che-quy-dinh",
        category_label="Quy chế - Quy định tuyển sinh",
        priority=2,
        allow_list_attachments=True,
        audience="Thí sinh & Tân sinh viên Đại học chính quy năm 2026",
    ),
    WpPostTarget(
        portal="https://tuyensinh.ptit.edu.vn",
        post_id=5332,
        dataset="tuyen-sinh",
        category_label="Tuyển sinh Đại học chính quy",
        priority=2,
        allow_list_attachments=True,
        audience="Tuyển sinh Đại học chính quy năm 2026",
    ),
    WpPostTarget(
        portal="https://tuyensinh.ptit.edu.vn",
        post_id=4889,
        dataset="tuyen-sinh",
        category_label="Tuyển sinh Đại học chính quy",
        priority=2,
        audience="Tuyển sinh Đại học chính quy năm 2026",
    ),
    WpPostTarget(
        portal="https://tuyensinh.ptit.edu.vn",
        post_id=5763,
        dataset="tuyen-sinh",
        category_label="Tuyển sinh Đại học chính quy",
        priority=2,
        allow_list_attachments=True,
        audience="Tuyển sinh Đại học chính quy năm 2026",
    ),
    WpPostTarget(
        portal="https://tuyensinh.ptit.edu.vn",
        post_id=5814,
        dataset="tuyen-sinh",
        category_label="Tuyển sinh Đại học chính quy - Điểm chuẩn",
        priority=2,
        audience="Tuyển sinh Đại học chính quy năm 2026 (BVH & BVS)",
    ),
    WpPostTarget(
        portal="https://tuyensinh.ptit.edu.vn",
        post_id=5853,
        dataset="tuyen-sinh",
        category_label="Tuyển sinh Đại học chính quy - Nhập học",
        priority=2,
        allow_list_attachments=True,
        audience="Tân sinh viên Đại học chính quy khóa 2026 - Cơ sở phía Bắc (BVH)",
    ),
]

# Official PDF documents stored via WordPress media on student.ptit.edu.vn
DIRECT_PDF_TARGETS: list[DirectPdfTarget] = [
    DirectPdfTarget(
        portal="https://student.ptit.edu.vn",
        title="Quy định Công tác sinh viên trình độ Đại học hình thức chính quy (QĐ 589/QĐ-HV)",
        pdf_url="https://student.ptit.edu.vn/wp-content/uploads/sites/29/2025/02/589.QD-ve-CTSV-2023.pdf",
        source_url="https://student.ptit.edu.vn/quy-che-quy-dinh/quy-dinh-cong-tac-sinh-vien-trinh-do-dai-hoc-hinh-thuc-chinh-quy-tai-hoc-vien-cong-nghe-buu-chinh-vien-thong/",
        published_date="2025-02-24",
        dataset="quy-che-quy-dinh",
        priority=1,
        filename="2025-02-24_qd-589-quy-dinh-cong-tac-sinh-vien-dhcq.pdf",
    ),
    DirectPdfTarget(
        portal="https://student.ptit.edu.vn",
        title="Quy định tiếp nhận hồ sơ và giải quyết thủ tục hành chính tại Bộ phận giao dịch một cửa (QĐ 815/QĐ-HV)",
        pdf_url="https://student.ptit.edu.vn/wp-content/uploads/sites/29/2025/02/815.qd-tiep-nhan-va-giai-quyet-TTHC-tai-vp-1-cua.pdf",
        source_url="https://student.ptit.edu.vn/quy-che-quy-dinh/quy-dinh-tiep-nhan-ho-so-va-giai-quyet-thu-tuc-hanh-chinh-tai-bo-phan-giao-dich-mot-cua/",
        published_date="2025-02-24",
        dataset="quy-che-quy-dinh",
        priority=1,
        filename="2025-02-24_qd-815-quy-dinh-giao-dich-mot-cua.pdf",
    ),
    DirectPdfTarget(
        portal="https://student.ptit.edu.vn",
        title="Quy định về tạo lập, quản lý và sử dụng Quỹ học bổng và hỗ trợ người học (QĐ 1440/QĐ-HV)",
        pdf_url="https://student.ptit.edu.vn/wp-content/uploads/sites/29/2025/02/1440.qd-quy-hoc-bong13.8.24.pdf",
        source_url="https://student.ptit.edu.vn/quy-che-quy-dinh/quy-dinh-ve-tao-lap-quan-ly-va-su-dung-quy-hoc-bong-va-ho-tro-nguoi-hoc-tai-hoc-vien-cong-nghe-buu-chinh-vien-thong/",
        published_date="2025-02-24",
        dataset="quy-che-quy-dinh",
        priority=1,
        filename="2025-02-24_qd-1440-quy-dinh-quy-hoc-bong-va-ho-tro-nguoi-hoc.pdf",
    ),
    DirectPdfTarget(
        portal="https://student.ptit.edu.vn",
        title="Quyết định sửa đổi, bổ sung QĐ 1440/QĐ-HV về Quỹ học bổng và hỗ trợ người học (QĐ 2153/QĐ-HV)",
        pdf_url="https://student.ptit.edu.vn/wp-content/uploads/sites/29/2025/02/2153-QD-sua-doi-1440.pdf",
        source_url="https://student.ptit.edu.vn/quy-che-quy-dinh/quuey-dinh-ve-viec-sua-doi-bo-sung-mot-so-dieu-khoan-cua-quyet-dinh-so-1440-qd-hv-ngay-13-8-2024-cua-giam-doc-hoc-vien-ve-viec-ban-hanhquy-dinh-ve-tao-lap-quan-ly-va-su-dung-quy-hoc-bong-va-ho-tro/",
        published_date="2025-02-24",
        dataset="quy-che-quy-dinh",
        priority=1,
        filename="2025-02-24_qd-2153-sua-doi-bo-sung-qd-1440-quy-hoc-bong.pdf",
    ),
    DirectPdfTarget(
        portal="https://student.ptit.edu.vn",
        title="Quy định về văn hóa học đường và chuẩn mực ứng xử của người học (QĐ 191/QĐ-HV)",
        pdf_url="https://student.ptit.edu.vn/wp-content/uploads/sites/29/2025/04/191.QD-Van-hoa-hoc-duong-2023.pdf",
        source_url="https://student.ptit.edu.vn/quy-che-quy-dinh/quy-dinh-ve-van-hoa-hoc-duong-va-chuan-muc-ung-xu-cua-nguoi-hoc/",
        published_date="2025-04-02",
        dataset="quy-che-quy-dinh",
        priority=1,
        filename="2025-04-02_qd-191-quy-dinh-van-hoa-hoc-duong.pdf",
    ),
    DirectPdfTarget(
        portal="https://student.ptit.edu.vn",
        title="Quyết định 2499/QĐ-HV bổ sung mức thu học phí năm học 2026-2027",
        pdf_url="https://student.ptit.edu.vn/wp-content/uploads/sites/29/2026/09/2026_2499_QD-bo-sung-muc-thu-2026-2027.pdf",
        source_url="https://student.ptit.edu.vn/?p=33461",
        published_date="2026-09-15",
        dataset="hoc-phi",
        priority=1,
        filename="2026-09-15_qd-2499-bo-sung-muc-thu-hoc-phi-2026-2027.pdf",
        audience="Đại học chính quy - Năm học 2026-2027",
    ),
    DirectPdfTarget(
        portal="https://student.ptit.edu.vn",
        title="Quyết định 2500/QĐ-HV quy định mức thu hỗ trợ đào tạo năm học 2026-2027",
        pdf_url="https://student.ptit.edu.vn/wp-content/uploads/sites/29/2026/09/2026_2500_QD-muc-thu-ho-tro-dao-tao.pdf",
        source_url="https://student.ptit.edu.vn/?p=33465",
        published_date="2026-09-15",
        dataset="hoc-phi",
        priority=1,
        filename="2026-09-15_qd-2500-muc-thu-ho-tro-dao-tao-2026-2027.pdf",
        audience="Đại học chính quy - Năm học 2026-2027",
    ),
]

# Static / Elementor pages (FAQ, Email guide, Library, Department contacts)
HTML_PAGE_TARGETS: list[HtmlPageTarget] = [
    HtmlPageTarget(
        portal="https://giaovu.ptit.edu.vn",
        url="https://giaovu.ptit.edu.vn/quy-che-quy-dinh/cau-hoi-thuong-gap/",
        title="Câu hỏi thường gặp (FAQ) — Cổng thông tin Giáo vụ PTIT",
        dataset="faq",
        category_label="Câu hỏi thường gặp (FAQ)",
        priority=1,
        filename="faq_cau-hoi-thuong-gap-ptit.md",
        selector="div.elementor[data-elementor-type='wp-page']",
        published_date="2024-10-15",
    ),
    HtmlPageTarget(
        portal="https://ptit.edu.vn",
        url="https://ptit.edu.vn/huong-dan-su-dung-email/",
        title="Hướng dẫn sử dụng Email sinh viên PTIT",
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Hướng dẫn hệ thống",
        priority=2,
        filename="huong-dan-su-dung-email-ptit.md",
        selector="div.elementor[data-elementor-type='wp-page']",
        published_date="2024-10-06",
    ),
    HtmlPageTarget(
        portal="https://lib.ptit.edu.vn",
        url="https://lib.ptit.edu.vn/noi-quy-thu-vien/",
        title="Nội quy Trung tâm Thông tin Thư viện PTIT",
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Thư viện",
        priority=2,
        filename="noi-quy-thu-vien-ptit.md",
        selector="div.elementor[data-elementor-type='wp-page']",
        published_date="2025-03-10",
    ),
    HtmlPageTarget(
        portal="https://lib.ptit.edu.vn",
        url="https://lib.ptit.edu.vn/huong-dan-su-dung/",
        title="Hướng dẫn sử dụng Trung tâm Thông tin Thư viện PTIT",
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Thư viện",
        priority=2,
        filename="huong-dan-su-dung-thu-vien-ptit.md",
        selector="div.elementor[data-elementor-type='wp-page']",
        published_date="2025-02-21",
    ),
    # Sinh viên navbar (CLB + Đoàn thanh niên)
    HtmlPageTarget(
        portal="https://ptit.edu.vn",
        url="https://ptit.edu.vn/sinh-vien/cau-lac-bo-sinh-vien/",
        title="Danh sách Câu lạc bộ sinh viên PTIT",
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Câu lạc bộ",
        priority=2,
        filename="cau-lac-bo-sinh-vien-ptit.md",
        selector="div.elementor[data-elementor-type='wp-page']",
        published_date="2026-12-16",
    ),
    HtmlPageTarget(
        portal="https://ptit.edu.vn",
        url="https://ptit.edu.vn/sinh-vien/doan-thanh-nien/",
        title="Đoàn Thanh niên Học viện Công nghệ Bưu chính Viễn thông",
        dataset="doi-song-sinh-vien",
        category_label="Đời sống sinh viên - Đoàn thể",
        priority=2,
        filename="doan-thanh-nien-ptit.md",
        selector="div.elementor[data-elementor-type='wp-page']",
        published_date="2024-09-04",
    ),
    # Tuyển sinh ĐHCQ & Học bổng đầu vào
    HtmlPageTarget(
        portal="https://tuyensinh.ptit.edu.vn",
        url="https://tuyensinh.ptit.edu.vn/gioi-thieu/chinh-sach-hoc-bong/",
        title="Chính sách học bổng đầu vào Đại học chính quy PTIT",
        dataset="tuyen-sinh",
        category_label="Tuyển sinh - Học bổng đầu vào",
        priority=2,
        filename="chinh-sach-hoc-bong-dau-vao-ptit.md",
        selector="div.elementor[data-elementor-type='wp-page']",
        published_date="2026-04-09",
        audience="Thí sinh & Tân sinh viên Đại học chính quy",
    ),
    HtmlPageTarget(
        portal="https://tainang.ptit.edu.vn",
        url="https://tainang.ptit.edu.vn/",
        title="Chương trình Học bổng Tài năng Tinh hoa PTIT",
        dataset="tuyen-sinh",
        category_label="Tuyển sinh - Học bổng tài năng",
        priority=2,
        filename="hoc-bong-tai-nang-tinh-hoa-ptit.md",
        selector="body",
        published_date="2026-12-16",
        audience="Thí sinh xét tuyển Học bổng Tài năng Tinh hoa PTIT",
    ),
    HtmlPageTarget(
        portal="https://tuyensinh.ptit.edu.vn",
        url="https://tuyensinh.ptit.edu.vn/gioi-thieu/xem-diem-cac-nam-truoc/diem-trung-tuyen-nam-2025/",
        title="Điểm trúng tuyển Đại học chính quy PTIT năm 2025",
        dataset="tuyen-sinh",
        category_label="Tuyển sinh Đại học chính quy - Điểm chuẩn",
        priority=2,
        filename="diem-trung-tuyen-dai-hoc-2025.md",
        selector="div.elementor[data-elementor-type='wp-page']",
        published_date="2026-04-10",
        audience="Tuyển sinh Đại học chính quy năm 2025",
    ),
    HtmlPageTarget(
        portal="https://tuyensinh.ptit.edu.vn",
        url="https://tuyensinh.ptit.edu.vn/gioi-thieu/xem-diem-cac-nam-truoc/diem-trung-tuyen-2024/",
        title="Điểm trúng tuyển Đại học chính quy PTIT năm 2024",
        dataset="tuyen-sinh",
        category_label="Tuyển sinh Đại học chính quy - Điểm chuẩn",
        priority=2,
        filename="diem-trung-tuyen-dai-hoc-2024.md",
        selector="div.elementor[data-elementor-type='wp-page']",
        published_date="2026-04-09",
        audience="Tuyển sinh Đại học chính quy năm 2024",
    ),
]

# Key student-facing departments on ptit.edu.vn (merged into one clean directory Markdown)
DEPARTMENT_URLS: list[tuple[str, str]] = [
    ("Phòng Giáo vụ", "https://ptit.edu.vn/gioi-thieu/co-cau-to-chuc/phong-giao-vu/"),
    ("Phòng Đào tạo", "https://ptit.edu.vn/gioi-thieu/co-cau-to-chuc/phong-dao-tao/"),
    ("Phòng Chính trị và Công tác sinh viên", "https://ptit.edu.vn/gioi-thieu/co-cau-to-chuc/phong-chinh-tri-va-cong-tac-sinh-vien/"),
    ("Phòng Tài chính kế toán", "https://ptit.edu.vn/gioi-thieu/co-cau-to-chuc/phong-tai-chinh-ke-toan/"),
    ("Trung tâm Khảo thí và Đảm bảo chất lượng giáo dục", "https://ptit.edu.vn/gioi-thieu/co-cau-to-chuc/trung-tam-khao-thi-va-dam-bao-chat-luong-giao-duc/"),
    ("Trung tâm Dịch vụ", "https://ptit.edu.vn/gioi-thieu/co-cau-to-chuc/trung-tam-dich-vu/"),
]

# Curated About/Overview pages on ptit.edu.vn (merged into one structured Markdown doc)
OVERVIEW_URLS: list[tuple[str, str]] = [
    ("Lịch sử – Truyền thống", "https://ptit.edu.vn/gioi-thieu/tong-quan-hoc-vien/lich-su-truyen-thong/"),
    ("Tầm nhìn – Sứ mạng", "https://ptit.edu.vn/gioi-thieu/tong-quan-hoc-vien/tam-nhin-su-mang/"),
    ("Triết lý giáo dục", "https://ptit.edu.vn/gioi-thieu/tong-quan-hoc-vien/triet-ly-giao-duc/"),
    ("Chiến lược phát triển giai đoạn 2026–2030, tầm nhìn đến năm 2045", "https://ptit.edu.vn/gioi-thieu/tong-quan-hoc-vien/chien-luoc-phat-trien-giai-doan-2021-2025-tam-nhin-2030/"),
    ("Bộ nhận diện thương hiệu và Ý nghĩa Logo Học viện", "https://ptit.edu.vn/gioi-thieu/tong-quan-hoc-vien/y-nghia-logo-hoc-vien/"),
    ("Ban Giám đốc Học viện", "https://ptit.edu.vn/gioi-thieu/co-cau-to-chuc/ban-giam-doc-hoc-vien/"),
    ("Sơ đồ tổ chức và các đơn vị trực thuộc", "https://ptit.edu.vn/gioi-thieu/co-cau-to-chuc/so-do-to-chuc/"),
    ("Nguồn nhân lực Học viện", "https://ptit.edu.vn/gioi-thieu/nguon-nhan-luc/"),
    ("Cơ sở vật chất Học viện", "https://ptit.edu.vn/gioi-thieu/co-so-vat-chat/"),
]

# Additional Vietnamese undergraduate CTDT slugs on daotao.ptit.edu.vn (beyond existing 8)
ADDITIONAL_CTDT_SLUGS: list[str] = [
    "nganh-cong-nghe-thong-tin-2025",
    "nganh-ke-toan-2025",
    "nganh-quan-tri-kinh-doanh-2025",
    "nganh-truyen-thong-da-phuong-tien-2025",
    "nganh-cong-nghe-ky-thuat-dien-dien-tu-2025",
    "nganh-thuong-mai-dien-tu",
    "nganh-cong-nghe-da-phuong-tien",
    "nganh-cong-nghe-tai-chinh-fintech",
    "nganh-bao-chi-journalism",
    "nganh-ky-thuat-dieu-khien-va-tu-dong-hoa",
    "nganh-cong-nghe-internet-van-vat-iot",
    "chuong-trinh-cong-nghe-vi-mach-ban-dan",
    "chuong-trinh-thiet-ke-va-phat-trien-game",
    "chuong-trinh-cong-nghe-thong-tin-viet-nhat",
    "chuong-trinh-cong-nghe-thong-tin-dinh-huong-ung-dung",
    "chuong-trinh-logistics-va-quan-tri-chuoi-cung-ung",
    "chuong-trinh-quan-he-cong-chung-nganh-marketing",
    "nganh-ke-toan-chat-luong-cao-chuan-quoc-te-acca",
    "nganh-marketing-he-clc",
    "truyen-thong-da-phuong-tien-chat-luong-cao",
    "phan-tich-du-lieu-trong-tai-chinh-kinh-doanh",
    "tri-tue-nhan-tao-van-vat-aiot",
    "chuong-trinh-ky-thuat-du-lieu-nganh-mang-may-tinh-va-truyen-thong-du-lieu",
    "chuong-trinh-thiet-ke-do-hoa-game",
    "chuong-trinh-quan-tri-doi-moi-sang-tao-va-khoi-nghiep",
    "chuong-trinh-ky-thuat-truyen-thong-hang-khong-vu-tru",
    "chuong-trinh-uav-va-robot-di-dong-tu-hanh",
    "chuong-trinh-cong-nghe-cong-nghiep-van-hoa-dinh-huong-dien-anh-so",
    "chuong-trinh-logistics-trong-kinh-te-tam-thap",
]


def should_skip_extended_attachment(url: str, label: str, allow_lists: bool = False) -> bool:
    haystack = f"{slugify(label)} {url.lower()}"
    if url.lower().endswith(".doc"):
        return True
    if allow_lists:
        return False
    return any(pat in haystack for pat in EXTENDED_SKIP_PATTERNS)


def crawl_wp_target(client: httpx.Client, target: WpPostTarget, out_root: Path) -> ExtendedRecord:
    api_url = f"{target.portal}/wp-json/wp/v2/{target.endpoint}/{target.post_id}"
    resp = client.get(api_url)
    resp.raise_for_status()
    data = resp.json()

    title = clean_spaces(html_lib.unescape((data.get("title") or {}).get("rendered") or f"Post {target.post_id}"))
    source_url = data.get("link") or f"{target.portal}/?p={target.post_id}"
    published_date = (data.get("date") or "")[:10] or None
    content_html = (data.get("content") or {}).get("rendered") or ""

    soup = BeautifulSoup(content_html, "html.parser")
    attachments = extract_attachments(soup, source_url)
    body_md = element_to_markdown(soup, heading_offset=1)
    plain_text_len = len(clean_spaces(soup.get_text(" ", strip=True)))

    out_dir = out_root / target.dataset
    base_slug = slugify(title)
    date_prefix = f"{published_date}_" if published_date else ""

    record = ExtendedRecord(
        dataset=target.dataset,
        priority=target.priority,
        portal=target.portal,
        kind=f"wp_{target.endpoint}",
        title=title,
        source_url=source_url,
        published_date=published_date,
        expiry_date=target.expiry_date,
        audience=target.audience,
    )

    downloaded_attachments: list[tuple[str, str]] = []
    if target.download_attachments:
        for idx, (label, att_url) in enumerate(attachments, start=1):
            if should_skip_extended_attachment(att_url, label, allow_lists=target.allow_list_attachments):
                record.attachments_skipped.append(att_url)
                continue
            ext = Path(urlparse(att_url).path).suffix.lower() or ".pdf"
            if ext not in ALLOWED_ATTACHMENT_EXTS:
                record.attachments_skipped.append(att_url)
                continue
            att_name_slug = slugify(Path(urlparse(att_url).path).stem, max_len=45)
            suffix = f"-{idx}-{att_name_slug}" if len(attachments) > 1 else ""
            att_path = out_dir / f"{date_prefix}{base_slug}{suffix}{ext}"
            try:
                saved = download_file(client, att_url, att_path)
                if saved is not None:
                    record.files.append(saved.relative_to(out_root).as_posix())
                    downloaded_attachments.append((label, att_url))
            except Exception as exc:
                record.notes += f"Attachment failed ({att_url}): {exc}; "
    else:
        record.attachments_skipped.extend(url for _, url in attachments)

    should_save_md = (
        not downloaded_attachments or plain_text_len >= MIN_MARKDOWN_CHARS_WHEN_PDF_EXISTS
    )
    if should_save_md and body_md:
        md_content = format_markdown_doc(
            title=title,
            source_url=source_url,
            published_date=published_date,
            category=target.category_label,
            body_markdown=body_md,
            attachments=attachments,
        )
        # Inject audience & expiry metadata lines right under header block if set
        meta_extra: list[str] = [f"- **Đối tượng áp dụng:** {target.audience}"]
        if target.expiry_date:
            meta_extra.append(f"- **Hiệu lực tham khảo đến:** {target.expiry_date}")
        md_content = md_content.replace("\n---\n", "\n" + "\n".join(meta_extra) + "\n\n---\n", 1)

        md_path = out_dir / f"{date_prefix}{base_slug}.md"
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(md_content, encoding="utf-8")
        record.files.insert(0, md_path.relative_to(out_root).as_posix())
    elif downloaded_attachments:
        record.notes += "Short wrapper post skipped .md; official attached document downloaded."

    return record


def crawl_direct_pdf(client: httpx.Client, target: DirectPdfTarget, out_root: Path) -> ExtendedRecord:
    dest = out_root / target.dataset / target.filename
    record = ExtendedRecord(
        dataset=target.dataset,
        priority=target.priority,
        portal=target.portal,
        kind="direct_pdf",
        title=target.title,
        source_url=target.source_url,
        published_date=target.published_date,
        audience=target.audience,
    )
    saved = download_file(client, target.pdf_url, dest)
    if saved is not None:
        record.files.append(saved.relative_to(out_root).as_posix())
    else:
        record.notes = f"Downloaded file too small or empty: {target.pdf_url}"
    return record


def crawl_html_page(client: httpx.Client, target: HtmlPageTarget, out_root: Path) -> ExtendedRecord:
    resp = client.get(target.url)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    container = soup.select_one(target.selector) or soup.find("main") or soup.find("article")
    if container is None:
        raise RuntimeError(f"Could not locate content container ({target.selector}) on {target.url}")

    for bad in container.find_all(["script", "style", "noscript", "form", "svg", "iframe", "header", "footer", "nav"]):
        bad.decompose()
    for bad in container.select(".share-social-icons, .ova-breadcrumb, .breadcrumb"):
        bad.decompose()

    if "cau-lac-bo-sinh-vien" in target.url:
        body_md = _format_clubs_markdown(container)
    else:
        body_md = element_to_markdown(container, heading_offset=1)
        body_md = re.sub(r"\n{3,}", "\n\n", body_md).strip()

    md_content = format_markdown_doc(
        title=target.title,
        source_url=target.url,
        published_date=target.published_date,
        category=target.category_label,
        body_markdown=body_md,
    )
    md_path = out_root / target.dataset / target.filename
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(md_content, encoding="utf-8")

    return ExtendedRecord(
        dataset=target.dataset,
        priority=target.priority,
        portal=target.portal,
        kind="html_page",
        title=target.title,
        source_url=target.url,
        published_date=target.published_date,
        audience=target.audience,
        files=[md_path.relative_to(out_root).as_posix()],
    )


def crawl_departments_directory(client: httpx.Client, out_root: Path) -> ExtendedRecord:
    sections: list[str] = []
    for dept_name, url in DEPARTMENT_URLS:
        try:
            resp = client.get(url)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            container = soup.select_one("div.ova_dir_content") or soup.select_one("div.elementor[data-elementor-type='wp-page']")
            if not container:
                continue
            for bad in container.find_all(["script", "style", "noscript", "form", "svg", "iframe"]):
                bad.decompose()
            for bad in container.select(".share-social-icons, .ova-breadcrumb"):
                bad.decompose()
            md = element_to_markdown(container, heading_offset=2)
            if md:
                sections.append(f"## {dept_name}\n\n- **Nguồn:** {url}\n\n{md}")
        except Exception as exc:
            print(f"  [WARN] Department {dept_name} ({url}): {exc}")

    body_md = "\n\n---\n\n".join(sections)
    full_md = format_markdown_doc(
        title="Danh bạ, chức năng và thông tin liên hệ các phòng ban, trung tâm PTIT",
        source_url="https://ptit.edu.vn/gioi-thieu/co-cau-to-chuc/",
        published_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        category="Đời sống sinh viên - Liên hệ phòng ban",
        body_markdown=body_md,
    )
    dest = out_root / "doi-song-sinh-vien" / "danh-ba-chuc-nang-cac-phong-ban-ptit.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(full_md, encoding="utf-8")

    return ExtendedRecord(
        dataset="doi-song-sinh-vien",
        priority=2,
        portal="https://ptit.edu.vn",
        kind="html_directory",
        title="Danh bạ, chức năng và thông tin liên hệ các phòng ban, trung tâm PTIT",
        source_url="https://ptit.edu.vn/gioi-thieu/co-cau-to-chuc/",
        published_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        files=[dest.relative_to(out_root).as_posix()],
    )


def _format_clubs_markdown(container: BeautifulSoup) -> str:
    """Format ptit.edu.vn/sinh-vien/cau-lac-bo-sinh-vien/ cleanly as a Markdown table."""
    raw = [clean_spaces(line) for line in container.get_text("\n").splitlines() if clean_spaces(line)]
    clubs: list[dict[str, str]] = []
    cur: dict[str, str] | None = None
    for line in raw:
        low = line.lower()
        if low.startswith("chủ nhiệm") or low.startswith("liên hệ"):
            if cur is not None:
                cur["leader"] = re.sub(r"^chủ\s*nhiệm\s*:?\s*", "", line, flags=re.IGNORECASE).strip()
        elif low.startswith(("http://", "https://", "www.")):
            if cur is not None:
                cur["link"] = line
        elif low in {"xem chi tiết", "tìm hiểu thêm"}:
            continue
        else:
            cur = {"name": line, "leader": "", "link": ""}
            clubs.append(cur)

    if not clubs:
        return element_to_markdown(container, heading_offset=1)

    rows = [
        "| Câu lạc bộ / Đội sinh viên | Chủ nhiệm / Liên hệ | Fanpage / Link |",
        "| --- | --- | --- |",
    ]
    for cl in clubs:
        rows.append(
            f"| {cl['name'].replace('|', '/')} | {cl['leader'].replace('|', '/')} | {cl['link'].replace('|', '/')} |"
        )
    return "\n".join(rows)


def _format_org_chart_markdown(container: BeautifulSoup) -> str:
    """Format ptit.edu.vn/so-do-to-chuc/ cards cleanly as a Markdown table (avoiding h5-per-line)."""
    lines = [clean_spaces(el.get_text(" ", strip=True)) for el in container.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "li"]) if clean_spaces(el.get_text(" ", strip=True))]
    # Deduplicate consecutive identical lines
    deduped: list[str] = []
    for line in lines:
        if not deduped or deduped[-1] != line:
            deduped.append(line)

    def is_meta(text: str) -> bool:
        low = text.lower()
        return (
            "@" in text
            or low.startswith(("website:", "webstie:", "http://", "https://"))
            or bool(re.match(r"^[\(\d][\d\s\.\-\(\)]{6,}$", text))
            or any(k in low for k in ("trần phú", "hoàng quốc việt", "man thiện", "tầng ", "nhà a", "nhà b", "hà đông", "hồ chí minh"))
        )

    units: list[dict[str, list[str]]] = []
    current: dict[str, list[str]] | None = None
    for line in deduped:
        if not is_meta(line):
            current = {"name": [line], "contact": [], "address": []}
            units.append(current)
        elif current is not None:
            low = line.lower()
            if any(k in low for k in ("trần phú", "hoàng quốc việt", "man thiện", "tầng ", "nhà a", "nhà b", "hà đông", "hồ chí minh")):
                current["address"].append(line)
            else:
                fixed = re.sub(r"^webstie:", "Website:", line, flags=re.IGNORECASE)
                current["contact"].append(fixed)

    if not units:
        return element_to_markdown(container, heading_offset=2)

    table = [
        "| Đơn vị | Liên hệ (SĐT / Email / Website) | Địa chỉ |",
        "| --- | --- | --- |",
    ]
    for u in units:
        name = u["name"][0].replace("|", "/")
        contact = "; ".join(u["contact"]).replace("|", "/")
        addr = "; ".join(u["address"]).replace("|", "/")
        table.append(f"| {name} | {contact} | {addr} |")
    return "\n".join(table)


def crawl_overview_doc(client: httpx.Client, out_root: Path) -> ExtendedRecord:
    sections: list[str] = []
    for section_title, url in OVERVIEW_URLS:
        try:
            resp = client.get(url)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            container = soup.select_one("div.ova_dir_content") or soup.select_one("div.elementor[data-elementor-type='wp-page']")
            if not container:
                continue
            for bad in container.find_all(["script", "style", "noscript", "form", "svg", "iframe"]):
                bad.decompose()
            for bad in container.select(".share-social-icons, .ova-breadcrumb"):
                bad.decompose()
            if "so-do-to-chuc" in url:
                md = _format_org_chart_markdown(container)
            else:
                md = element_to_markdown(container, heading_offset=2)
                md = re.sub(r"\n{3,}", "\n\n", md).strip()
            if md:
                sections.append(f"## {section_title}\n\n- **Nguồn:** {url}\n\n{md}")
        except Exception as exc:
            print(f"  [WARN] Overview {section_title} ({url}): {exc}")

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    body_md = "\n\n---\n\n".join(sections)
    full_md = format_markdown_doc(
        title="Giới thiệu tổng quan Học viện Công nghệ Bưu chính Viễn thông (PTIT)",
        source_url="https://ptit.edu.vn/gioi-thieu/tong-quan-hoc-vien/",
        published_date=today,
        category="Giới thiệu Học viện",
        body_markdown=body_md,
    )
    dest = out_root / "doi-song-sinh-vien" / "gioi-thieu-tong-quan-hoc-vien-ptit.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(full_md, encoding="utf-8")

    return ExtendedRecord(
        dataset="doi-song-sinh-vien",
        priority=2,
        portal="https://ptit.edu.vn",
        kind="html_overview",
        title="Giới thiệu tổng quan Học viện Công nghệ Bưu chính Viễn thông (PTIT)",
        source_url="https://ptit.edu.vn/gioi-thieu/tong-quan-hoc-vien/",
        published_date=today,
        audience="Tất cả sinh viên và người quan tâm PTIT",
        files=[dest.relative_to(out_root).as_posix()],
    )


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Crawl Priority 1 + 2 documents from ptit.edu.vn ecosystem")
    default_out = Path(__file__).resolve().parents[2] / "data" / "crawled"
    parser.add_argument("--output", type=Path, default=default_out, help="Output root directory")
    parser.add_argument("--skip-ctdt", action="store_true", help="Skip crawling additional CTDT pages")
    parser.add_argument("--only-overview", action="store_true", help="Only crawl the PTIT Overview/About document and merge into manifests")
    parser.add_argument("--only-student-admissions", action="store_true", help="Only crawl Student Clubs/Youth Union + Undergraduate Admissions targets and merge into manifests")
    args = parser.parse_args()

    out_root: Path = args.output.resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    records: list[ExtendedRecord] = []
    errors: list[str] = []

    with httpx.Client(
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        timeout=35.0,
    ) as client:
        if args.only_overview:
            print(f"Crawling {len(OVERVIEW_URLS)} PTIT Overview pages into one structured Markdown...")
            try:
                ov_rec = crawl_overview_doc(client, out_root)
                records.append(ov_rec)
                print(f"  [OK] {ov_rec.title} -> {ov_rec.files}")
            except Exception as exc:
                msg = f"Overview doc: {exc}"
                errors.append(msg)
                print(f"  [ERR] {msg}")
        elif args.only_student_admissions:
            ts_wp_targets = [t for t in WP_POST_TARGETS if t.portal == "https://tuyensinh.ptit.edu.vn"]
            extra_html_targets = [
                t
                for t in HTML_PAGE_TARGETS
                if t.dataset == "tuyen-sinh"
                or t.filename in {"cau-lac-bo-sinh-vien-ptit.md", "doan-thanh-nien-ptit.md"}
            ]
            print(f"1/2 Crawling {len(ts_wp_targets)} Admissions WordPress posts...")
            for target in ts_wp_targets:
                try:
                    rec = crawl_wp_target(client, target, out_root)
                    records.append(rec)
                    print(f"  [OK] {target.dataset} #{target.post_id} {rec.title[:70]} -> {len(rec.files)} file(s)")
                except Exception as exc:
                    msg = f"WP {target.portal} #{target.post_id}: {exc}"
                    errors.append(msg)
                    print(f"  [ERR] {msg}")
            print(f"\n2/2 Crawling {len(extra_html_targets)} Student Clubs/Youth Union & Admissions pages...")
            for target in extra_html_targets:
                try:
                    rec = crawl_html_page(client, target, out_root)
                    records.append(rec)
                    print(f"  [OK] {rec.title} -> {rec.files}")
                except Exception as exc:
                    msg = f"HTML {target.url}: {exc}"
                    errors.append(msg)
                    print(f"  [ERR] {msg}")
        else:
            print(f"1/6 Crawling {len(DIRECT_PDF_TARGETS)} official PDFs from student.ptit.edu.vn...")
            for target in DIRECT_PDF_TARGETS:
                try:
                    rec = crawl_direct_pdf(client, target, out_root)
                    records.append(rec)
                    print(f"  [OK] {rec.title} -> {rec.files}")
                except Exception as exc:
                    msg = f"DirectPDF {target.pdf_url}: {exc}"
                    errors.append(msg)
                    print(f"  [ERR] {msg}")

            print(f"\n2/6 Crawling {len(WP_POST_TARGETS)} curated WordPress posts (Priority 1 + 2)...")
            for target in WP_POST_TARGETS:
                try:
                    rec = crawl_wp_target(client, target, out_root)
                    records.append(rec)
                    print(f"  [OK] [P{target.priority}] {target.dataset} #{target.post_id} {rec.title[:70]} -> {len(rec.files)} file(s)")
                except Exception as exc:
                    msg = f"WP {target.portal} #{target.post_id}: {exc}"
                    errors.append(msg)
                    print(f"  [ERR] {msg}")

            print(f"\n3/6 Crawling {len(HTML_PAGE_TARGETS)} static/Elementor pages (FAQ, Email, Library)...")
            for target in HTML_PAGE_TARGETS:
                try:
                    rec = crawl_html_page(client, target, out_root)
                    records.append(rec)
                    print(f"  [OK] [P{target.priority}] {rec.title} -> {rec.files}")
                except Exception as exc:
                    msg = f"HTML {target.url}: {exc}"
                    errors.append(msg)
                    print(f"  [ERR] {msg}")

            print(f"\n4/6 Crawling {len(DEPARTMENT_URLS)} department pages into directory...")
            try:
                dept_rec = crawl_departments_directory(client, out_root)
                records.append(dept_rec)
                print(f"  [OK] {dept_rec.title} -> {dept_rec.files}")
            except Exception as exc:
                msg = f"Departments directory: {exc}"
                errors.append(msg)
                print(f"  [ERR] {msg}")

            print(f"\n5/6 Crawling {len(OVERVIEW_URLS)} PTIT Overview pages into one structured Markdown...")
            try:
                ov_rec = crawl_overview_doc(client, out_root)
                records.append(ov_rec)
                print(f"  [OK] {ov_rec.title} -> {ov_rec.files}")
            except Exception as exc:
                msg = f"Overview doc: {exc}"
                errors.append(msg)
                print(f"  [ERR] {msg}")

            if not args.skip_ctdt:
                ctdt_slugs = [s for s in ADDITIONAL_CTDT_SLUGS if s not in EXISTING_CTDT_SLUGS]
                print(f"\n6/6 Crawling {len(ctdt_slugs)} additional Vietnamese undergraduate CTDT pages...")
                ctdt_dir = out_root / "chuong-trinh-dao-tao"
                for slug in ctdt_slugs:
                    try:
                        base_rec = crawl_ctdt_page(
                            client,
                            slug,
                            dataset="chuong-trinh-dao-tao",
                            out_dir=ctdt_dir,
                            root_dir=out_root,
                            download_pdf=False,
                        )
                        ext_rec = ExtendedRecord(
                            dataset=base_rec.dataset,
                            priority=2,
                            portal="https://daotao.ptit.edu.vn",
                            kind=base_rec.kind,
                            title=base_rec.title,
                            source_url=base_rec.source_url,
                            published_date=base_rec.published_date,
                            files=base_rec.files,
                            notes=base_rec.notes,
                        )
                        records.append(ext_rec)
                        print(f"  [OK] {slug} ({ext_rec.title})")
                    except Exception as exc:
                        msg = f"CTDT {slug}: {exc}"
                        errors.append(msg)
                        print(f"  [ERR] {msg}")

    ext_manifest_path = out_root / "manifest_ptit_p1_p2.json"
    if (args.only_overview or args.only_student_admissions) and ext_manifest_path.exists():
        prev_ext = json.loads(ext_manifest_path.read_text(encoding="utf-8"))
        ext_by_url = {r["source_url"]: r for r in prev_ext.get("records", [])}
        for rec in records:
            rd = asdict(rec)
            ext_by_url[rd["source_url"]] = rd
        merged_ext_records = list(ext_by_url.values())
        ext_manifest: dict[str, Any] = {
            "sources": sorted({r.get("portal") or "https://ptit.edu.vn" for r in merged_ext_records}),
            "crawled_at_utc": datetime.now(timezone.utc).isoformat(),
            "total_items": len(merged_ext_records),
            "total_files": sum(len(r.get("files") or []) for r in merged_ext_records),
            "errors": errors,
            "records": merged_ext_records,
        }
    else:
        ext_manifest = {
            "sources": sorted({r.portal for r in records}),
            "crawled_at_utc": datetime.now(timezone.utc).isoformat(),
            "total_items": len(records),
            "total_files": sum(len(r.files) for r in records),
            "errors": errors,
            "records": [asdict(r) for r in records],
        }
    ext_manifest_path.write_text(json.dumps(ext_manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Merge cleanly into manifest.json (deduplicating by source_url)
    main_manifest_path = out_root / "manifest.json"
    existing_records: list[dict[str, Any]] = []
    if main_manifest_path.exists():
        try:
            old = json.loads(main_manifest_path.read_text(encoding="utf-8"))
            existing_records = old.get("records", [])
        except Exception:
            existing_records = []

    by_url: dict[str, dict[str, Any]] = {}
    for rec_dict in existing_records:
        key = rec_dict.get("source_url") or json.dumps(rec_dict, sort_keys=True)
        by_url[key] = rec_dict
    for rec in records:
        rec_dict = asdict(rec)
        by_url[rec_dict["source_url"]] = rec_dict

    merged_records = list(by_url.values())
    merged_manifest = {
        "sources": sorted({r.get("portal") or "https://daotao.ptit.edu.vn" for r in merged_records}),
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_items": len(merged_records),
        "total_files": sum(len(r.get("files") or []) for r in merged_records),
        "records": merged_records,
    }
    main_manifest_path.write_text(json.dumps(merged_manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"\nDone! Crawled {ext_manifest['total_files']} files from {ext_manifest['total_items']} items "
        f"({len(errors)} error(s)).\n"
        f"Extended manifest: {ext_manifest_path}\n"
        f"Merged manifest:   {main_manifest_path} (total {merged_manifest['total_files']} files / {merged_manifest['total_items']} items)"
    )
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
