"""QR pass and entrance validation (FR-26 to FR-31)."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, require_roles
from app.database import get_db
from app.models import AccessEvent, User
from app.models.types import utc_now
from app.schemas.access import AccessEventOut, AccessValidateRequest, QRPassOut
from app.services.access import event_out, get_qr_pass, validate_credential
from app.services.reservations import facility_aware

router = APIRouter(tags=["Access"])

Db = Annotated[Session, Depends(get_db)]


@router.get(
    "/reservations/{reservation_id}/qr",
    tags=["Reservations"],
    response_model=QRPassOut,
    summary="The QR pass text for a Scheduled reservation (FR-30, NFR-S05)",
)
def qr_pass(reservation_id: int, user: CurrentUser, db: Db) -> QRPassOut:
    return get_qr_pass(db, user, reservation_id, utc_now())


@router.post(
    "/access/validate", response_model=AccessEventOut, summary="Check a QR pass at the entrance (FR-26 to FR-28, FR-31)"
)
def validate(
    body: AccessValidateRequest, _admin: Annotated[User, Depends(require_roles("administrator"))], db: Db
) -> AccessEventOut:
    """Administrator only (the /scanner page). Allow and deny both return 200."""
    return validate_credential(db, body.credential, utc_now())


@router.get("/access/events", response_model=list[AccessEventOut], summary="History of entrance decisions (FR-29)")
def list_events(
    _staff: Annotated[User, Depends(require_roles("manager", "administrator"))],
    db: Db,
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
) -> list[AccessEventOut]:
    """Newest first. from/to filter by decision time."""
    query = select(AccessEvent).order_by(AccessEvent.decided_at.desc(), AccessEvent.id.desc())
    if from_ is not None:
        query = query.where(AccessEvent.decided_at >= facility_aware(from_))
    if to is not None:
        query = query.where(AccessEvent.decided_at <= facility_aware(to))
    return [event_out(e) for e in db.scalars(query)]
