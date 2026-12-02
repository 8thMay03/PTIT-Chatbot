"""Tạo hoặc đặt lại mật khẩu tài khoản sinh viên đăng nhập bằng mã SV (CN01).

    python -m scripts.create_student B21DCCN567 "Nguyễn Văn Ngọc" --password <mật khẩu>
Khóa, ngành suy ra từ mã SV; truyền --cohort/--major để ghi đè.
"""

import argparse
import getpass
from uuid import uuid4

from sqlalchemy import select

from app.core import user_auth
from app.core.student_identity import normalize_student_code, parse_student_code
from app.db.models import User
from app.db.session import SessionLocal


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Tạo tài khoản sinh viên theo mã SV.")
    parser.add_argument("student_code")
    parser.add_argument("full_name")
    parser.add_argument("--password", default=None, help="Bỏ trống để nhập ẩn.")
    parser.add_argument("--cohort", default=None)
    parser.add_argument("--major", default=None)
    args = parser.parse_args(argv)

    code = normalize_student_code(args.student_code)
    password = args.password or getpass.getpass("Mật khẩu: ")
    if not (user_auth.PASSWORD_MIN_LENGTH <= len(password) <= user_auth.PASSWORD_MAX_LENGTH):
        raise SystemExit(f"Mật khẩu phải dài {user_auth.PASSWORD_MIN_LENGTH}–{user_auth.PASSWORD_MAX_LENGTH} ký tự.")
    cohort, major = parse_student_code(code)
    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.student_code == code))
        created = user is None
        if user is None:
            user = User(id=str(uuid4()), student_code=code, full_name=args.full_name, auth_source="password")
            session.add(user)
        user.full_name = args.full_name
        user.password_hash = user_auth.hash_password(password)
        user.cohort = args.cohort or cohort
        user.major = args.major or major
        saved_cohort, saved_major = user.cohort, user.major
        session.commit()
    print(f"{'Đã tạo' if created else 'Đã cập nhật'} {code} (khóa {saved_cohort or '?'}, ngành {saved_major or '?'}).")


if __name__ == "__main__":
    main()
