"""Bodies for the QR pass and entrance validation (API contract: QRPass, AccessValidateRequest,
AccessDecision, AccessEvent)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

AccessReason = Literal[
    "ok",
    "unreadable",
    "unknown",
    "already_used",
    "canceled",
    "expired",
    "completed",
    "outside_window",
    "account_inactive",
]


class QRPassOut(BaseModel):
    reservation_id: int
    qr_value: str = Field(description="Random single-use credential, no personal data (NFR-S05)")
    valid_from: datetime = Field(description="Start time minus the early entrance allowance")
    valid_until: datetime = Field(description="Start time plus the expiration grace period")


class AccessValidateRequest(BaseModel):
    credential: str = Field(max_length=200, description="Text read from the QR code; empty when unreadable")


class AccessEventOut(BaseModel):
    """One allow/deny decision. POST /access/validate returns the event it just saved."""

    id: int
    decision: Literal["allow", "deny"]
    reason: AccessReason
    reservation_id: int | None
    user_id: int | None
    space_id: str | None
    decided_at: datetime
