from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError, StatementError

from app.core.security import hash_password, verify_password
from app.models import Device, Reservation, Setting, Space, User

PUERTO_RICO = timezone(timedelta(hours=-4))

# A broken rule raises IntegrityError on SQLite and MySQL; MariaDB reports check
# constraints as OperationalError, so the constraint tests accept both.
REJECTED = (IntegrityError, OperationalError)


def add_device(db, last_seen_at=None):
    device = Device(id="GW-01", name="Prototype board", key_hash="x" * 64, last_seen_at=last_seen_at)
    db.add(device)
    db.commit()
    return device


# --- Foreign keys --------------------------------------------------------------


def test_sqlite_enforces_foreign_keys(db):
    db.add(Space(id="A-01", name="Level 1, space 1", device_id="GW-99"))  # GW-99 doesn't exist
    with pytest.raises(IntegrityError):
        db.commit()


# --- UTC date handling ------------------------------------------------------------


def test_datetimes_are_saved_as_utc_and_read_back_as_utc(db):
    local_time = datetime(2026, 12, 10, 15, 0, tzinfo=PUERTO_RICO)  # 3:00 PM in Puerto Rico
    add_device(db, last_seen_at=local_time)

    stored = db.execute(text("SELECT last_seen_at FROM devices")).scalar_one()
    assert str(stored).startswith("2026-12-10 19:00:00")  # saved as 7:00 PM UTC

    db.expire_all()
    loaded = db.get(Device, "GW-01").last_seen_at
    assert loaded.tzinfo == timezone.utc
    assert loaded == local_time  # same instant


def test_datetimes_without_time_zone_are_rejected(db):
    db.add(Device(id="GW-01", name="Prototype board", key_hash="x" * 64, last_seen_at=datetime(2026, 12, 10, 15, 0)))
    with pytest.raises(StatementError):
        db.commit()


def test_report_freshness_can_be_compared_with_the_current_time(db):
    """Device health and report freshness compare stored times with 'now'; both must be UTC-aware."""
    add_device(db, last_seen_at=datetime.now(timezone.utc) - timedelta(seconds=20))
    db.expire_all()
    age = datetime.now(timezone.utc) - db.get(Device, "GW-01").last_seen_at
    assert age > timedelta(seconds=15)  # older than the default device timeout


# --- Check constraints --------------------------------------------------------------


def test_reservation_must_end_after_it_starts(db):
    db.add(User(id=1, username="maria", email="maria@example.com", password_hash="x"))
    add_device(db)
    db.add(Space(id="A-01", name="Level 1, space 1", device_id="GW-01"))
    db.commit()
    start = datetime(2026, 12, 10, 19, 0, tzinfo=timezone.utc)
    db.add(Reservation(user_id=1, space_id="A-01", start_time=start, end_time=start))
    with pytest.raises(REJECTED):
        db.commit()


@pytest.mark.parametrize(
    "values",
    [
        {"reservation_grace_minutes": 61},
        {"early_entry_minutes": -1},
        {"device_timeout_seconds": 5},
        {"id": 2},
    ],
)
def test_settings_outside_allowed_ranges_are_rejected(db, values):
    db.add(Setting(**values))
    with pytest.raises(REJECTED):
        db.commit()


@pytest.mark.parametrize(
    "row",
    [
        User(username="x", email="x@example.com", password_hash="x", role="superuser"),
        Space(id="A-09", name="Test", occupancy_state="error"),
    ],
)
def test_unknown_roles_and_states_are_rejected(db, row):
    db.add(row)
    with pytest.raises(REJECTED):
        db.commit()


# --- Passwords ------------------------------------------------------------------


def test_passwords_longer_than_72_bytes_are_rejected():
    with pytest.raises(ValueError):
        hash_password("a" * 73)
    assert verify_password("a" * 73, hash_password("a" * 72)) is False


# --- Connection options -------------------------------------------------------------


def test_mysql_uses_read_committed_so_locked_checks_see_saved_rows():
    """Regression test for the double reservation found in STD RUN-02 (REPEATABLE READ snapshot)."""
    from app.database import engine_options

    assert engine_options("mysql+pymysql://u:p@localhost/smartspot") == {"isolation_level": "READ COMMITTED"}
    assert engine_options("sqlite:///./smartspot.db") == {"connect_args": {"check_same_thread": False}}
