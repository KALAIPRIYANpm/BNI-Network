"""Local time for meetings (default India). Set APP_TIMEZONE to change it."""
import os
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None


def local_tz():
    name = os.environ.get("APP_TIMEZONE", "Asia/Kolkata")
    if ZoneInfo:
        try:
            return ZoneInfo(name)
        except Exception:
            pass
    return timezone(timedelta(hours=5, minutes=30))


def local_now():
    return datetime.now(local_tz())
