"""Works out each space's status at the moment of the request (FR-12, FR-14)."""

from datetime import datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.time import to_facility_time
from app.models import Reservation, Setting, Space
from app.schemas.space import Occupancy, SpaceOut

ACTIVE_RESERVATION_STATUSES = ("scheduled", "active")


def load_settings(db: Session) -> Setting:
    """The settings row, or the defaults if the database hasn't been seeded."""
    return db.get(Setting, 1) or Setting(
        id=1, reservation_grace_minutes=15, early_entry_minutes=5, device_timeout_seconds=15, hourly_rate_cents=200
    )


def is_outdated(space: Space, now: datetime, timeout: timedelta) -> bool:
    """True when this space has no valid report within the device timeout (FR-14).

    Checked per space, so a single sensor that stops reporting shows as unavailable
    even while the gateway keeps reporting the others.
    """
    return space.last_valid_report_at is None or now - space.last_valid_report_at > timeout


def reserved_space_ids(db: Session, now: datetime, early_entry: timedelta, grace: timedelta) -> set[str]:
    """Spaces with a Scheduled or Active reservation covering now, starting early_entry before it.

    A Scheduled reservation stops reserving its space once the grace period after the
    start has passed without an entry, even before it is marked expired (FR-24).
    """
    rows = db.scalars(
        select(Reservation.space_id).where(
            or_(
                Reservation.status == "active",
                and_(Reservation.status == "scheduled", Reservation.start_time >= now - grace),
            ),
            Reservation.start_time <= now + early_entry,
            Reservation.end_time > now,
        )
    )
    return set(rows)


def space_status(space: Space, outdated: bool, reserved: bool) -> str:
    """The first rule that applies wins (FR-12)."""
    if outdated or not space.enabled_for_reservations:
        return "unavailable"
    if space.occupancy_state == "occupied":
        return "occupied"
    if reserved:
        return "reserved"
    return "available"


def build_space(space: Space, now: datetime, timeout: timedelta, reserved_ids: set[str], rate: int) -> SpaceOut:
    outdated = is_outdated(space, now, timeout)
    return SpaceOut(
        id=space.id,
        name=space.name,
        status=space_status(space, outdated, space.id in reserved_ids),
        enabled_for_reservations=space.enabled_for_reservations,
        hourly_rate_cents=rate,
        occupancy=Occupancy(
            state=space.occupancy_state,
            outdated=outdated,
            last_valid_report_at=to_facility_time(space.last_valid_report_at),
        ),
    )


def list_spaces(db: Session, now: datetime, space_id: str | None = None) -> list[SpaceOut]:
    settings_row = load_settings(db)
    timeout = timedelta(seconds=settings_row.device_timeout_seconds)
    reserved_ids = reserved_space_ids(
        db,
        now,
        early_entry=timedelta(minutes=settings_row.early_entry_minutes),
        grace=timedelta(minutes=settings_row.reservation_grace_minutes),
    )

    query = select(Space).order_by(Space.id)
    if space_id is not None:
        query = query.where(Space.id == space_id)
    rate = settings_row.hourly_rate_cents
    return [build_space(space, now, timeout, reserved_ids, rate) for space in db.scalars(query)]
