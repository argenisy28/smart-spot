from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.database import get_db
from app.models.types import utc_now
from app.schemas.space import SpaceOut
from app.services.space_status import list_spaces

# Login is added in the accounts PR; until then these two endpoints are open.
router = APIRouter(prefix="/spaces", tags=["Spaces"])


@router.get("", response_model=list[SpaceOut], summary="All spaces with their current status (FR-12)")
def get_spaces(db: Session = Depends(get_db)) -> list[SpaceOut]:
    return list_spaces(db, utc_now())


@router.get("/{space_id}", response_model=SpaceOut, summary="One space")
def get_space(space_id: str, db: Session = Depends(get_db)) -> SpaceOut:
    spaces = list_spaces(db, utc_now(), space_id=space_id)
    if not spaces:
        raise ApiError(404, "not_found", f"Space {space_id} doesn't exist.")
    return spaces[0]
