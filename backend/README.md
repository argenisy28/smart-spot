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

3. Create the tables and the team's test data:

   ```
   alembic upgrade head
   python -m app.seed
   ```

   The seed asks for a password for the `admin` user and creates spaces `A-01` to `A-04` and device `GW-01`. It prints the GW-01 device key **once**; copy it into the firmware's `secrets.h`. Running it again skips what already exists.

## Run

```
uvicorn app.main:app --reload
```

- Health check: http://localhost:8000/api/v1/health → `{"status":"ok"}`
- Interactive API docs: http://localhost:8000/docs

### Hardware testing (ESP32 on the same Wi-Fi)

```
uvicorn app.main:app --host 0.0.0.0
```

The board sends reports to `http://<this laptop's IP>:8000/api/v1/devices/reports` (find the IP with `ipconfig`). The board and laptop must be on the same Wi-Fi (home or phone hotspot). Allow Python through the Windows firewall when asked.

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
