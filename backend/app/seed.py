"""Fill an empty database with the test data the whole team uses.

Run from the backend folder:  python -m app.seed
It is safe to run more than once: anything that already exists is skipped.
"""

from getpass import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_key, hash_password, new_device_key, password_too_long
from app.database import SessionLocal
from app.models import Device, Setting, Space, User

SPACES = [
    ("A-01", "Level 1, space 1"),
    ("A-02", "Level 1, space 2"),
    ("A-03", "Level 1, space 3"),
    ("A-04", "Level 1, space 4"),
]
DEVICE_ID = "GW-01"


def seed(db: Session, admin_password: str) -> str | None:
    """Create settings, the admin user, spaces A-01 to A-04 and device GW-01.

    Returns the new device key if GW-01 was created now, otherwise None.
    """
    if db.get(Setting, 1) is None:
        db.add(Setting(id=1))

    if db.scalar(select(User).where(User.username == "admin")) is None:
        db.add(
            User(
                username="admin",
                email="admin@smartspot.local",
                password_hash=hash_password(admin_password),
                role="administrator",
            )
        )

    device_key = None
    if db.get(Device, DEVICE_ID) is None:
        device_key = new_device_key()
        db.add(Device(id=DEVICE_ID, name="Prototype board", key_hash=hash_key(device_key)))

    for space_id, name in SPACES:
        if db.get(Space, space_id) is None:
            db.add(Space(id=space_id, name=name, device_id=DEVICE_ID))

    db.commit()
    return device_key


def main() -> None:
    password = getpass("Choose a password for the 'admin' user (min. 8 characters): ")
    if len(password) < 8 or password_too_long(password):
        raise SystemExit("Password must be 8 characters to 72 bytes long; nothing was saved.")
    with SessionLocal() as db:
        key = seed(db, password)
    print("Seed complete: admin user, spaces A-01 to A-04, device GW-01.")
    if key:
        print(f"Device key for GW-01 (shown only once; put it in the firmware's secrets.h): {key}")
    else:
        print("GW-01 already existed, so its key was not changed.")


if __name__ == "__main__":
    main()
