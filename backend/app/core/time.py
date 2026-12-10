from datetime import datetime
from zoneinfo import ZoneInfo

from app.config import settings

FACILITY_TZ = ZoneInfo(settings.facility_time_zone)


def to_facility_time(value: datetime | None) -> datetime | None:
    """Show a stored UTC time in the facility's time zone (FR-25), e.g. 2026-12-10T14:00:03-04:00."""
    return value.astimezone(FACILITY_TZ) if value is not None else None
