"""Calendar date validation for case and accounting inputs."""
import re
from datetime import date

_DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


def is_calendar_date(value):
    """YYYY-MM-DD 而且是日曆上真的有的日期（2026-02-30、2026-13-45 都不行）。"""
    if not isinstance(value, str) or not _DATE_SHAPE.match(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True
