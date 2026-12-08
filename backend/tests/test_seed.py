from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.security import hash_key, verify_password
from app.database import Base
from app.models import Device, Setting, Space, User
from app.seed import seed


def new_session() -> Session:
    """An empty in-memory database, so the test never touches real data."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return Session(engine)


def test_seed_creates_the_team_test_data():
    with new_session() as db:
        key = seed(db, "Admin12345")

        admin = db.query(User).filter_by(username="admin").one()
        assert admin.role == "administrator"
        assert verify_password("Admin12345", admin.password_hash)

        device = db.get(Device, "GW-01")
        assert key is not None and device.key_hash == hash_key(key)

        assert [s.id for s in db.query(Space).order_by(Space.id)] == ["A-01", "A-02", "A-03", "A-04"]
        assert all(s.device_id == "GW-01" for s in db.query(Space))

        settings = db.get(Setting, 1)
        assert (settings.reservation_grace_minutes, settings.early_entry_minutes, settings.device_timeout_seconds) == (15, 5, 15)


def test_seed_can_run_twice_without_duplicates():
    with new_session() as db:
        seed(db, "Admin12345")
        assert seed(db, "Admin12345") is None  # GW-01 already exists, key unchanged
        assert db.query(User).count() == 1
        assert db.query(Space).count() == 4
