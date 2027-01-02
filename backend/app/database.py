import sqlite3

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings


def engine_options(database_url: str) -> dict:
    """Connection options for each database engine."""
    if database_url.startswith("sqlite"):
        # SQLite (used for hardware testing on a laptop without MySQL) needs this extra
        # option so FastAPI can use the connection from different threads.
        return {"connect_args": {"check_same_thread": False}}
    if database_url.startswith("mysql"):
        # MySQL's default isolation (REPEATABLE READ) makes a transaction keep reading the
        # data as it was at its first read, even after it waits for a row lock. Reservation
        # and QR checks lock a row and then read; with READ COMMITTED each read sees what
        # other requests have already saved, so a customer can't get two reservations by
        # sending them at the same time (FR-18, NFR-R05; defect found in STD RUN-02).
        return {"isolation_level": "READ COMMITTED"}
    return {}


engine = create_engine(settings.database_url, pool_pre_ping=True, **engine_options(settings.database_url))
SessionLocal = sessionmaker(bind=engine, autoflush=False)


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    """SQLite ignores foreign keys unless asked; turn them on so it behaves like MySQL."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


class Base(DeclarativeBase):
    """Parent class for all database tables."""


def get_db():
    """Give each request its own database session and close it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
