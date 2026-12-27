"""Nạp câu hỏi phổ biến (CN04, source=faq) từ tệp JSON, tự khớp Nhóm tri thức theo tên/từ khóa.

Câu mới nạp ở trạng thái đang kiểm tra. Mặc định script chạy thử ngay các câu vừa nạp (với hồ sơ
trống và mọi khóa/ngành của sinh viên thật) rồi in các câu không trả lời được; câu đó vẫn nằm
trong CSDL ở trạng thái tự ẩn. Chạy trong container backend vì cần LLM, reranker và mô hình nhúng:

    docker compose exec backend python -m scripts.seed_suggested_questions --replace
    docker compose exec backend python -m scripts.seed_suggested_questions path/to/questions.json --limit 12
    docker compose exec backend python -m scripts.seed_suggested_questions --no-check
"""

import argparse
import json
import unicodedata
from pathlib import Path
from uuid import uuid4

from sqlalchemy import delete, select

from app.db.models import Dataset, SuggestedQuestion
from app.db.session import SessionLocal
from app.suggestions.store import normalize_question

DEFAULT_SEED_PATH = Path(__file__).with_name("default_suggested_questions.json")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d").replace("Đ", "d").casefold().strip()


def resolve_group_id(
    item: dict,
    datasets: list[tuple[str, str, bool]],
    explicit_group_id: str | None = None,
) -> str | None:
    if explicit_group_id:
        return explicit_group_id
    item_group_id = str(item.get("group_id") or "").strip()
    if item_group_id and any(ds_id == item_group_id for ds_id, _, _ in datasets):
        return item_group_id

    ordered = sorted(datasets, key=lambda row: (not row[2], row[1].casefold()))
    folded_datasets = [(ds_id, _fold(ds_name)) for ds_id, ds_name, _ in ordered]

    group_name = str(item.get("group_name") or "").strip()
    if group_name:
        target = _fold(group_name)
        for ds_id, ds_folded in folded_datasets:
            if ds_folded == target:
                return ds_id
        for ds_id, ds_folded in folded_datasets:
            if target and (target in ds_folded or ds_folded in target):
                return ds_id

    raw_keywords = item.get("group_keywords") or []
    if isinstance(raw_keywords, list):
        for kw in raw_keywords:
            folded_kw = _fold(str(kw))
            if not folded_kw:
                continue
            for ds_id, ds_folded in folded_datasets:
                if folded_kw in ds_folded:
                    return ds_id
    return None


def seed_questions(
    session,
    items: list[dict],
    *,
    limit: int = 12,
    group_id: str | None = None,
    replace: bool = False,
    added_ids: list[str] | None = None,
) -> tuple[int, int]:
    """Nạp câu hỏi; ``added_ids`` (nếu truyền) nhận id các câu vừa thêm để chạy thử."""
    if replace:
        session.execute(delete(SuggestedQuestion))
        session.flush()

    datasets = [(row.id, row.name or "", bool(row.enabled)) for row in session.execute(select(Dataset.id, Dataset.name, Dataset.enabled))]
    existing_by_q = {row.question: row for row in session.scalars(select(SuggestedQuestion))}

    added = 0
    updated = 0
    seen: set[str] = set()
    valid_items = [item for item in items if isinstance(item, dict) and str(item.get("question", "")).strip()]
    for item in valid_items[: max(0, limit)]:
        question = normalize_question(str(item["question"]))
        if question in seen:
            continue
        seen.add(question)
        resolved_gid = resolve_group_id(item, datasets, explicit_group_id=group_id)
        existing = existing_by_q.get(question)
        if existing is not None:
            if existing.group_id is None and resolved_gid is not None:
                existing.group_id = resolved_gid
                updated += 1
            continue
        new_id = str(uuid4())
        session.add(
            SuggestedQuestion(
                id=new_id,
                question=question,
                group_id=resolved_gid,
                source="faq",
                check_status="pending",
            )
        )
        if added_ids is not None:
            added_ids.append(new_id)
        added += 1
    session.commit()
    return added, updated


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Nạp câu hỏi phổ biến (FAQ) cho màn mở hội thoại mới.")
    parser.add_argument(
        "path",
        type=Path,
        nargs="?",
        default=DEFAULT_SEED_PATH,
        help="Tệp JSON danh sách câu hỏi (mặc định dùng bộ câu hỏi học vụ/quy chế đi kèm).",
    )
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--group-id", default=None, help="Ghi đè nhóm tri thức cố định cho mọi câu (tùy chọn).")
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Xóa danh sách câu hỏi gợi ý cũ trước khi nạp mới.",
    )
    parser.add_argument(
        "--no-check",
        action="store_true",
        help="Không chạy thử ngay; câu mới ở trạng thái đang kiểm tra cho tới khi luồng nền quét.",
    )
    args = parser.parse_args(argv)

    items = json.loads(args.path.read_text(encoding="utf-8"))
    added_ids: list[str] = []
    with SessionLocal() as session:
        added, updated = seed_questions(
            session,
            items,
            limit=args.limit,
            group_id=args.group_id,
            replace=args.replace,
            added_ids=added_ids,
        )
    print(f"Đã thêm {added} câu hỏi phổ biến, cập nhật nhóm cho {updated} câu đã có.")
    if args.no_check or not added_ids:
        return
    print(f"Đang chạy thử {len(added_ids)} câu vừa nạp...")
    failed = check_questions(SessionLocal, added_ids)
    if not failed:
        print("Mọi câu vừa nạp đều trả lời được.")
        return
    print(f"{len(failed)} câu không trả lời được (đang tự ẩn):")
    for question, status, reason in failed:
        print(f"- [{status}] {question}" + (f" — {reason}" if reason else ""))


def check_questions(session_factory, question_ids: list[str], verifier=None) -> list[tuple[str, str, str | None]]:
    """Chạy thử đồng bộ các câu; trả (câu hỏi, trạng thái, lý do) của các câu chưa đạt."""
    from app.suggestions.verifier import STATUS_PASSED, SuggestionVerifier

    verifier = verifier or SuggestionVerifier(session_factory=session_factory)
    verifier.sweep(question_ids)
    with session_factory() as session:
        rows = session.scalars(select(SuggestedQuestion).where(SuggestedQuestion.id.in_(question_ids)))
        return [
            (row.question, row.check_status, row.check_reason)
            for row in rows
            if row.check_status != STATUS_PASSED
        ]


if __name__ == "__main__":
    main()
