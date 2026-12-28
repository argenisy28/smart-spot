"""QR pass, entrance validation and access log (FR-26 to FR-31, NFR-S05)."""

from datetime import datetime, timedelta

import pytest

from app.models import AccessEvent, Reservation, Setting, Space, User
from app.models.types import utc_now

USERS = {1: ("maria", "customer"), 2: ("luis", "customer"), 3: ("manager", "manager"), 4: ("admin", "administrator")}


@pytest.fixture
def facility(db):
    db.add(Setting(id=1))
    for n in range(1, 3):
        db.add(Space(id=f"A-0{n}", name=f"Level 1, space {n}"))
    for user_id, (name, role) in USERS.items():
        db.add(User(id=user_id, username=name, email=f"{name}@example.com", password_hash="x", role=role))
    db.commit()
    return db


@pytest.fixture
def as_user(auth_header):
    return lambda user_id: auth_header(user_id, USERS[user_id][1])


def add_reservation(db, user_id=1, space_id="A-01", start_in=timedelta(minutes=3), status="scheduled", **extra):
    start = utc_now() + start_in
    reservation = Reservation(
        user_id=user_id,
        space_id=space_id,
        start_time=start,
        end_time=start + timedelta(hours=1),
        status=status,
        **extra,
    )
    db.add(reservation)
    db.commit()
    return reservation


def qr(api, as_user, reservation_id, user_id=1):
    return api.get(f"/api/v1/reservations/{reservation_id}/qr", headers=as_user(user_id))


def scan(api, as_user, credential):
    return api.post("/api/v1/access/validate", headers=as_user(4), json={"credential": credential})


# --- QR pass (FR-30, NFR-S05) --------------------------------------------------------


def test_owner_gets_a_qr_pass_without_personal_data(api, facility, as_user):
    r = add_reservation(facility)
    response = qr(api, as_user, r.id)
    assert response.status_code == 200
    body = response.json()
    assert body["reservation_id"] == r.id
    value = body["qr_value"]
    assert value.startswith("SSQR1.") and len(value) > 40
    for personal in ("maria", "example.com", "A-01"):
        assert personal not in value.removeprefix("SSQR1.")
    assert body["valid_from"].endswith("-04:00")


def test_window_is_5_minutes_before_to_15_after_the_start(api, facility, as_user):
    r = add_reservation(facility, start_in=timedelta(hours=1))
    body = qr(api, as_user, r.id).json()
    valid_from, valid_until = datetime.fromisoformat(body["valid_from"]), datetime.fromisoformat(body["valid_until"])
    assert abs(valid_from - (r.start_time - timedelta(minutes=5))) < timedelta(seconds=1)
    assert abs(valid_until - (r.start_time + timedelta(minutes=15))) < timedelta(seconds=1)


def test_the_pass_is_the_same_every_time_and_differs_between_reservations(api, facility, as_user):
    a = add_reservation(facility)
    b = add_reservation(facility, user_id=2, space_id="A-02")
    first, second = qr(api, as_user, a.id).json()["qr_value"], qr(api, as_user, a.id).json()["qr_value"]
    assert first == second
    assert qr(api, as_user, b.id, user_id=2).json()["qr_value"] != first


def test_only_the_owner_gets_the_pass(api, facility, as_user):
    r = add_reservation(facility)
    for user_id in (2, 3, 4):
        response = qr(api, as_user, r.id, user_id)
        assert response.status_code == 404, user_id
        assert response.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize("status", ["active", "completed", "canceled", "expired"])
def test_no_pass_unless_scheduled(api, facility, as_user, status):
    r = add_reservation(facility, status=status)
    response = qr(api, as_user, r.id)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "credential_unavailable"


def test_server_stores_only_a_hash(api, facility, as_user):
    r = add_reservation(facility)
    value = qr(api, as_user, r.id).json()["qr_value"]
    facility.refresh(r)
    assert r.qr_token_hash is not None and value not in r.qr_token_hash and len(r.qr_token_hash) == 64


# --- Entrance validation (FR-26 to FR-28, FR-31) ---------------------------------------


def test_valid_pass_lets_the_car_in_once(api, facility, as_user):
    r = add_reservation(facility)
    value = qr(api, as_user, r.id).json()["qr_value"]

    response = scan(api, as_user, value)
    assert response.status_code == 200
    body = response.json()
    assert (body["decision"], body["reason"]) == ("allow", "ok")
    assert (body["reservation_id"], body["user_id"], body["space_id"]) == (r.id, 1, "A-01")
    facility.refresh(r)
    assert r.status == "active" and r.entered_at is not None

    again = scan(api, as_user, value).json()
    assert (again["decision"], again["reason"]) == ("deny", "already_used")


@pytest.mark.parametrize(
    ("start_in", "decision"),
    [
        (timedelta(minutes=6), "deny"),  # too early
        (timedelta(minutes=4), "allow"),  # within 5 minutes before
        (timedelta(minutes=-14), "allow"),  # within 15 minutes after
    ],
)
def test_entry_window(api, facility, as_user, start_in, decision):
    r = add_reservation(facility, start_in=start_in)
    body = scan(api, as_user, qr(api, as_user, r.id).json()["qr_value"]).json()
    assert body["decision"] == decision
    if decision == "deny":
        assert body["reason"] == "outside_window"


def test_too_late_is_denied(api, facility, as_user):
    r = add_reservation(facility, start_in=timedelta(minutes=-10))
    value = qr(api, as_user, r.id).json()["qr_value"]
    r.start_time = utc_now() - timedelta(minutes=16)  # time passes; nothing has marked it expired yet
    facility.commit()
    assert scan(api, as_user, value).json()["reason"] == "outside_window"


def test_window_follows_the_settings(api, facility, as_user):
    facility.get(Setting, 1).early_entry_minutes = 10
    facility.commit()
    r = add_reservation(facility, start_in=timedelta(minutes=8))
    assert scan(api, as_user, qr(api, as_user, r.id).json()["qr_value"]).json()["decision"] == "allow"


@pytest.mark.parametrize("status", ["canceled", "expired"])
def test_canceled_or_expired_reservation_is_denied(api, facility, as_user, status):
    r = add_reservation(facility)
    value = qr(api, as_user, r.id).json()["qr_value"]
    r.status = status
    facility.commit()
    assert scan(api, as_user, value).json()["reason"] == status


def test_deactivated_customer_is_denied(api, facility, as_user):
    r = add_reservation(facility)
    value = qr(api, as_user, r.id).json()["qr_value"]
    facility.get(User, 1).active = False
    facility.commit()
    body = scan(api, as_user, value).json()
    assert (body["decision"], body["reason"]) == ("deny", "account_inactive")


@pytest.mark.parametrize(
    ("credential", "reason"),
    [("", "unreadable"), ("   ", "unreadable"), ("SSQR1.made-up", "unknown"), ("hello", "unknown")],
)
def test_unreadable_or_unknown_codes(api, facility, as_user, credential, reason):
    body = scan(api, as_user, credential).json()
    assert (body["decision"], body["reason"]) == ("deny", reason)
    assert body["reservation_id"] is None and body["user_id"] is None


def test_only_administrators_can_validate(api, facility, as_user):
    for user_id in (1, 3):
        response = api.post("/api/v1/access/validate", headers=as_user(user_id), json={"credential": "x"})
        assert response.status_code == 403
    assert api.post("/api/v1/access/validate", json={"credential": "x"}).status_code == 401


# --- Access log (FR-29) ----------------------------------------------------------------


def test_every_decision_is_logged_newest_first(api, facility, as_user):
    r = add_reservation(facility)
    value = qr(api, as_user, r.id).json()["qr_value"]
    scan(api, as_user, "")
    scan(api, as_user, value)
    scan(api, as_user, value)
    assert facility.query(AccessEvent).count() == 3

    for staff in (3, 4):
        events = api.get("/api/v1/access/events", headers=as_user(staff)).json()
        assert [e["reason"] for e in events] == ["already_used", "ok", "unreadable"]
        assert events[0]["decided_at"].endswith("-04:00")


def test_access_log_filters_and_permissions(api, facility, as_user):
    facility.add(AccessEvent(decided_at=utc_now() - timedelta(days=2), decision="deny", reason="unknown"))
    facility.commit()
    scan(api, as_user, "")
    since = (utc_now() - timedelta(days=1)).isoformat()
    events = api.get("/api/v1/access/events", headers=as_user(3), params={"from": since}).json()
    assert [e["reason"] for e in events] == ["unreadable"]
    until = (utc_now() - timedelta(days=1)).isoformat()
    events = api.get("/api/v1/access/events", headers=as_user(3), params={"to": until}).json()
    assert [e["reason"] for e in events] == ["unknown"]
    assert api.get("/api/v1/access/events", headers=as_user(1)).status_code == 403
