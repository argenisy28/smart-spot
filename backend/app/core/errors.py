"""Errors in the shape the API contract promises: {"error": {"code", "message", "field"?}}."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    """Raise this from any endpoint to answer with a contract error."""

    def __init__(self, status_code: int, code: str, message: str, field: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.field = field


def error_body(code: str, message: str, field: str | None = None) -> dict:
    error = {"code": code, "message": message}
    if field:
        error["field"] = field
    return {"error": error}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message, exc.field))

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's default is 422 with its own shape; the contract uses 400 validation_error.
        first = exc.errors()[0] if exc.errors() else {}
        location = [str(part) for part in first.get("loc", []) if part not in ("body", "query", "path")]
        # Our own checks (e.g. "Username must be 3 to 50 characters.") come prefixed with "Value error, ".
        message = first.get("msg", "Invalid request.").removeprefix("Value error, ")
        return JSONResponse(
            status_code=400,
            content=error_body("validation_error", message, ".".join(location) or None),
        )
