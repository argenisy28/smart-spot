from datetime import datetime, timedelta, timezone

from app.models import Device, Reservation, Setting, Space, User
from app.models.types import utc_now
from app.services.space_status import list_spaces

NOW = datetime(2026, 12, 11, 18, 0, tzinfo=timezone.utc)  # 2:00 PM in Puerto Rico


def facility(db, last_report=NOW - timedelta(seconds=3)):
    """Settings, GW-01 and spaces A-01 to A-04, all vacant with a recent report."""
    db.add(Setting(id=1))
    db.add(Device(id="GW-01", name="Prototype board", key_hash="x" * 64))
    db.add(User(id=1, username="maria", email="maria@example.com", password_hash="x"))
    for n in range(1, 5):
        db.add(Space(id=f"A-0{n}", name=f"Level 1, space {n}", device_id="GW-01", occupancy_state="vacant", last_valid_report_at=last_report))
    db.commit()


def statuses(db, now=NOW):
    return {s.id: s.status for s in list_spaces(db, now)}


def reserve(db, space_id, start, end, status="scheduled"):
    db.add(Reservation(user_id=1, space_id=space_id, start_time=start, end_time=end, status=status))
    db.commit()


# --- Status rules (FR-12, FR-14) -------------------------------------------------


def test_vacant_spaces_with_recent_reports_are_available(db):
    facility(db)
    assert statuses(db) == {"A-01": "available", "A-02": "available", "A-03": "available", "A-04": "available"}


def test_occupied_space(db):
    facility(db)
    db.get(Space, "A-02").occupancy_state = "occupied"
    db.commit()
    assert statuses(db)["A-02"] == "occupied"


def test_space_without_a_report_in_15_seconds_is_unavailable(db):
    facility(db)
    db.get(Space, "A-03").last_valid_report_at = NOW - timedelta(seconds=16)
    db.commit()
    result = {s.id: s for s in list_spaces(db, NOW)}
    assert result["A-03"].status == "unavailable"
    assert result["A-03"].occupancy.outdated is True
    assert result["A-04"].status == "available"  # other spaces of the same board are unaffected


def test_space_that_never_reported_is_unavailable(db):
    facility(db, last_report=None)
    assert set(statuses(db).values()) == {"unavailable"}


def test_device_timeout_setting_is_used(db):
    facility(db, last_report=NOW - timedelta(seconds=30))
    db.get(Setting, 1).device_timeout_seconds = 60
    db.commit()
    assert statuses(db)["A-01"] == "available"


def test_disabled_space_is_unavailable(db):
    facility(db)
    db.get(Space, "A-01").enabled_for_reservations = False
    db.commit()
    assert statuses(db)["A-01"] == "unavailable"


def test_reserved_from_five_minutes_before_start_until_the_end(db):
    facility(db)
    reserve(db, "A-01", NOW + timedelta(minutes=5), NOW + timedelta(hours=2))
    reserve(db, "A-02", NOW + timedelta(minutes=6), NOW + timedelta(hours=2))  # too early to show yet
    reserve(db, "A-03", NOW - timedelta(hours=2), NOW)  # already ended
    assert statuses(db) == {"A-01": "reserved", "A-02": "available", "A-03": "available", "A-04": "available"}


def test_canceled_and_expired_reservations_do_not_reserve(db):
    facility(db)
    reserve(db, "A-01", NOW - timedelta(minutes=10), NOW + timedelta(hours=1), status="canceled")
    reserve(db, "A-02", NOW - timedelta(minutes=10), NOW + timedelta(hours=1), status="expired")
    reserve(db, "A-03", NOW - timedelta(minutes=10), NOW + timedelta(hours=1), status="active")
    assert statuses(db) == {"A-01": "available", "A-02": "available", "A-03": "reserved", "A-04": "available"}


def test_precedence_unavailable_then_occupied_then_reserved(db):
    facility(db)
    reserve(db, "A-01", NOW - timedelta(minutes=10), NOW + timedelta(hours=1))
    reserve(db, "A-02", NOW - timedelta(minutes=10), NOW + timedelta(hours=1))
    db.get(Space, "A-01").occupancy_state = "occupied"  # occupied beats reserved
    db.get(Space, "A-02").occupancy_state = "occupied"
    db.get(Space, "A-02").last_valid_report_at = NOW - timedelta(minutes=5)  # outdated beats occupied
    db.commit()
    assert statuses(db)["A-01"] == "occupied"
    assert statuses(db)["A-02"] == "unavailable"


# --- Endpoints -------------------------------------------------------------------


def test_get_spaces_returns_the_contract_shape_in_facility_time(api, db, auth_header):
    facility(db, last_report=utc_now() - timedelta(seconds=2))
    response = api.get("/api/v1/spaces", headers=auth_header(1))
    assert response.status_code == 200
    body = response.json()
    assert [s["id"] for s in body] == ["A-01", "A-02", "A-03", "A-04"]
    first = body[0]
    assert set(first) == {"id", "name", "status", "enabled_for_reservations", "hourly_rate_cents", "occupancy"}
    assert first["hourly_rate_cents"] == 200
    assert first["status"] == "available"
    assert first["occupancy"]["state"] == "vacant"
    assert first["occupancy"]["outdated"] is False
    assert first["occupancy"]["last_valid_report_at"].endswith("-04:00")  # Puerto Rico time


def test_get_one_space(api, db, auth_header):
    facility(db, last_report=utc_now())
    response = api.get("/api/v1/spaces/A-02", headers=auth_header(1))
    assert response.status_code == 200
    assert response.json()["id"] == "A-02"


def test_unknown_space_returns_contract_error(api, db, auth_header):
    facility(db)
    response = api.get("/api/v1/spaces/Z-99", headers=auth_header(1))
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Space Z-99 doesn't exist."}}


def test_spaces_require_login(api, db):
    facility(db)
    response = api.get("/api/v1/spaces")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"
