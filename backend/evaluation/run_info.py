"""Metadata của một lần chạy đánh giá: cấu hình, LLM, fingerprint kho tài liệu, git, hash dataset.

Dùng chung bởi retrieval, confidence, citation_locators, benchmark, answers và ragas_eval để báo cáo
so sánh được với nhau. ``app.*`` chỉ được import trong hàm (module nạp được khi không có DB).
"""

from __future__ import annotations

import hashlib
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from evaluation.paths import REPO_ROOT

CONFIG_FIELDS = (
    "chunk_strategy",
    "chunk_size",
    "chunk_overlap",
    "parent_child_chunking_enabled",
    "child_chunk_size",
    "child_chunk_overlap",
    "min_child_chunk_chars",
    "hybrid_vector_weight",
    "hybrid_candidate_multiplier",
    "hybrid_rrf_k",
    # Ngưỡng cosine hiệu lực của confidence gate (bảng hiệu chỉnh theo model hoặc ghi đè),
    # không phải giá trị thô trong cấu hình: 0.30 cũ được coi là chưa đặt. Kèm nguồn ở
    # ``retrieval_min_vector_score_source``.
    "retrieval_min_vector_score",
    # QT2: ngưỡng chọn nhóm cho câu không đủ căn cứ (quyết định có đoán phòng ban hay không).
    "retrieval_min_group_vector_score",
    "query_rewrite_use_llm",
    "query_correction_enabled",
    "multi_query_enabled",
    "multi_query_use_llm",
    "multi_query_count",
    "query_decomposition_enabled",
    "query_decomposition_max_queries",
    # Model của các bước xử lý truy vấn; profile_id/provider/model None = dùng model chat.
    "query_llm_profile_id",
    "query_llm_provider",
    "query_llm_model",
    "query_llm_reasoning_effort",
    "graph_curriculum_enabled",
    "graph_regulation_enabled",
    "graph_aggregate_enabled",
    "reranker_enabled",
    "reranker_provider",
    "reranker_model",
    "reranker_candidate_multiplier",
    "reranker_vector_weight",
    "reranker_bm25_weight",
    "reranker_lexical_weight",
    "retrieval_default_top_k",
    # QT4: ưu tiên đoạn đúng khóa, ngành của sinh viên (eval chạy không có hồ sơ nên chỉ ghi cờ).
    "audience_priority_enabled",
    # A1: tách từ cho BM25, ưu tiên văn bản chính thức, khuyến cáo đối chiếu (Bảng 3.5.3).
    "bm25_segmentation_enabled",
    "official_priority_enabled",
    "advisory_enabled",
    # A1 (ticket 15): ngữ cảnh đối tượng trong prompt và tự nhận diện bản scan.
    "audience_context_enabled",
    "scan_detection_enabled",
)
# Khóa suy ra (không phải trường Settings) mà snapshot_config ghi thêm.
DERIVED_CONFIG_FIELDS = ("retrieval_min_vector_score_source",)


def snapshot_corpus() -> dict:
    """Fingerprint kho tài liệu: hash các content_hash của document + số chunk của bộ đoạn đang đo.

    Chỉ đếm bộ đoạn của ``CHUNK_STRATEGY`` đang chạy, nên hai báo cáo ``legal``/``fixed``
    trên cùng kho có fingerprint khác nhau (``compare`` ghi rõ lý do).
    """

    from sqlalchemy import func, select

    from app.core.config import settings
    from app.db.models import Chunk, Document
    from app.db.session import SessionLocal

    strategy = settings.chunk_strategy
    in_strategy = Chunk.chunk_strategy == strategy
    with SessionLocal() as session:
        rows = session.execute(select(Document.id, Document.content_hash).order_by(Document.id)).all()
        chunk_count = session.scalar(select(func.count()).select_from(Chunk).where(in_strategy))
        embedded_count = session.scalar(
            select(func.count()).select_from(Chunk).where(in_strategy, Chunk.embedding.is_not(None))
        )

    material = "\n".join(f"{document_id}:{content_hash}" for document_id, content_hash in rows)
    material += f"|strategy={strategy}|chunks={chunk_count}|embedded={embedded_count}"
    return {
        "fingerprint": hashlib.sha256(material.encode("utf-8")).hexdigest(),
        "documents": len(rows),
        "chunk_strategy": strategy,
        "chunks": int(chunk_count or 0),
        "embedded_chunks": int(embedded_count or 0),
        "method": "sha256(sorted document content_hash + chunk strategy + chunk counts)",
    }


def snapshot_config() -> dict:
    from app.core.config import settings
    from app.generation.confidence import thresholds_from_settings

    config = {field: getattr(settings, field) for field in CONFIG_FIELDS}
    thresholds = thresholds_from_settings()
    config["retrieval_min_vector_score"] = thresholds.min_vector_score
    config["retrieval_min_vector_score_source"] = thresholds.vector_source
    return config


def git_info() -> dict:
    def run(*arguments: str) -> str:
        try:
            completed = subprocess.run(
                ["git", *arguments],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
        except OSError:
            return ""
        return completed.stdout.strip() if completed.returncode == 0 else ""

    commit = run("rev-parse", "HEAD") or None
    branch = run("rev-parse", "--abbrev-ref", "HEAD") or None
    status_lines = run("status", "--porcelain=v1").splitlines()
    dirty = any(not line.startswith("??") for line in status_lines)
    return {"commit": commit, "branch": branch, "dirty": dirty}


def dataset_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def llm_snapshot() -> dict:
    """Provider/model LLM hiện tại (không ghi API key)."""

    from app.core.config import settings

    try:
        from app.llm import get_llm_provider

        provider = get_llm_provider()
        model = getattr(provider, "model_name", None)
        configured = provider.is_configured()
    except Exception:  # noqa: BLE001 - chỉ để ghi báo cáo
        model, configured = None, False
    return {"provider": settings.llm_provider, "model": model, "configured": configured}


def build_run_metadata(
    *,
    dataset_path: Path,
    dataset_name: str | None,
    cases: int,
    elapsed_seconds: float,
    split: str | None = None,
    include_split: bool = False,
) -> dict[str, Any]:
    """Dựng khối metadata chạy chuẩn cho báo cáo JSON (không chứa API key/secret)."""

    dataset_info: dict[str, Any] = {
        "path": str(dataset_path),
        "name": dataset_name,
        "sha256": dataset_sha256(dataset_path),
        "cases": cases,
    }
    if include_split:
        dataset_info["split"] = split
    return {
        "created_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "elapsed_seconds": round(elapsed_seconds, 3),
        "git": git_info(),
        "dataset": dataset_info,
        "corpus": snapshot_corpus(),
        "config": snapshot_config(),
        "llm": llm_snapshot(),
    }
