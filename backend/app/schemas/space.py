from datetime import datetime
from typing import Literal

from pydantic import BaseModel

SpaceStatus = Literal["available", "occupied", "reserved", "unavailable"]


class Occupancy(BaseModel):
    state: Literal["occupied", "vacant"] | None
    outdated: bool
    last_valid_report_at: datetime | None


class SpaceOut(BaseModel):
    """A space as GET /spaces returns it (API contract: Space)."""

    id: str
    name: str
    status: SpaceStatus
    enabled_for_reservations: bool
    hourly_rate_cents: int  # same for every space; display only (FR-49)
    occupancy: Occupancy
