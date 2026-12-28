"""Create, list, view and cancel reservations (FR-15 to FR-25, FR-36, FR-49)."""

from datetime import datetime, timedelta, timezone

import pytest

from app.models import Device, Reservation, Setting, Space, User
from app.models.types import utc_now
from app.services.reservations import estimated_cost_cents, update_statuses

URL = "/api/v1/reservations"
PR = timezone(timedelta(hours=-4))  # Puerto Rico


@pytest.fixture
def facility(db):
    """Settings, GW-01, spaces A-01 to A-04 with a fresh vacant reading, and four users."""
    db.add(Setting(id=1))
    db.add(Device(id="GW-01", name="Prototype board", key_hash="x" * 64))
    for n in range(1, 5):
        # A reading in the near future keeps the spaces "current" however long the test takes.
        db.add(
            Space(
                id=f"A-0{n}",
                name=f"Level 1, space {n}",
                device_id="GW-01",
                occupancy_state="vacant",
                last_valid_report_at=utc_now() + timedelta(minutes=10),
            )
        )
    for user_id, name, role in [
        (1, "maria", "customer"),
        (2, "luis", "customer"),
        (3, "manager", "manager"),
        (4, "admin", "administrator"),
    ]:
        db.add(User(id=user_id, username=name, email=f"{name}@example.com", password_hash="x", role=role))
    db.commit()
    return db


@pytest.fixture
def as_user(auth_header):
    """as_user(1) → headers for maria; 2 luis; 3 manager; 4 admin."""
    roles = {1: "customer", 2: "customer", 3: "manager", 4: "administrator"}
    return lambda user_id: auth_header(user_id, roles[user_id])


def period(start_in=timedelta(hours=1), length=timedelta(hours=2)):
    start = (utc_now() + start_in).astimezone(PR).replace(microsecond=0)
    return start, start + length


def body(space_id="A-01", start_in=timedelta(hours=1), length=timedelta(hours=2)):
    start, end = period(start_in, length)
    return {"space_id": space_id, "start_time": start.isoformat(), "end_time": end.isoformat()}


def reserve(api, as_user, user_id=1, **kwargs):
    return api.post(URL, headers=as_user(user_id), json=body(**kwargs))


def add_reservation(
    db, user_id=1, space_id="A-01", start_in=timedelta(hours=1), length=timedelta(hours=2), status="scheduled"
) -> Reservation:
    start, end = period(start_in, length)
    reservation = Reservation(user_id=user_id, space_id=space_id, start_time=start, end_time=end, status=status)
    db.add(reservation)
    db.commit()
    return reservation


def error_code(response):
    return response.json()["error"]["code"]


# --- Estimated cost (FR-49) ---------------------------------------------------------


@pytest.mark.parametrize(
    ("minutes", "rate", "cents"),
    [
        (30, 200, 100),
        (31, 200, 200),
        (70, 200, 300),
        (120, 200, 400),
        (240, 200, 800),
        (1, 200, 100),
        (30, 0, 0),
        (30, 151, 76),
    ],
)
def test_estimated_cost_counts_started_half_hours(minutes, rate, cents):
    start = datetime(2026, 12, 10, 15, 0, tzinfo=PR)
    assert estimated_cost_cents(start, start + timedelta(minutes=minutes), rate) == cents


# --- Create (FR-15 to FR-19) --------------------------------------------------------


def test_customer_reserves_a_space(api, facility, as_user):
    response = reserve(api, as_user, length=timedelta(minutes=70))
    assert response.status_code == 201
    r = response.json()
    assert r["space_id"] == "A-01"
    assert r["user_id"] == 1
    assert r["status"] == "scheduled"
    assert r["estimated_cost_cents"] == 300  # 1 h 10 min → 1.5 h × $2.00
    assert r["start_time"].endswith("-04:00")  # facility time (FR-25)
    assert r["entered_at"] is None and r["canceled_at"] is None
    assert set(r) == {
        "id",
        "space_id",
        "user_id",
        "start_time",
        "end_time",
        "status",
        "created_at",
        "entered_at",
        "canceled_at",
        "estimated_cost_cents",
    }


def test_cost_uses_the_rate_at_creation_time(api, facility, as_user):
    facility.get(Setting, 1).hourly_rate_cents = 300
    facility.commit()
    r = reserve(api, as_user, length=timedelta(hours=1)).json()
    facility.get(Setting, 1).hourly_rate_cents = 500
    facility.commit()
    assert api.get(f"{URL}/{r['id']}", headers=as_user(1)).json()["estimated_cost_cents"] == 300


def test_time_without_offset_is_facility_time(api, facility, as_user):
    start, end = period()
    naive = {
        "space_id": "A-01",
        "start_time": start.replace(tzinfo=None).isoformat(),
        "end_time": end.replace(tzinfo=None).isoformat(),
    }
    response = api.post(URL, headers=as_user(1), json=naive)
    assert response.status_code == 201
    assert response.json()["start_time"] == start.isoformat()


def test_only_customers_can_reserve(api, facility, as_user):
    for user_id in (3, 4):
        response = reserve(api, as_user, user_id)
        assert response.status_code == 403
        assert error_code(response) == "forbidden"
    assert api.post(URL, json=body()).status_code == 401


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"start_in": timedelta(minutes=-5)}, "start_in_past"),
        ({"length": timedelta(0)}, "invalid_period"),
        ({"length": timedelta(minutes=-30)}, "invalid_period"),
        ({"length": timedelta(hours=4, minutes=1)}, "too_long"),
        ({"start_in": timedelta(days=7, minutes=1)}, "too_far_ahead"),
    ],
)
def test_bad_times_are_rejected(api, facility, as_user, kwargs, code):
    response = reserve(api, as_user, **kwargs)
    assert response.status_code == 400
    assert error_code(response) == code


def test_limits_themselves_are_allowed(api, facility, as_user):
    assert reserve(api, as_user, 1, length=timedelta(hours=4)).status_code == 201
    assert reserve(api, as_user, 2, space_id="A-02", start_in=timedelta(days=7, seconds=-30)).status_code == 201


def test_starting_now_is_allowed(api, facility, as_user):
    assert reserve(api, as_user, start_in=timedelta(seconds=-30)).status_code == 201


def test_missing_field_is_a_validation_error(api, facility, as_user):
    response = api.post(URL, headers=as_user(1), json={"space_id": "A-01"})
    assert response.status_code == 400
    assert error_code(response) == "validation_error"


def test_unknown_space(api, facility, as_user):
    response = reserve(api, as_user, space_id="Z-99")
    assert response.status_code == 404
    assert error_code(response) == "unknown_space"


def test_disabled_space(api, facility, as_user):
    facility.get(Space, "A-01").enabled_for_reservations = False
    facility.commit()
    assert error_code(reserve(api, as_user)) == "space_disabled"


def test_space_without_current_sensor_data(api, facility, as_user):
    facility.get(Space, "A-01").last_valid_report_at = utc_now() - timedelta(seconds=16)
    facility.commit()
    response = reserve(api, as_user)
    assert response.status_code == 409
    assert error_code(response) == "space_outdated"


def test_occupied_space_only_blocks_reservations_starting_within_30_minutes(api, facility, as_user):
    facility.get(Space, "A-01").occupancy_state = "occupied"
    facility.commit()
    assert error_code(reserve(api, as_user, start_in=timedelta(minutes=29))) == "space_occupied"
    assert reserve(api, as_user, start_in=timedelta(minutes=31)).status_code == 201


def test_overlapping_reservations_are_rejected(api, facility, as_user):
    add_reservation(facility, user_id=2, start_in=timedelta(hours=2), length=timedelta(hours=2))
    response = reserve(api, as_user, start_in=timedelta(hours=3), length=timedelta(hours=2))
    assert response.status_code == 409
    assert error_code(response) == "time_conflict"
    assert "already reserved from" in response.json()["error"]["message"]


@pytest.mark.parametrize("status", ["active", "scheduled"])
def test_active_reservations_also_block(api, facility, as_user, status):
    add_reservation(facility, user_id=2, start_in=timedelta(minutes=-10), status=status)
    assert error_code(reserve(api, as_user, start_in=timedelta(minutes=30))) == "time_conflict"


def test_back_to_back_and_other_spaces_are_fine(api, facility, as_user):
    add_reservation(facility, user_id=2, start_in=timedelta(hours=1), length=timedelta(hours=2))
    assert reserve(api, as_user, 1, start_in=timedelta(hours=3), length=timedelta(hours=1)).status_code == 201
    add_reservation(facility, user_id=3, space_id="A-03", start_in=timedelta(hours=1))
    # canceled, expired and completed reservations don't block
    for status in ("canceled", "expired", "completed"):
        add_reservation(facility, user_id=3, space_id="A-04", status=status)
    facility.query(Reservation).filter_by(user_id=1).delete()
    facility.commit()
    assert reserve(api, as_user, 1, space_id="A-04").status_code == 201


def test_one_scheduled_reservation_per_customer(api, facility, as_user):
    assert reserve(api, as_user, space_id="A-01").status_code == 201
    response = reserve(api, as_user, space_id="A-02", start_in=timedelta(days=1))
    assert response.status_code == 409
    assert error_code(response) == "active_reservation_exists"


def test_after_canceling_the_customer_can_reserve_again(api, facility, as_user):
    first = reserve(api, as_user).json()
    api.post(f"{URL}/{first['id']}/cancel", headers=as_user(1))
    assert reserve(api, as_user, space_id="A-02").status_code == 201


# --- Statuses (FR-23, FR-24) --------------------------------------------------------


def test_no_entry_within_the_grace_period_expires(db, facility):
    late = add_reservation(facility, start_in=timedelta(minutes=-16))
    on_time = add_reservation(facility, user_id=2, space_id="A-02", start_in=timedelta(minutes=-14))
    short = add_reservation(
        facility, user_id=3, space_id="A-03", start_in=timedelta(minutes=-10), length=timedelta(minutes=10)
    )
    ended = add_reservation(
        facility, user_id=4, space_id="A-04", start_in=timedelta(hours=-2), length=timedelta(hours=1), status="active"
    )
    update_statuses(facility, utc_now())
    facility.expire_all()
    assert (late.status, on_time.status, short.status, ended.status) == ("expired", "scheduled", "expired", "completed")


def test_an_expired_reservation_frees_the_space_and_the_customer(api, facility, as_user):
    add_reservation(facility, start_in=timedelta(minutes=-20))
    assert reserve(api, as_user, start_in=timedelta(minutes=5)).status_code == 201


# --- List and view (FR-20, FR-32) ---------------------------------------------------


def test_customer_lists_only_own_scheduled_and_active(api, facility, as_user):
    mine = add_reservation(facility, user_id=1, space_id="A-01")
    add_reservation(facility, user_id=1, space_id="A-02", status="canceled")
    add_reservation(facility, user_id=2, space_id="A-03")
    response = api.get(URL, headers=as_user(1), params={"user_id": 2, "status": "canceled"})  # filters ignored
    assert [r["id"] for r in response.json()] == [mine.id]


def test_staff_list_everything_with_filters(api, facility, as_user):
    a = add_reservation(facility, user_id=1, space_id="A-01", start_in=timedelta(hours=1))
    b = add_reservation(facility, user_id=2, space_id="A-02", start_in=timedelta(hours=5), status="canceled")
    c = add_reservation(facility, user_id=2, space_id="A-03", start_in=timedelta(days=2))
    for staff in (3, 4):
        assert [r["id"] for r in api.get(URL, headers=as_user(staff)).json()] == [a.id, b.id, c.id]

    def ids(**params):
        return [r["id"] for r in api.get(URL, headers=as_user(3), params=params).json()]

    assert ids(user_id=2) == [b.id, c.id]
    assert ids(space_id="A-01") == [a.id]
    assert ids(status="canceled") == [b.id]
    to = (utc_now() + timedelta(days=1)).astimezone(PR).isoformat()
    assert ids(to=to) == [a.id, b.id]
    frm = (utc_now() + timedelta(hours=4)).astimezone(PR).replace(tzinfo=None).isoformat()  # facility time, no offset
    assert ids(**{"from": frm}) == [b.id, c.id]


def test_view_one_reservation(api, facility, as_user):
    r = add_reservation(facility, user_id=1)
    for user_id in (1, 3, 4):
        assert api.get(f"{URL}/{r.id}", headers=as_user(user_id)).status_code == 200
    response = api.get(f"{URL}/{r.id}", headers=as_user(2))  # another customer
    assert response.status_code == 404
    assert error_code(response) == "not_found"
    assert api.get(f"{URL}/999", headers=as_user(4)).status_code == 404


# --- Cancel (FR-21, FR-36) ----------------------------------------------------------


def test_owner_cancels(api, facility, as_user):
    r = add_reservation(facility, user_id=1)
    response = api.post(f"{URL}/{r.id}/cancel", headers=as_user(1))
    assert response.status_code == 200
    assert response.json()["status"] == "canceled"
    assert response.json()["canceled_at"].endswith("-04:00")


def test_administrator_cancels_any_reservation(api, facility, as_user):
    r = add_reservation(facility, user_id=1)
    assert api.post(f"{URL}/{r.id}/cancel", headers=as_user(4)).json()["status"] == "canceled"


def test_who_cannot_cancel(api, facility, as_user):
    r = add_reservation(facility, user_id=1)
    assert error_code(api.post(f"{URL}/{r.id}/cancel", headers=as_user(2))) == "not_found"  # another customer
    response = api.post(f"{URL}/{r.id}/cancel", headers=as_user(3))
    assert response.status_code == 403
    assert error_code(response) == "forbidden"


@pytest.mark.parametrize("status", ["active", "completed", "canceled", "expired"])
def test_only_scheduled_can_be_canceled(api, facility, as_user, status):
    r = add_reservation(facility, user_id=1, start_in=timedelta(minutes=-5), status=status)
    response = api.post(f"{URL}/{r.id}/cancel", headers=as_user(1))
    assert response.status_code == 409
    assert error_code(response) == "not_cancelable"


# --- Space status uses reservations ---------------------------------------------------


def test_reserved_space_shows_as_reserved_until_the_grace_period_ends(api, facility, as_user):
    add_reservation(facility, user_id=1, space_id="A-01", start_in=timedelta(minutes=3))
    add_reservation(facility, user_id=2, space_id="A-02", start_in=timedelta(minutes=-20))  # no-show
    statuses = {s["id"]: s["status"] for s in api.get("/api/v1/spaces", headers=as_user(1)).json()}
    assert statuses["A-01"] == "reserved"
    assert statuses["A-02"] == "available"
