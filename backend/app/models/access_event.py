from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.user import utc_now


class AccessEvent(Base):
    """One allow/deny decision at the entrance (FR-29)."""

    __tablename__ = "access_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    decision: Mapped[str] = mapped_column(String(10))  # allow | deny
    reason: Mapped[str] = mapped_column(String(30))  # ok, unknown, already_used, ...
    reservation_id: Mapped[int | None] = mapped_column(ForeignKey("reservations.id"), default=None)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), default=None)
    space_id: Mapped[str | None] = mapped_column(ForeignKey("spaces.id"), default=None)
