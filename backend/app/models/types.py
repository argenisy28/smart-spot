from datetime import datetime, timezone

from sqlalchemy import DateTime
from sqlalchemy.types import TypeDecorator


def utc_now() -> datetime:
    """The current time in UTC, with time zone information."""
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """A date and time stored as UTC in both MySQL and SQLite.

    - Saving: the value must include a time zone; it is converted to UTC.
      A value without a time zone is rejected, so local times can't sneak in.
    - Reading: the value always comes back marked as UTC.

    Neither MySQL DATETIME nor SQLite keeps time zones, so this makes both
    engines behave the same for device health, report freshness and expiration.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Datetime without a time zone; use a timezone-aware value such as utc_now().")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc)
