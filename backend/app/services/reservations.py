"""Reservation rules (FR-15 to FR-25, FR-49).

Statuses (FR-23, FR-24):
    scheduled -> active      valid QR entry (QR PR)
    scheduled -> canceled    by the customer or an administrator
    scheduled -> expired     no entry within the grace period after the start
    active    -> completed   end time reached
Only scheduled and active reservations block a space.
"""

import math
from datetime import datetime, timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.time import FACILITY_TZ, to_facility_time
from app.models import Reservation, Space, User
from app.schemas.reservation import ReservationCreate, ReservationOut
from app.services.space_status import ACTIVE_RESERVATION_STATUSES, is_outdated, load_settings

MAX_DURATION = timedelta(hours=4)  # team rule
MAX_ADVANCE = timedelta(days=7)  # team rule
OCCUPIED_WINDOW = timedelta(minutes=30)  # an occupied space can't be reserved to start this soon (FR-17)
# A start time picked in a form "for now" is a few seconds old when it arrives; allow one minute.
CLOCK_TOLERANCE = timedelta(minutes=1)


def estimated_cost_cents(start: datetime, end: datetime, hourly_rate_cents: int) -> int:
    """Rate times the reserved time, counted in started half-hours (FR-49).

    1 h 10 min counts as 1.5 h, so at $2.00/hour it costs 300 ($3.00).
    """
    half_hours = math.ceil((end - start).total_seconds() / 1800)
    return (hourly_rate_cents * half_hours + 1) // 2  # half a cent rounds up


def update_statuses(db: Session, now: datetime) -> None:
    """Mark reservations that expired or ended since the last request (FR-23, FR-24)."""
    grace = timedelta(minutes=load_settings(db).reservation_grace_minutes)
    db.execute(
        update(Reservation)
        .where(
            Reservation.status == "scheduled",
            or_(Reservation.start_time < now - grace, Reservation.end_time <= now),
        )
        .values(status="expired")
    )
    db.execute(
        update(Reservation)
        .where(Reservation.status == "active", Reservation.end_time <= now)
        .values(status="completed")
    )
    db.commit()


def to_out(reservation: Reservation) -> ReservationOut:
    return ReservationOut(
        id=reservation.id,
        space_id=reservation.space_id,
        user_id=reservation.user_id,
        start_time=to_facility_time(reservation.start_time),
        end_time=to_facility_time(reservation.end_time),
        status=reservation.status,
        created_at=to_facility_time(reservation.created_at),
        entered_at=to_facility_time(reservation.entered_at),
        canceled_at=to_facility_time(reservation.canceled_at),
        estimated_cost_cents=reservation.estimated_cost_cents,
    )


def facility_aware(value: datetime) -> datetime:
    """A time without an offset is read as facility time (FR-25). Seconds are kept, microseconds dropped."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=FACILITY_TZ)
    return value.replace(microsecond=0)


def _check_times(start: datetime, end: datetime, now: datetime) -> None:
    """FR-16 and the team rules. Checked before touching the database."""
    if start < now - CLOCK_TOLERANCE:
        raise ApiError(400, "start_in_past", "The start time has already passed.", "start_time")
    if end <= start:
        raise ApiError(400, "invalid_period", "The end time must be after the start time.", "end_time")
    if end - start > MAX_DURATION:
        raise ApiError(400, "too_long", "A reservation can last at most 4 hours.", "end_time")
    if start > now + MAX_ADVANCE:
        raise ApiError(400, "too_far_ahead", "You can reserve at most 7 days ahead.", "start_time")


def create_reservation(db: Session, customer: User, body: ReservationCreate, now: datetime) -> Reservation:
    start, end = facility_aware(body.start_time), facility_aware(body.end_time)
    _check_times(start, end, now)

    update_statuses(db, now)

    # Lock the space and the customer, so two requests for the same space (or two
    # requests from the same customer) wait for each other. Eligibility and overlap
    # are checked and the reservation is saved in this one transaction (FR-18, NFR-R05).
    space = db.get(Space, body.space_id, with_for_update=True)
    if space is None:
        raise ApiError(404, "unknown_space", f"Space {body.space_id} doesn't exist.", "space_id")
    db.get(User, customer.id, with_for_update=True)

    settings_row = load_settings(db)
    if not space.enabled_for_reservations:
        raise ApiError(409, "space_disabled", f"Space {space.id} is not available for reservations.", "space_id")
    if is_outdated(space, now, timedelta(seconds=settings_row.device_timeout_seconds)):
        raise ApiError(409, "space_outdated", f"Space {space.id} has no current sensor data.", "space_id")
    if space.occupancy_state == "occupied" and start < now + OCCUPIED_WINDOW:
        raise ApiError(409, "space_occupied", f"Space {space.id} is occupied right now.", "space_id")

    has_scheduled = db.scalar(
        select(Reservation.id).where(Reservation.user_id == customer.id, Reservation.status == "scheduled").limit(1)
    )
    if has_scheduled is not None:
        raise ApiError(409, "active_reservation_exists", "You already have a scheduled reservation.")

    conflict = db.scalar(
        select(Reservation)
        .where(
            Reservation.space_id == space.id,
            Reservation.status.in_(ACTIVE_RESERVATION_STATUSES),
            and_(Reservation.start_time < end, Reservation.end_time > start),
        )
        .limit(1)
    )
    if conflict is not None:
        start_text = to_facility_time(conflict.start_time).strftime("%I:%M %p").lstrip("0")
        end_text = to_facility_time(conflict.end_time).strftime("%I:%M %p").lstrip("0")
        raise ApiError(
            409, "time_conflict", f"Space {space.id} is already reserved from {start_text} to {end_text}.", "start_time"
        )

    reservation = Reservation(
        user_id=customer.id,
        space_id=space.id,
        start_time=start,
        end_time=end,
        status="scheduled",
        created_at=now,
        estimated_cost_cents=estimated_cost_cents(start, end, settings_row.hourly_rate_cents),
    )
    db.add(reservation)
    db.commit()
    db.refresh(reservation)
    return reservation


def visible_reservation(db: Session, user: User, reservation_id: int) -> Reservation:
    """The reservation if this user may see it; another customer's reservation is 'not found'."""
    reservation = db.get(Reservation, reservation_id)
    if reservation is None or (user.role == "customer" and reservation.user_id != user.id):
        raise ApiError(404, "not_found", f"Reservation {reservation_id} doesn't exist.")
    return reservation


def cancel_reservation(db: Session, user: User, reservation_id: int, now: datetime) -> Reservation:
    """The owner or an administrator cancels a Scheduled reservation (FR-21, FR-36)."""
    update_statuses(db, now)
    reservation = visible_reservation(db, user, reservation_id)
    if user.role == "manager":
        raise ApiError(403, "forbidden", "Managers can view reservations but not cancel them.")
    db.refresh(reservation, with_for_update=True)
    if reservation.status != "scheduled":
        message = f"Only scheduled reservations can be canceled; this one is {reservation.status}."
        raise ApiError(409, "not_cancelable", message)
    reservation.status = "canceled"
    reservation.canceled_at = now
    db.commit()
    db.refresh(reservation)
    return reservation
