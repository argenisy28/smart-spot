# Backend

FastAPI REST API, business rules and database. Owners: Zapata, Argenis.

## First-time setup (Windows)

1. In this folder:

   ```
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` and choose a database (`.env` is never committed):
   - **MySQL** (normal development): MySQL 8.4 running with a database named `smartspot`; put your MySQL user and password in `DATABASE_URL`.
   - **SQLite** (quick setup, e.g. hardware testing without MySQL): `DATABASE_URL=sqlite:///./smartspot.db`
   - **JWT_SECRET**: a random value that signs login tokens. Generate one and paste it after `JWT_SECRET=`:

     ```
     python -c "import secrets; print(secrets.token_urlsafe(32))"
     ```

     Each computer uses its own value. Changing it logs everyone out.

3. Create the tables and the team's test data:

   ```
   alembic upgrade head
   python -m app.seed
   ```

   The seed asks for a password for the `admin` user and creates spaces `A-01`, `A-02` and device `GW-01`. It prints the GW-01 device key **once**; copy it into the firmware's `secrets.h`. Running it again skips what already exists.

## Run

```
uvicorn app.main:app --reload
```

- Health check: http://localhost:8000/api/v1/health → `{"status":"ok"}`
- Interactive API docs: http://localhost:8000/docs

### Logging in

Most endpoints need a login token. `POST /api/v1/auth/login` with
`{"identifier": "admin", "password": "..."}` (username or email) returns a `token`.
Send it on later requests as `Authorization: Bearer <token>`. In http://localhost:8000/docs,
click **Authorize** and paste the token.

- A token lasts 30 minutes. Every successful request returns a new one in the
  `X-Refreshed-Token` response header; the frontend should save it and use it next.
- `POST /api/v1/auth/logout` ends the session; its tokens stop working.

### Hardware testing (ESP32 on the same Wi-Fi)

```
uvicorn app.main:app --host 0.0.0.0
```

The board sends reports to `http://<this laptop's IP>:8000/api/v1/devices/reports` (find the IP with `ipconfig`). The board and laptop must be on the same Wi-Fi (home or phone hotspot). Allow Python through the Windows firewall when asked.

Send a JSON POST with the key printed during seeding in the `X-Device-Key` header.
Send valid readings on each change and at least every 5 seconds. Omit spaces
with invalid sensor readings. Include at least one reading and no duplicates.
Omitted spaces keep their previous occupancy and timestamp so they can time out independently.
For the seeded board, the body looks like this:

```json
{
  "device_id": "GW-01",
  "readings": [
    {"space_id": "A-01", "state": "occupied"},
    {"space_id": "A-02", "state": "vacant"},
    {"space_id": "A-03", "state": "vacant"},
    {"space_id": "A-04", "state": "occupied"}
  ]
}
```

An accepted report returns HTTP 200 with `accepted`, `received_at` (UTC), and
`readings_applied`. Optional numeric `distance_cm` values are validated but
not stored. Rejected reports leave all readings and timestamps unchanged.

**Security precautions while testing:**

- `--host 0.0.0.0` makes the API reachable by any device on the same network, over plain HTTP. Use it only on a trusted home network or your own phone hotspot, never on public or university Wi-Fi.
- Stop the server (Ctrl + C) when the test is done.
- Use a test admin password, not one you use anywhere else.
- Never commit `.env`, the SQLite file or the device key. The key goes only in the firmware's git-ignored `secrets.h`; if it is ever shared by mistake, run the seed on a new database to get a new key.

## Database changes

After changing a model in `app/models/`:

```
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

Commit the new file in `alembic/versions/` with the model change.

## Test

```
pytest
```

`test_health.py` needs the database from `.env` running; the other tests use a temporary in-memory database.

## Database conventions

- **Times are stored in UTC** in both MySQL and SQLite (`app/models/types.py`). Code must use timezone-aware values such as `utc_now()`; a time without a time zone is rejected. Convert to Puerto Rico time only when displaying.
- **SQLite enforces foreign keys**, the same as MySQL (`app/database.py`).
- **Allowed values are checked by the database:** user roles, reservation statuses, occupancy states, setting ranges, and reservations ending after they start.
- **Passwords** must be at most 72 bytes (a bcrypt limit); longer ones are rejected instead of being silently cut.
