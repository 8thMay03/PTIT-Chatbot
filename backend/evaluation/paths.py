"""Đường dẫn mặc định dùng chung của các module đánh giá, tính từ vị trí package (``backend/``)."""

from __future__ import annotations

from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
FIXTURES = BACKEND_DIR / "tests" / "fixtures"
# Một file v2 nhỏ chứa cả câu có đáp án và câu `answerable: false`: mặc định của
# retrieval, confidence, answers, ragas_eval.
DEFAULT_EXAMPLE_DATASET = FIXTURES / "eval_schema_v2_example.json"
# Bộ Sổ tay D26 đầy đủ (có split dev/test): mặc định riêng của benchmark.
DEFAULT_BENCHMARK_DATASET = FIXTURES / "ptit_d26_v2.json"
DEFAULT_CACHE_FILE = BACKEND_DIR / "storage" / "eval" / "embedding_cache.json"
# Báo cáo mặc định của benchmark và ragas_eval. Thư mục evaluation/ được mount vào container
# nên báo cáo chạy trong container cũng hiện ra trên máy host.
DEFAULT_REPORTS_DIR = BACKEND_DIR / "evaluation" / "reports"
