from sqlalchemy import CheckConstraint, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Setting(Base):
    """The four operational settings (FR-37, FR-39, FR-49). The table always has exactly one row, id = 1."""

    __tablename__ = "settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_settings_single_row"),
        CheckConstraint("reservation_grace_minutes BETWEEN 5 AND 60", name="ck_settings_grace"),
        CheckConstraint("early_entry_minutes BETWEEN 0 AND 30", name="ck_settings_early_entry"),
        CheckConstraint("device_timeout_seconds BETWEEN 10 AND 300", name="ck_settings_device_timeout"),
        CheckConstraint("hourly_rate_cents BETWEEN 0 AND 5000", name="ck_settings_hourly_rate"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False, default=1)
    reservation_grace_minutes: Mapped[int] = mapped_column(Integer, default=15)
    early_entry_minutes: Mapped[int] = mapped_column(Integer, default=5)
    device_timeout_seconds: Mapped[int] = mapped_column(Integer, default=15)
    # Display-only estimated cost (FR-49): one rate for every space, 200 = $2.00 per hour.
    hourly_rate_cents: Mapped[int] = mapped_column(Integer, default=200, server_default="200")
