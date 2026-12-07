from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.user import utc_now


class Reservation(Base):
    """A customer's reservation of one space for a time period (FR-15 to FR-25, FR-30)."""

    __tablename__ = "reservations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    space_id: Mapped[str] = mapped_column(ForeignKey("spaces.id"), index=True)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="scheduled")  # scheduled | active | completed | canceled | expired
    qr_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, default=None)  # SHA-256 of the QR token
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    entered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
