"""Reservations: create, list, view and cancel (FR-15 to FR-25, FR-36, FR-49)."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, require_roles
from app.database import get_db
from app.models import Reservation, User
from app.models.types import utc_now
from app.schemas.reservation import ReservationCreate, ReservationOut, ReservationStatus
from app.services.reservations import (
    cancel_reservation,
    create_reservation,
    facility_aware,
    to_out,
    update_statuses,
    visible_reservation,
)
from app.services.space_status import ACTIVE_RESERVATION_STATUSES

router = APIRouter(prefix="/reservations", tags=["Reservations"])

Db = Annotated[Session, Depends(get_db)]
Customer = Annotated[User, Depends(require_roles("customer"))]


@router.post(
    "", status_code=201, response_model=ReservationOut, summary="Reserve a space for a time period (FR-15 to FR-19)"
)
def post_reservation(body: ReservationCreate, user: Customer, db: Db) -> ReservationOut:
    return to_out(create_reservation(db, user, body, utc_now()))


@router.get("", response_model=list[ReservationOut], summary="List reservations (FR-20)")
def list_reservations(
    user: CurrentUser,
    db: Db,
    status: ReservationStatus | None = None,
    space_id: str | None = None,
    user_id: int | None = None,
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
) -> list[ReservationOut]:
    """Customers get their own Scheduled and Active reservations; filters are ignored.
    Managers and administrators get all, filtered. from/to keep reservations that overlap that period."""
    update_statuses(db, utc_now())
    query = select(Reservation).order_by(Reservation.start_time, Reservation.id)
    if user.role == "customer":
        query = query.where(Reservation.user_id == user.id, Reservation.status.in_(ACTIVE_RESERVATION_STATUSES))
    else:
        if status is not None:
            query = query.where(Reservation.status == status)
        if space_id is not None:
            query = query.where(Reservation.space_id == space_id)
        if user_id is not None:
            query = query.where(Reservation.user_id == user_id)
        if from_ is not None:
            query = query.where(Reservation.end_time > facility_aware(from_))
        if to is not None:
            query = query.where(Reservation.start_time < facility_aware(to))
    return [to_out(r) for r in db.scalars(query)]


@router.get("/{reservation_id}", response_model=ReservationOut, summary="One reservation")
def get_reservation(reservation_id: int, user: CurrentUser, db: Db) -> ReservationOut:
    update_statuses(db, utc_now())
    return to_out(visible_reservation(db, user, reservation_id))


@router.post(
    "/{reservation_id}/cancel", response_model=ReservationOut, summary="Cancel a Scheduled reservation (FR-21, FR-36)"
)
def post_cancel(reservation_id: int, user: CurrentUser, db: Db) -> ReservationOut:
    return to_out(cancel_reservation(db, user, reservation_id, utc_now()))
