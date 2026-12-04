# Backend

FastAPI REST API, business rules and MySQL database. Owners: Zapata, Argenis.

## First-time setup (Windows)

1. MySQL 8.4 running, with a database named `smartspot`.
2. In this folder:

   ```
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and put in your MySQL user and password. `.env` is never committed.

## Run

```
uvicorn app.main:app --reload
```

- Health check: http://localhost:8000/api/v1/health → `{"status":"ok"}`
- Interactive API docs: http://localhost:8000/docs

## Test

```
pytest
```
