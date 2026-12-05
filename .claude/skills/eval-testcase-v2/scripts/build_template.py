"""Khung script dựng dataset schema v2 — sao chép ra scratchpad, thêm câu, rồi chạy.

    backend/.venv/Scripts/python build.py backend/tests/fixtures/<tên>.json

Header `corpus` lấy từ index hiện tại (cần DB). Sau khi dựng, chạy `corpus.py check`.
"""

import json
import os
import sys
from collections import defaultdict
from pathlib import Path

NAME = "ten_dataset"
DESCRIPTION = "Mô tả mục đích và phạm vi bộ câu."
DOC = "Tên tài liệu đúng như source_name trong index.pdf"
CREATED_BY = "người-hoặc-model"
CASES: list[dict] = []


def g(*slots, article=None, clause=None, note=None, doc=DOC):
    """Một nhóm bằng chứng. Mỗi slot: chuỗi, hoặc list/tuple các cách viết tương đương."""

    group = {"doc_id": doc} if doc else {}
    if article:
        group["anchor"] = {"article": article}
        if clause:
            group["anchor"]["clause"] = clause
    group["terms"] = [list(slot) if isinstance(slot, (list, tuple)) else slot for slot in slots]
    if note:
        group["note"] = note
    return group


def case(cid, query, truth, groups, qt="single_hop", diff="easy", section="", claims=None):
    item = {"id": cid, "query": query, "query_type": qt, "answerable": True, "ground_truth": truth}
    if claims:
        item["required_claims"] = claims
    if groups:
        item["evidence"] = groups
    item["metadata"] = {"difficulty": diff, "section": section, "created_by": CREATED_BY}
    CASES.append(item)


def na(cid, query, category, reason, probes=(), diff="easy"):
    """Câu không có đáp án; category: in_domain_missing | near_miss | out_of_domain."""

    unanswerable = {"category": category, "reason": reason}
    if probes:
        unanswerable["probe_terms"] = list(probes)
    CASES.append(
        {
            "id": cid,
            "query": query,
            "answerable": False,
            "unanswerable": unanswerable,
            "metadata": {"difficulty": diff, "created_by": CREATED_BY},
        }
    )


# ---------------------------------------------------------------------------
# Thêm câu ở đây
# ---------------------------------------------------------------------------
# case("x_hp_khoi_luong", "Mỗi học phần có khối lượng bao nhiêu tín chỉ?",
#      "Mỗi học phần có từ 2 đến 4 tín chỉ.", [g("từ 2 đến 4 tín chỉ")], section="Quy định tín chỉ")
# case("x_cmp_...", "...?", "...", [g("vế A"), g("vế B")], qt="comparison", diff="medium")
# case("x_gl_...", "Tóm tắt ...", "...", [], qt="global", diff="hard", claims=["ý 1", "ý 2", "ý 3"])
# na("x_na_...", "...?", "near_miss", "Tài liệu chỉ có ..., không có ...", ["cụm sẽ xuất hiện nếu có đáp án"])


def assign_splits(cases: list[dict], every: int = 3) -> None:
    """~1/every vào dev, phân tầng theo (answerable, query_type hoặc category) để dev đủ mọi loại."""

    counters: dict[tuple, int] = defaultdict(int)
    for item in cases:
        key = (item["answerable"], item.get("query_type") or item.get("unanswerable", {}).get("category"))
        counters[key] += 1
        item["split"] = "dev" if counters[key] % every == 2 else "test"


def corpus_header() -> dict:
    """Tài liệu, content_hash và fingerprint index lúc gắn nhãn (cần DB)."""

    # Script thường được chép ra scratchpad, nên tìm repo từ thư mục đang chạy trước.
    candidates = [Path.cwd(), *Path.cwd().parents, *Path(__file__).resolve().parents]
    root = next((path for path in candidates if (path / "backend" / "app").is_dir()), None)
    if root is None:
        raise SystemExit("Không tìm thấy thư mục backend/ — hãy chạy script từ thư mục gốc repo.")
    backend = root / "backend"
    os.chdir(backend)
    sys.path.insert(0, str(backend))
    from datetime import date

    from sqlalchemy import select

    from app.db.models import Document
    from app.db.session import SessionLocal
    from scripts.eval_retrieval import snapshot_corpus

    with SessionLocal() as session:
        content_hash = session.scalar(select(Document.content_hash).where(Document.file_name == DOC))
    return {
        "documents": [DOC],
        "content_hash": content_hash,
        "fingerprint": snapshot_corpus()["fingerprint"],
        "labeled_at": date.today().isoformat(),
    }


def main(out: Path) -> None:
    out = out.resolve()
    corpus = corpus_header()
    assign_splits(CASES)
    keys = ["id", "query", "query_type", "answerable", "split", "ground_truth", "required_claims",
            "evidence", "unanswerable", "metadata"]
    payload = {
        "schema_version": 2,
        "name": NAME,
        "description": DESCRIPTION,
        "corpus": corpus,
        "cases": [{key: item[key] for key in keys if key in item} for item in CASES],
    }
    out.write_bytes((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(f"{len(CASES)} câu → {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
