"""UTC on the wire; explicit Vietnam time for operator-facing explanations."""
from datetime import datetime, timedelta, timezone

VIETNAM = timezone(timedelta(hours=7))


def utc_iso(value):
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    # The database stores UTC; SQLite removes tzinfo when reading it back.
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def vietnam_time(value):
    if not value:
        return 'chưa rõ thời điểm'
    try:
        return datetime.fromisoformat(utc_iso(value)).astimezone(VIETNAM).strftime('%H:%M:%S %d/%m/%Y (UTC+7)')
    except (ValueError, TypeError, AttributeError):
        return 'chưa rõ thời điểm'
