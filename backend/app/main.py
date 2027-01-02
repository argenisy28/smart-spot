from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.auth import REFRESH_HEADER
from app.core.errors import error_body, register_error_handlers
from app.database import get_db
from app.device_reports import router as reports_router
from app.routers import access, accounts, reservations, spaces

app = FastAPI(title="Smart Spot API", version="0.1.0")
register_error_handlers(app)

# Let the React app (localhost:5173) call this API from the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_methods=["*"],
    allow_headers=["*"],
    # Without this the browser hides the refreshed login token from the React app.
    expose_headers=[REFRESH_HEADER],
)

api = APIRouter(prefix="/api/v1")


@api.get("/health")
def health(db: Annotated[Session, Depends(get_db)]):
    """Return ok when the backend and the database are both running."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content=error_body("service_unavailable", "The database can't be reached."))
    return {"status": "ok"}


api.include_router(accounts.router)
api.include_router(reports_router)
api.include_router(spaces.router)
api.include_router(reservations.router)
api.include_router(access.router)
app.include_router(api)
