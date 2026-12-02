"""Danh tính sinh viên (CN01): khóa, ngành suy ra từ mã SV; chữ ký danh tính của ứng dụng vỏ."""

from __future__ import annotations

import hashlib
import hmac
import re
import time

from app.core.config import settings

# Mã SV PTIT dạng B21DCCN567: B + năm vào (21) + hệ (DC) + mã ngành (CN) + số thứ tự.
STUDENT_CODE_RE = re.compile(r"^[A-Z](\d{2})[A-Z]{2}([A-Z]{2})\d{3,4}$")


def normalize_student_code(value: str) -> str:
    return "".join((value or "").split()).upper()


def parse_student_code(code: str) -> tuple[str | None, str | None]:
    """(khóa, mã ngành), ví dụ B21DCCN567 → ("D21", "CN"); mã không đúng mẫu → (None, None).

    Ngành lưu theo mã trong mã SV để đối chiếu đúng với audiences.major do admin nhập.
    """
    match = STUDENT_CODE_RE.match(normalize_student_code(code))
    if match is None:
        return None, None
    return f"D{match.group(1)}", match.group(2)


def shell_signature(student_code: str, full_name: str, timestamp: int, secret: str) -> str:
    payload = f"{normalize_student_code(student_code)}|{full_name.strip()}|{int(timestamp)}"
    return hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_shell_identity(student_code: str, full_name: str, timestamp: int, signature: str) -> bool:
    """Ứng dụng vỏ ký (mã SV, họ tên, thời điểm) bằng SHELL_SHARED_SECRET; chữ ký cũ quá hạn bị từ chối."""
    secret = settings.shell_shared_secret
    if not secret:
        return False
    if abs(time.time() - int(timestamp)) > settings.shell_token_max_age_seconds:
        return False
    expected = shell_signature(student_code, full_name, timestamp, secret)
    return hmac.compare_digest(expected, (signature or "").strip().lower())
