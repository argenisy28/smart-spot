"""QR pass and entrance validation (FR-26 to FR-31, NFR-S05).

The QR value is "SSQR1." plus a code derived with HMAC from the reservation id and
creation time. It contains no personal data, can't be guessed without the server
secret, and is the same every time the customer opens it, so the server never
stores the value itself: only its SHA-256 hash, used to find the reservation.
It works once: a successful entry makes the reservation active and later scans of
the same pass are denied with already_used.
"""

import base64
import hashlib
import hmac
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.errors import ApiError
from app.core.security import hash_key
from app.core.time import to_facility_time
from app.models import AccessEvent, Reservation, User
from app.schemas.access import AccessEventOut, QRPassOut
from app.services.reservations import update_statuses
from app.services.space_status import load_settings

QR_PREFIX = "SSQR1."
# A separate key for QR codes, derived from the server secret.
_QR_KEY = hashlib.sha256(b"smart-spot-qr|" + settings.jwt_secret.encode()).digest()


def qr_value(reservation: Reservation) -> str:
    # Seconds only, so the value is the same whether or not the database keeps fractions of a second.
    created = reservation.created_at.replace(microsecond=0).isoformat()
    message = f"{reservation.id}|{created}".encode()
    digest = hmac.new(_QR_KEY, message, hashlib.sha256).digest()
    return QR_PREFIX + base64.urlsafe_b64encode(digest).decode().rstrip("=")


def entry_window(db: Session, reservation: Reservation) -> tuple[datetime, datetime]:
    """From the early entrance allowance before the start to the grace period after it (FR-27)."""
    row = load_settings(db)
    return (
        reservation.start_time - timedelta(minutes=row.early_entry_minutes),
        reservation.start_time + timedelta(minutes=row.reservation_grace_minutes),
    )


def get_qr_pass(db: Session, user: User, reservation_id: int, now: datetime) -> QRPassOut:
    """The owner's QR pass for a Scheduled reservation (FR-30)."""
    update_statuses(db, now)
    reservation = db.get(Reservation, reservation_id)
    if reservation is None or reservation.user_id != user.id:
        raise ApiError(404, "not_found", f"Reservation {reservation_id} doesn't exist.")
    if reservation.status != "scheduled":
        raise ApiError(
            409, "credential_unavailable", f"This reservation is {reservation.status}, so it has no QR pass."
        )

    value = qr_value(reservation)
    if reservation.qr_token_hash is None:
        reservation.qr_token_hash = hash_key(value)
        db.commit()
    valid_from, valid_until = entry_window(db, reservation)
    return QRPassOut(
        reservation_id=reservation.id,
        qr_value=value,
        valid_from=to_facility_time(valid_from),
        valid_until=to_facility_time(valid_until),
    )


def _decide(db: Session, credential: str, now: datetime) -> tuple[str, Reservation | None]:
    """The reason for the decision, and the reservation if the code identified one."""
    credential = credential.strip()
    if not credential:
        return "unreadable", None

    # Locked, so two scans of the same pass at the same instant can't both be allowed (FR-31).
    reservation = db.scalar(
        select(Reservation).where(Reservation.qr_token_hash == hash_key(credential)).with_for_update()
    )
    if reservation is None:
        return "unknown", None
    if reservation.entered_at is not None:
        return "already_used", reservation
    if reservation.status != "scheduled":
        return reservation.status, reservation  # canceled, expired or completed

    customer = db.get(User, reservation.user_id)
    if customer is None or not customer.active:
        return "account_inactive", reservation
    valid_from, valid_until = entry_window(db, reservation)
    if not valid_from <= now <= valid_until:
        return "outside_window", reservation
    return "ok", reservation


def validate_credential(db: Session, credential: str, now: datetime) -> AccessEventOut:
    """Allow or deny entry, and record the decision either way (FR-26 to FR-29, FR-31)."""
    reason, reservation = _decide(db, credential, now)
    decision = "allow" if reason == "ok" else "deny"
    if decision == "allow":
        reservation.status = "active"
        reservation.entered_at = now

    event = AccessEvent(
        decided_at=now,
        decision=decision,
        reason=reason,
        reservation_id=reservation.id if reservation else None,
        user_id=reservation.user_id if reservation else None,
        space_id=reservation.space_id if reservation else None,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event_out(event)


def event_out(event: AccessEvent) -> AccessEventOut:
    return AccessEventOut(
        id=event.id,
        decision=event.decision,
        reason=event.reason,
        reservation_id=event.reservation_id,
        user_id=event.user_id,
        space_id=event.space_id,
        decided_at=to_facility_time(event.decided_at),
    )
