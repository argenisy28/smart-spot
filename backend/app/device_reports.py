from datetime import datetime
from secrets import compare_digest
from typing import Literal

from fastapi import APIRouter, Depends, Request, Security
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_key
from app.database import get_db
from app.models import Device, Space
from app.models.types import utc_now


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


class ReportRoute(APIRoute):
    """Reserve 422 for assignment errors on this endpoint."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request):
            try:
                return await handler(request)
            except RequestValidationError as exc:
                if any(e["type"] == "literal_error" and e["loc"][-1] == "state" for e in exc.errors()):
                    return error(400, "unsupported_state", "State must be occupied or vacant.")
                return error(400, "validation_error", "Invalid device report.")

        return handle


router = APIRouter(route_class=ReportRoute, tags=["Devices"])
device_key = APIKeyHeader(name="X-Device-Key", auto_error=False)


class Reading(BaseModel):
    space_id: str
    state: Literal["occupied", "vacant"]
    distance_cm: float = Field(default=None, strict=True, allow_inf_nan=False)


class DeviceReport(BaseModel):
    device_id: str
    readings: list[Reading] = Field(min_length=1)


class DeviceReportResult(BaseModel):
    accepted: Literal[True]
    received_at: datetime
    readings_applied: int


@router.post(
    "/devices/reports",
    response_model=DeviceReportResult,
    responses={
        400: {"description": "validation_error, unsupported_state"},
        401: {"description": "device_unauthorized"},
        422: {"description": "space_not_assigned"},
    },
)
def receive_report(
    report: DeviceReport,
    key: str | None = Security(device_key),
    db: Session = Depends(get_db),
):
    device = db.get(Device, report.device_id, with_for_update=True)
    if not key or not device or not device.active or not compare_digest(device.key_hash, hash_key(key)):
        return error(401, "device_unauthorized", "Invalid device credentials.")

    states = {reading.space_id: reading.state for reading in report.readings}
    if len(states) != len(report.readings):
        return error(400, "validation_error", "Each space must appear only once.")

    spaces = db.scalars(select(Space).where(Space.device_id == device.id).with_for_update()).all()
    assigned = {space.id for space in spaces}
    if states.keys() - assigned:
        return error(422, "space_not_assigned", "A space is not assigned to this device.")
    if assigned - states.keys():
        return error(400, "validation_error", "Include every assigned space.")

    received_at = utc_now()
    device.last_seen_at = received_at
    for space in spaces:
        space.occupancy_state = states[space.id]
        space.last_valid_report_at = received_at
    db.commit()
    return DeviceReportResult(accepted=True, received_at=received_at, readings_applied=len(spaces))
