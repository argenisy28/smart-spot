from sqlalchemy import Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Setting(Base):
    """The three operational settings (FR-39). The table always has exactly one row, id = 1."""

    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    reservation_grace_minutes: Mapped[int] = mapped_column(Integer, default=15)  # allowed 5-60
    early_entry_minutes: Mapped[int] = mapped_column(Integer, default=5)  # allowed 0-30
    device_timeout_seconds: Mapped[int] = mapped_column(Integer, default=15)  # allowed 10-300
