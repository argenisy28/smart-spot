import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  (registers every table)
from app.database import Base, get_db
from app.main import app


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
