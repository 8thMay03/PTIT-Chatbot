"""Nạp câu hỏi phổ biến ban đầu (CN04, source=faq) từ tệp JSON [{"question": ...}, ...].

    python -m scripts.seed_suggested_questions tests/fixtures/ptit_faq.json --limit 12
"""

import argparse
import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select

from app.db.models import SuggestedQuestion
from app.db.session import SessionLocal


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Nạp câu hỏi phổ biến (FAQ) cho màn mở hội thoại mới.")
    parser.add_argument("path", type=Path, help="Tệp JSON: danh sách object có trường question.")
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--group-id", default=None, help="Gắn vào một nhóm tri thức (tùy chọn).")
    args = parser.parse_args(argv)

    items = json.loads(args.path.read_text(encoding="utf-8"))
    questions = [str(item["question"]).strip() for item in items if str(item.get("question", "")).strip()]
    with SessionLocal() as session:
        existing = set(session.scalars(select(SuggestedQuestion.question)))
        added = 0
        for question in questions[: args.limit]:
            if question in existing:
                continue
            session.add(SuggestedQuestion(id=str(uuid4()), question=question, group_id=args.group_id, source="faq"))
            added += 1
        session.commit()
    print(f"Đã thêm {added} câu hỏi phổ biến (bỏ qua {min(len(questions), args.limit) - added} câu đã có).")


if __name__ == "__main__":
    main()
