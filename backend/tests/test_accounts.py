"""Register, log in, log out, own profile and role checks (FR-01 to FR-08, NFR-S03)."""

from datetime import timedelta

import jwt
import pytest
from fastapi import Depends

from app.core.auth import REFRESH_HEADER, require_roles
from app.core.security import hash_password, verify_password
from app.core.tokens import create_token, decode_token
from app.main import app
from app.models import RevokedToken, User
from app.models.types import utc_now

PASSWORD = "correct-horse-1"


def make_user(db, username="maria", email="maria@example.com", role="customer", active=True) -> User:
    user = User(username=username, email=email, password_hash=hash_password(PASSWORD), role=role, active=active)
    db.add(user)
    db.commit()
    return user


def login(api, identifier="maria", password=PASSWORD):
    return api.post("/api/v1/auth/login", json={"identifier": identifier, "password": password})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# --- Register (FR-01, FR-02) -------------------------------------------------------


def test_register_creates_a_customer_with_a_hashed_password(api, db):
    response = api.post(
        "/api/v1/auth/register",
        json={"username": "maria.r", "email": "Maria@Example.com", "password": PASSWORD, "role": "administrator"},
    )
    assert response.status_code == 201
    body = response.json()
    expected = {"username": "maria.r", "email": "maria@example.com", "role": "customer", "active": True}
    assert body == {"id": body["id"]} | expected  # email saved in lowercase; role always customer

    user = db.get(User, body["id"])
    assert user.password_hash != PASSWORD
    assert verify_password(PASSWORD, user.password_hash)


@pytest.mark.parametrize(
    ("username", "email", "code", "field"),
    [
        ("MARIA", "new@example.com", "username_taken", "username"),
        ("someone", "MARIA@example.com", "email_taken", "email"),
    ],
)
def test_register_rejects_a_used_username_or_email(api, db, username, email, code, field):
    make_user(db)
    response = api.post("/api/v1/auth/register", json={"username": username, "email": email, "password": PASSWORD})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["field"] == field


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"username": "ab"}, "username"),
        ({"username": "maria@home"}, "username"),
        ({"email": "not-an-email"}, "email"),
        ({"password": "short"}, "password"),
        ({"password": "x" * 73}, "password"),
    ],
)
def test_register_validates_input(api, changes, field):
    body = {"username": "maria", "email": "maria@example.com", "password": PASSWORD} | changes
    response = api.post("/api/v1/auth/register", json=body)
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["field"] == field
    assert not error["message"].startswith("Value error")


# --- Login (FR-03, FR-04) ----------------------------------------------------------


@pytest.mark.parametrize("identifier", ["maria", "MARIA", "maria@example.com", " Maria@Example.com "])
def test_login_with_username_or_email(api, db, identifier):
    user = make_user(db)
    response = login(api, identifier)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in_seconds"] == 1800
    assert body["user"]["username"] == "maria"

    claims = decode_token(body["token"])
    assert claims["sub"] == str(user.id)
    assert claims["role"] == "customer"
    assert claims["exp"] - claims["iat"] == 1800


@pytest.mark.parametrize(("identifier", "password"), [("maria", "wrong-password"), ("nobody", PASSWORD)])
def test_wrong_credentials_get_the_same_answer(api, db, identifier, password):
    make_user(db)
    response = login(api, identifier, password)
    assert response.status_code == 401
    message = "Incorrect username, email or password."
    assert response.json() == {"error": {"code": "invalid_credentials", "message": message}}


def test_deactivated_account_cannot_log_in(api, db):
    make_user(db, active=False)
    response = login(api)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_inactive"


# --- Tokens (NFR-S03) --------------------------------------------------------------


def test_requests_without_a_valid_token_are_rejected(api, db):
    user = make_user(db)
    expired = create_token(user.id, "customer", now=utc_now() - timedelta(minutes=31))
    claims = {"sub": str(user.id), "role": "administrator", "jti": "x", "exp": utc_now() + timedelta(minutes=5)}
    forged = jwt.encode(claims, "signed-with-a-different-secret-123", algorithm="HS256")

    for headers in [{}, bearer("not-a-token"), bearer(expired), bearer(forged), {"Authorization": "Basic abc"}]:
        response = api.get("/api/v1/me", headers=headers)
        assert response.status_code == 401, headers
        assert response.json()["error"]["code"] == "unauthenticated"


def test_token_of_a_deleted_user_is_rejected(api):
    response = api.get("/api/v1/me", headers=bearer(create_token(999, "customer")))
    assert response.status_code == 401


def test_each_request_returns_a_refreshed_token_for_the_same_session(api, db):
    make_user(db)
    old = create_token(1, "customer", jti="session-1", now=utc_now() - timedelta(minutes=20))
    response = api.get("/api/v1/me", headers=bearer(old))
    assert response.status_code == 200

    new = response.headers[REFRESH_HEADER]
    old_claims, new_claims = decode_token(old), decode_token(new)
    assert new_claims["jti"] == "session-1"
    assert new_claims["exp"] - old_claims["exp"] >= 20 * 60 - 5  # about 20 more minutes
    assert api.get("/api/v1/me", headers=bearer(new)).status_code == 200


def test_browser_can_read_the_refreshed_token_header(api, db):
    make_user(db)
    token = login(api).json()["token"]
    response = api.get("/api/v1/me", headers=bearer(token) | {"Origin": "http://localhost:5173"})
    assert REFRESH_HEADER.lower() in response.headers["access-control-expose-headers"].lower()


def test_deactivating_a_user_ends_their_sessions(api, db):
    user = make_user(db)
    token = login(api).json()["token"]
    user.active = False
    db.commit()
    response = api.get("/api/v1/me", headers=bearer(token))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_inactive"


# --- Logout (FR-08) ----------------------------------------------------------------


def test_logout_ends_every_token_of_the_session(api, db):
    make_user(db)
    first = login(api).json()["token"]
    refreshed = api.get("/api/v1/me", headers=bearer(first)).headers[REFRESH_HEADER]

    response = api.post("/api/v1/auth/logout", headers=bearer(refreshed))
    assert response.status_code == 204
    assert REFRESH_HEADER not in response.headers

    for token in (first, refreshed):
        response = api.get("/api/v1/me", headers=bearer(token))
        assert response.status_code == 401
    assert api.post("/api/v1/auth/logout", headers=bearer(first)).status_code == 401


def test_logout_does_not_affect_other_sessions(api, db):
    make_user(db)
    phone, laptop = login(api).json()["token"], login(api).json()["token"]
    api.post("/api/v1/auth/logout", headers=bearer(phone))
    assert api.get("/api/v1/me", headers=bearer(laptop)).status_code == 200


def test_logout_removes_old_revoked_rows(api, db):
    make_user(db)
    db.add(RevokedToken(jti="old", expires_at=utc_now() - timedelta(minutes=1)))
    db.commit()
    api.post("/api/v1/auth/logout", headers=bearer(login(api).json()["token"]))
    db.expire_all()
    assert db.get(RevokedToken, "old") is None
    assert db.query(RevokedToken).count() == 1


# --- Own profile (FR-07) -----------------------------------------------------------


def test_get_and_update_own_profile(api, db):
    make_user(db)
    headers = bearer(login(api).json()["token"])
    assert api.get("/api/v1/me", headers=headers).json()["email"] == "maria@example.com"

    response = api.patch("/api/v1/me", headers=headers, json={"username": "maria.r", "email": "MR@example.com"})
    assert response.status_code == 200
    assert response.json()["username"] == "maria.r"
    assert response.json()["email"] == "mr@example.com"
    assert login(api, "maria.r").status_code == 200


def test_update_profile_cannot_take_another_users_name_or_change_role(api, db):
    make_user(db)
    make_user(db, username="luis", email="luis@example.com")
    headers = bearer(login(api).json()["token"])

    response = api.patch("/api/v1/me", headers=headers, json={"username": "Luis"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "username_taken"

    # Keeping your own username (any case) is fine; role is not a field you can change.
    response = api.patch("/api/v1/me", headers=headers, json={"username": "Maria", "role": "administrator"})
    assert response.status_code == 200
    assert response.json()["role"] == "customer"


def test_update_profile_needs_at_least_one_field(api, db):
    make_user(db)
    response = api.patch("/api/v1/me", headers=bearer(login(api).json()["token"]), json={})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


# --- Roles (FR-05) -----------------------------------------------------------------


@pytest.fixture
def admin_only_route():
    """A temporary endpoint only administrators may call, to test require_roles."""

    @app.get("/test/admin-only")
    def admin_only(user=Depends(require_roles("administrator"))):  # noqa: B008
        return {"username": user.username}

    yield "/test/admin-only"
    app.router.routes.pop()


def test_role_check(api, db, admin_only_route):
    make_user(db)
    make_user(db, username="admin", email="admin@example.com", role="administrator")

    customer = bearer(login(api, "maria").json()["token"])
    response = api.get(admin_only_route, headers=customer)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"

    admin = bearer(login(api, "admin").json()["token"])
    assert api.get(admin_only_route, headers=admin).json() == {"username": "admin"}


def test_role_is_read_from_the_database_not_the_token(api, db, admin_only_route):
    user = make_user(db, role="administrator")
    token = login(api).json()["token"]
    user.role = "customer"
    db.commit()
    assert api.get(admin_only_route, headers=bearer(token)).status_code == 403
