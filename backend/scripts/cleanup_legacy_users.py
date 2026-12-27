"""Dọn dữ liệu trước CN01: tài khoản đăng ký bằng email (không có mã SV) và hội thoại ẩn danh.

Mặc định chỉ đếm (dry run); thêm --yes để xóa thật. Không đụng tài khoản admin.
    python -m scripts.cleanup_legacy_users          # xem sẽ xóa gì
    python -m scripts.cleanup_legacy_users --yes    # xóa
"""

import argparse

from sqlalchemy import delete, func, select

from app.core.user_auth import user_owner_key
from app.db.models import Conversation, User
from app.db.session import SessionLocal


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Xóa tài khoản email cũ và hội thoại ẩn danh.")
    parser.add_argument("--yes", action="store_true", help="Xóa thật (mặc định chỉ đếm).")
    args = parser.parse_args(argv)

    with SessionLocal() as session:
        legacy_ids = list(session.scalars(select(User.id).where(User.student_code.is_(None), User.role != "admin")))
        owners = [user_owner_key(user_id) for user_id in legacy_ids]
        legacy_conversations = select(Conversation.id).where(
            (Conversation.user_id.like("anon:%")) | (Conversation.user_id.in_(owners))
        )
        count = session.scalar(select(func.count()).select_from(legacy_conversations.subquery())) or 0
        print(f"Tài khoản email cũ: {len(legacy_ids)} · Hội thoại ẩn danh/của tài khoản cũ: {count}")
        if not args.yes:
            print("Chưa xóa gì (thêm --yes để xóa).")
            return
        session.execute(delete(Conversation).where(Conversation.id.in_(legacy_conversations)))
        session.execute(delete(User).where(User.id.in_(legacy_ids)))
        session.commit()
        print("Đã xóa.")


if __name__ == "__main__":
    main()
