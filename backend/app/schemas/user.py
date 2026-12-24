"""Request and response bodies for accounts (API contract: User, RegisterRequest, LoginRequest,
LoginResponse, UpdateMeRequest)."""

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.core.security import MAX_PASSWORD_BYTES

Role = Literal["customer", "manager", "administrator"]

# Letters, digits, dot, dash and underscore. No "@", so a username can never be
# mistaken for an email when logging in with either one.
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _check_username(value: str) -> str:
    value = value.strip()
    if not 3 <= len(value) <= 50:
        raise ValueError("Username must be 3 to 50 characters.")
    if not USERNAME_PATTERN.match(value):
        raise ValueError("Username can only contain letters, numbers, dots, dashes and underscores.")
    return value


def _check_email(value: str) -> str:
    value = value.strip().lower()  # emails are compared without case
    if len(value) > 255 or not EMAIL_PATTERN.match(value):
        raise ValueError("Enter a valid email address.")
    return value


def _check_password(value: str) -> str:
    if len(value) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Password must be at most {MAX_PASSWORD_BYTES} bytes.")
    return value


Username = Annotated[str, AfterValidator(_check_username)]
Email = Annotated[str, AfterValidator(_check_email)]
Password = Annotated[str, AfterValidator(_check_password)]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    role: Role
    active: bool


class RegisterRequest(BaseModel):
    username: Username
    email: Email
    password: Password


class LoginRequest(BaseModel):
    identifier: str = Field(description="Username or email")
    password: str


class LoginResponse(BaseModel):
    token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in_seconds: int
    user: UserOut


class UpdateMeRequest(BaseModel):
    username: Username | None = None
    email: Email | None = None

    @model_validator(mode="after")
    def at_least_one(self):
        if self.username is None and self.email is None:
            raise ValueError("Send a username, an email, or both.")
        return self
