import hashlib
import secrets

import bcrypt

# bcrypt only uses the first 72 bytes of a password; longer ones are rejected
# instead of being silently cut, so two different long passwords can't match.
MAX_PASSWORD_BYTES = 72


def password_too_long(password: str) -> bool:
    return len(password.encode("utf-8")) > MAX_PASSWORD_BYTES


def hash_password(password: str) -> str:
    """Hash a password with bcrypt so it is never stored as plain text (NFR-S02)."""
    if password_too_long(password):
        raise ValueError(f"Password must be at most {MAX_PASSWORD_BYTES} bytes.")
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    if password_too_long(password):
        return False
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode())


def new_device_key() -> str:
    """A random key for an IoT device, shown to the administrator only once (NFR-S06)."""
    return "dk_" + secrets.token_urlsafe(24)


def hash_key(key: str) -> str:
    """SHA-256 of a device key or QR token, for storing and looking it up."""
    return hashlib.sha256(key.encode()).hexdigest()
