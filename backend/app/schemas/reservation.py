"""Request and response bodies for reservations (API contract: ReservationCreate, Reservation)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ReservationStatus = Literal["scheduled", "active", "completed", "canceled", "expired"]


class ReservationCreate(BaseModel):
    space_id: str = Field(examples=["A-01"])
    start_time: datetime = Field(examples=["2026-12-10T15:00:00-04:00"])
    end_time: datetime = Field(examples=["2026-12-10T17:00:00-04:00"])


class ReservationOut(BaseModel):
    """A reservation with its times in facility time (FR-25)."""

    id: int
    space_id: str
    user_id: int
    start_time: datetime
    end_time: datetime
    status: ReservationStatus
    created_at: datetime
    entered_at: datetime | None
    canceled_at: datetime | None
    estimated_cost_cents: int = Field(description="Display only; no payment is processed (FR-49)")
