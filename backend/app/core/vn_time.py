"""Giờ Việt Nam: hạn thông báo, hạn bộ nhớ đệm tính theo lịch của trường."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def today_vn() -> date:
    return datetime.now(VN_TZ).date()
