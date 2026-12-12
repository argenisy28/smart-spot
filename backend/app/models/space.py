from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.types import UTCDateTime


class Space(Base):
    """A parking space such as A-01 and its latest sensor reading (FR-09 to FR-14, FR-34)."""

    __tablename__ = "spaces"
    __table_args__ = (
        CheckConstraint(
            "occupancy_state IS NULL OR occupancy_state IN ('occupied', 'vacant')", name="ck_spaces_occupancy_state"
        ),
    )

    id: Mapped[str] = mapped_column(String(10), primary_key=True)  # e.g. "A-01"
    name: Mapped[str] = mapped_column(String(100))
    enabled_for_reservations: Mapped[bool] = mapped_column(Boolean, default=True)
    device_id: Mapped[str | None] = mapped_column(ForeignKey("devices.id"), default=None)
    occupancy_state: Mapped[str | None] = mapped_column(String(10), default=None)  # occupied | vacant
    last_valid_report_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)

    device: Mapped["Device | None"] = relationship(back_populates="spaces")  # noqa: F821
