"""One error format for the whole API: {"error": {"code": ..., "message": ...}}.

Codes are stable strings the frontend can switch on; messages are for humans.
"""

from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.engine.errors import expect_type


class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


async def app_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    exc = expect_type(exc, AppError)
    headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
        headers=headers,
    )


# Where a field came from: dropped from its path ("body.name" -> "name").
_LOCATIONS = {"body", "query", "path", "header", "cookie"}


async def validation_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """FastAPI's 422 in our format, so clients read every error the same way.

    The submitted value ("input") is left out on purpose: it may be a password.
    """
    exc = expect_type(exc, RequestValidationError)
    fields = []
    for error in exc.errors():
        path = [str(part) for part in error["loc"] if part not in _LOCATIONS]
        fields.append({"field": ".".join(path), "message": error["msg"]})
    first = fields[0] if fields else {"field": "", "message": "Invalid data"}
    message = f"{first['field']}: {first['message']}" if first["field"] else first["message"]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"error": {"code": "validation_error", "message": message, "fields": fields}},
    )


# ---------- shortcuts ----------


def not_found(code: str, message: str) -> AppError:
    return AppError(status.HTTP_404_NOT_FOUND, code, message)


def conflict(code: str, message: str) -> AppError:
    return AppError(status.HTTP_409_CONFLICT, code, message)


def unauthorized(code: str, message: str) -> AppError:
    return AppError(status.HTTP_401_UNAUTHORIZED, code, message)


def unprocessable(code: str, message: str) -> AppError:
    return AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, code, message)
