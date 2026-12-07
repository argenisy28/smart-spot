import hashlib
import secrets

import bcrypt


def hash_password(password: str) -> str:
    """Hash a password with bcrypt so it is never stored as plain text (NFR-S02)."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def new_device_key() -> str:
    """A random key for an IoT device, shown to the administrator only once (NFR-S06)."""
    return "dk_" + secrets.token_urlsafe(24)


def hash_key(key: str) -> str:
    """SHA-256 of a device key or QR token, for storing and looking it up."""
    return hashlib.sha256(key.encode()).hexdigest()
