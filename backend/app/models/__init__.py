"""Database tables. Import every model here so Alembic can find them."""

from app.models.access_event import AccessEvent
from app.models.device import Device
from app.models.reservation import Reservation
from app.models.revoked_token import RevokedToken
from app.models.setting import Setting
from app.models.space import Space
from app.models.user import User

__all__ = ["AccessEvent", "Device", "Reservation", "RevokedToken", "Setting", "Space", "User"]
