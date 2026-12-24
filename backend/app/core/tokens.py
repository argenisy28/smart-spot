"""Login tokens (JWT) for users (NFR-S03, FR-08).

A token carries sub (user id), role, jti and exp. The jti identifies the login
session: refreshed tokens keep the same jti, so logout ends every token of that
session at once, including older ones the browser received earlier.
"""

import secrets
from datetime import datetime, timedelta

import jwt

from app.config import settings
from app.models.types import utc_now

ALGORITHM = "HS256"
TOKEN_LIFETIME = timedelta(minutes=30)


class InvalidToken(Exception):
    """The token is missing a claim, badly signed, malformed or expired."""


def create_token(user_id: int, role: str, jti: str | None = None, now: datetime | None = None) -> str:
    """A token valid for 30 minutes. Pass the current jti to refresh an existing session."""
    issued = now or utc_now()
    claims = {
        "sub": str(user_id),
        "role": role,
        "jti": jti or secrets.token_hex(16),
        "iat": issued,
        "exp": issued + TOKEN_LIFETIME,
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    """Check the signature and expiration; return the claims."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "role", "jti", "exp"]},
        )
        int(claims["sub"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise InvalidToken from exc
    return claims
