from datetime import datetime

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.user import utc_now


class Device(Base):
    """An IoT gateway such as GW-01 (FR-35, FR-46, NFR-S06)."""

    __tablename__ = "devices"

    id: Mapped[str] = mapped_column(String(10), primary_key=True)  # e.g. "GW-01"
    name: Mapped[str] = mapped_column(String(100))
    key_hash: Mapped[str] = mapped_column(String(64))  # SHA-256 of the device key; the key itself is never stored
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    spaces: Mapped[list["Space"]] = relationship(back_populates="device")  # noqa: F821
