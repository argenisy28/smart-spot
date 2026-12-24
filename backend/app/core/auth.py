"""Who is calling: dependencies that check the login token and the role (FR-05, FR-08, NFR-S03).

Use in an endpoint:
    user: CurrentUser                                   any logged-in role
    user: Annotated[User, Depends(require_roles("administrator"))]   only these roles

Every successful request returns a fresh token in the X-Refreshed-Token header,
so a user who keeps using the app stays logged in and an idle user is logged out
30 minutes after the last request.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.tokens import InvalidToken, create_token, decode_token
from app.database import get_db
from app.models import RevokedToken, User

REFRESH_HEADER = "X-Refreshed-Token"

# auto_error=False so a missing token gets our contract error instead of FastAPI's.
_bearer = HTTPBearer(auto_error=False)


@dataclass
class AuthSession:
    """The logged-in user and the claims of the token they sent."""

    user: User
    claims: dict


def _unauthenticated(message: str = "Please log in.") -> ApiError:
    return ApiError(401, "unauthenticated", message)


def authenticate(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthSession:
    """Check the token without refreshing it (used by logout)."""
    if credentials is None:
        raise _unauthenticated()
    try:
        claims = decode_token(credentials.credentials)
    except InvalidToken:
        raise _unauthenticated("Your session is invalid or has expired. Please log in again.") from None

    if db.get(RevokedToken, claims["jti"]) is not None:
        raise _unauthenticated("You have logged out. Please log in again.")

    user = db.get(User, int(claims["sub"]))
    if user is None:
        raise _unauthenticated("Your session is invalid or has expired. Please log in again.")
    if not user.active:
        raise ApiError(403, "account_inactive", "This account has been deactivated.")
    return AuthSession(user=user, claims=claims)


def current_user(session: Annotated[AuthSession, Depends(authenticate)], response: Response) -> User:
    """The logged-in user. Also sends the refreshed token for the same session."""
    response.headers[REFRESH_HEADER] = create_token(session.user.id, session.user.role, jti=session.claims["jti"])
    return session.user


CurrentUser = Annotated[User, Depends(current_user)]


def require_roles(*roles: str):
    """A dependency that allows only the given roles (FR-05). The role is read from the
    database, not the token, so a role change takes effect on the next request."""

    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise ApiError(403, "forbidden", "Your role can't perform this action.")
        return user

    return check
