from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.types import UTCDateTime, utc_now


class Reservation(Base):
    """A customer's reservation of one space for a time period (FR-15 to FR-25, FR-30)."""

    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="ck_reservations_period"),
        CheckConstraint(
            "status IN ('scheduled', 'active', 'completed', 'canceled', 'expired')", name="ck_reservations_status"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    space_id: Mapped[str] = mapped_column(ForeignKey("spaces.id"), index=True)
    start_time: Mapped[datetime] = mapped_column(UTCDateTime)
    end_time: Mapped[datetime] = mapped_column(UTCDateTime)
    status: Mapped[str] = mapped_column(String(20), default="scheduled")
    qr_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, default=None)  # SHA-256 of the QR token
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    entered_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    canceled_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    # Display only (FR-49): saved when the reservation is created, so a later rate change doesn't alter it.
    estimated_cost_cents: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
