from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_key
from app.database import get_db
from app.main import app
from app.models import Device, Space

URL = "/api/v1/devices/reports"
HEADERS = {"X-Device-Key": "test-key"}


@pytest.fixture
def client(db):
    board = Device(id="GW-01", name="Board", key_hash=hash_key("test-key"))
    board.spaces = [Space(id=f"A-0{i}", name=str(i)) for i in range(1, 5)]
    db.add(board)
    db.add(Space(id="B-01", name="Unassigned"))
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        del app.dependency_overrides[get_db]


@pytest.fixture
def report():
    return {
        "device_id": "GW-01",
        "readings": [{"space_id": f"A-0{i}", "state": "vacant"} for i in range(1, 5)],
    }


def test_full_report_and_heartbeat(client, db, report):
    report["readings"][0].update(state="occupied", distance_cm=12.5)
    for _ in range(2):
        response = client.post(URL, headers=HEADERS, json=report)
        assert response.status_code == 200
        result = response.json()
        assert result["accepted"] is True
        assert result["readings_applied"] == 4
        received = datetime.fromisoformat(result["received_at"].replace("Z", "+00:00"))
        db.expire_all()
        assert db.get(Device, "GW-01").last_seen_at == received
        for reading in report["readings"]:
            space = db.get(Space, reading["space_id"])
            assert space.occupancy_state == reading["state"]
            assert space.last_valid_report_at == received
        assert db.get(Space, "B-01").last_valid_report_at is None


def test_partial_report_preserves_omitted_space(client, db, report, monkeypatch):
    first = datetime(2026, 12, 15, tzinfo=timezone.utc)
    second = first + timedelta(seconds=5)
    times = iter([first, second])
    monkeypatch.setattr("app.device_reports.utc_now", lambda: next(times))
    assert client.post(URL, headers=HEADERS, json=report).status_code == 200

    report["readings"] = [r for r in report["readings"] if r["space_id"] != "A-03"]
    report["readings"][0]["state"] = "occupied"
    response = client.post(URL, headers=HEADERS, json=report)
    assert response.status_code == 200
    assert response.json()["readings_applied"] == 3
    db.expire_all()
    assert db.get(Device, "GW-01").last_seen_at == second
    omitted = db.get(Space, "A-03")
    assert omitted.last_valid_report_at == first
    assert omitted.occupancy_state == "vacant"
    for reading in report["readings"]:
        space = db.get(Space, reading["space_id"])
        assert space.last_valid_report_at == second
        assert space.occupancy_state == reading["state"]


@pytest.mark.parametrize("body", ['{', '{}', '{"device_id":"GW-01","readings":[]}'])
def test_invalid_body(client, body):
    response = client.post(URL, headers={**HEADERS, "Content-Type": "application/json"}, content=body)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize("case", ["missing", "wrong", "unknown", "inactive"])
def test_unauthorized(client, db, report, case):
    headers = HEADERS
    if case == "missing":
        headers = {}
    elif case == "wrong":
        headers = {"X-Device-Key": "wrong"}
    elif case == "unknown":
        report["device_id"] = "GW-02"
    else:
        db.get(Device, "GW-01").active = False
        db.commit()
    response = client.post(URL, headers=headers, json=report)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "device_unauthorized"
    assert db.get(Device, "GW-01").last_seen_at is None


@pytest.mark.parametrize("change,status,code", [
    ({"state": "unknown"}, 400, "unsupported_state"),
    ({"space_id": "A-01"}, 400, "validation_error"),
    ({"distance_cm": "12"}, 400, "validation_error"),
    ({"space_id": "B-01"}, 422, "space_not_assigned"),
    ({"space_id": "missing"}, 422, "space_not_assigned"),
])
def test_rejection_is_atomic(client, db, report, change, status, code):
    assert client.post(URL, headers=HEADERS, json=report).status_code == 200
    previous = db.get(Device, "GW-01").last_seen_at
    report["readings"][0]["state"] = "occupied"
    report["readings"][-1].update(change)
    response = client.post(URL, headers=HEADERS, json=report)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    board = db.get(Device, "GW-01")
    assert board.last_seen_at == previous
    for space in board.spaces:
        assert space.occupancy_state == "vacant"
        assert space.last_valid_report_at == previous
