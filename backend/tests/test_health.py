from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.database import get_db
from app.main import app

client = TestClient(app)


def test_health_returns_ok_when_database_is_running():
    """Integration check: needs MySQL running with the smartspot database."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


class BrokenSession:
    """Fake database session that fails like MySQL being down."""

    def execute(self, *args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("database is down"))


def broken_get_db():
    yield BrokenSession()


def test_health_returns_503_when_database_is_down():
    app.dependency_overrides[get_db] = broken_get_db
    try:
        response = client.get("/api/v1/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
