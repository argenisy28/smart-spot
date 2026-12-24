"""Accounts: register, log in, log out and own profile (FR-01 to FR-08)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthSession, CurrentUser, authenticate
from app.core.errors import ApiError
from app.core.security import hash_password, verify_password
from app.core.tokens import TOKEN_LIFETIME, create_token
from app.database import get_db
from app.models import RevokedToken, User
from app.models.types import utc_now
from app.schemas.user import LoginRequest, LoginResponse, RegisterRequest, UpdateMeRequest, UserOut

router = APIRouter(tags=["Accounts"])

Db = Annotated[Session, Depends(get_db)]

# Checked with bcrypt when the user doesn't exist, so a wrong username takes as long
# as a wrong password and the response time doesn't reveal which accounts exist.
_DUMMY_HASH = hash_password("not-a-real-password")


def _find_by_username(db: Session, username: str) -> User | None:
    # Compared without case, the same way MySQL does, so SQLite and MySQL agree.
    return db.scalar(select(User).where(func.lower(User.username) == username.lower()))


def _find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


def _check_available(db: Session, username: str | None, email: str | None, me: User | None = None) -> None:
    """Raise 409 if another account already uses the username or email (FR-02)."""
    if username is not None:
        other = _find_by_username(db, username)
        if other is not None and other is not me:
            raise ApiError(409, "username_taken", "That username is already in use.", "username")
    if email is not None:
        other = _find_by_email(db, email)
        if other is not None and other is not me:
            raise ApiError(409, "email_taken", "That email is already in use.", "email")


def _commit_or_conflict(db: Session, username: str | None, email: str | None, me: User | None = None) -> None:
    """Commit; if two requests raced for the same username or email, answer 409 instead of 500."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        _check_available(db, username, email, me)
        raise


@router.post(
    "/auth/register", status_code=201, response_model=UserOut, summary="Create a Customer account (FR-01, FR-02)"
)
def register(body: RegisterRequest, db: Db) -> User:
    _check_available(db, body.username, body.email)
    user = User(username=body.username, email=body.email, password_hash=hash_password(body.password), role="customer")
    db.add(user)
    _commit_or_conflict(db, body.username, body.email)
    db.refresh(user)
    return user


@router.post("/auth/login", response_model=LoginResponse, summary="Log in with username or email (FR-03, FR-04)")
def login(body: LoginRequest, db: Db) -> LoginResponse:
    identifier = body.identifier.strip()
    user = _find_by_email(db, identifier) if "@" in identifier else _find_by_username(db, identifier)

    password_ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not password_ok:
        # Same message for both cases, so it doesn't reveal which accounts exist (FR-04).
        raise ApiError(401, "invalid_credentials", "Incorrect username, email or password.")
    if not user.active:
        raise ApiError(403, "account_inactive", "This account has been deactivated.")

    return LoginResponse(
        token=create_token(user.id, user.role),
        expires_in_seconds=int(TOKEN_LIFETIME.total_seconds()),
        user=UserOut.model_validate(user),
    )


@router.post("/auth/logout", status_code=204, summary="End the session and revoke the token (FR-08)")
def logout(session: Annotated[AuthSession, Depends(authenticate)], db: Db) -> Response:
    now = utc_now()
    # Every token of this session expires at most 30 minutes from now, so the row
    # is needed only until then. Rows from earlier logouts that already expired are removed.
    db.execute(delete(RevokedToken).where(RevokedToken.expires_at < now))
    db.add(RevokedToken(jti=session.claims["jti"], expires_at=now + TOKEN_LIFETIME))
    db.commit()
    return Response(status_code=204)


@router.get("/me", response_model=UserOut, summary="View own profile (FR-07)")
def get_me(user: CurrentUser) -> User:
    return user


@router.patch("/me", response_model=UserOut, summary="Change own username or email (FR-07)")
def update_me(body: UpdateMeRequest, user: CurrentUser, db: Db) -> User:
    # `user` was loaded with this same request's database session, so it can be changed directly.
    _check_available(db, body.username, body.email, user)
    if body.username is not None:
        user.username = body.username
    if body.email is not None:
        user.email = body.email
    _commit_or_conflict(db, body.username, body.email, user)
    db.refresh(user)
    return user
