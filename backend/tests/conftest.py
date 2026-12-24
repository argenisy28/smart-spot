import os

# Tests never read the real secret from .env; set one before the app is imported.
os.environ.setdefault("JWT_SECRET", "test-secret-used-only-by-pytest-0123456789")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402, F401  (registers every table)
from app.core.tokens import create_token  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def auth_header():
    """auth_header(user_id) gives headers for a request made by an existing user,
    without going through /auth/login."""

    def make(user_id: int, role: str = "customer") -> dict:
        return {"Authorization": f"Bearer {create_token(user_id, role)}"}

    return make


def memory_engine():
    """An empty in-memory SQLite database, so tests never touch real data."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def db():
    engine = memory_engine()
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def api(db):
    """A test client whose requests use the same in-memory database as the `db` fixture."""
    TestSession = sessionmaker(bind=db.get_bind(), autoflush=False)

    def override_get_db():
        with TestSession() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
