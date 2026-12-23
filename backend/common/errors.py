"""One error format for the whole API: {"error": {"code": ..., "message": ...}}.

Codes are stable strings the frontend switches on; messages are for humans. Validation
errors are 422 `validation_error` with `fields: [{field, message}]`; the submitted
values are never echoed (one of them may be a password). Same as the FastAPI version.
"""

import logging
from typing import Any

import django.db
import psycopg
import redis.exceptions
from django.http import Http404, HttpRequest, JsonResponse
from rest_framework import exceptions, status
from rest_framework.response import Response

logger = logging.getLogger(__name__)


class AppError(exceptions.APIException):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def not_found(code: str, message: str) -> AppError:
    return AppError(status.HTTP_404_NOT_FOUND, code, message)


def conflict(code: str, message: str) -> AppError:
    return AppError(status.HTTP_409_CONFLICT, code, message)


def unauthorized(code: str, message: str) -> AppError:
    return AppError(status.HTTP_401_UNAUTHORIZED, code, message)


def unprocessable(code: str, message: str) -> AppError:
    return AppError(status.HTTP_422_UNPROCESSABLE_ENTITY, code, message)


def _flatten(detail: Any, path: tuple[str, ...] = ()) -> list[dict[str, str]]:
    """DRF's nested error detail -> [{"field": "a.0.b", "message": "..."}]."""
    if isinstance(detail, dict):
        out: list[dict[str, str]] = []
        for key, value in detail.items():
            part = () if key in ("non_field_errors", "__all__") else (str(key),)
            out.extend(_flatten(value, path + part))
        return out
    if isinstance(detail, list):
        if all(not isinstance(item, (dict, list)) for item in detail):
            return [_field_error(path, item) for item in detail]
        out = []
        for index, item in enumerate(detail):
            if item:  # empty entries = valid list items
                out.extend(_flatten(item, path + (str(index),)))
        return out
    return [_field_error(path, detail)]


# DRF's generic codes say nothing the field name does not; only specific ones are sent.
_GENERIC_CODES = {"invalid", "required", "null", "blank"}


def _field_error(path: tuple[str, ...], item: Any) -> dict[str, str]:
    """{"field", "message"} and, when it is specific, "code" (e.g. password_too_common):
    the API's messages are English, the app translates by code."""
    error = {"field": ".".join(path), "message": str(item)}
    code = getattr(item, "code", None)
    if isinstance(code, str) and code not in _GENERIC_CODES:
        error["code"] = code
    return error


def _body(code: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, **extra}}


def validation_response(fields: list[dict[str, str]]) -> Response:
    first = fields[0] if fields else {"field": "", "message": "Invalid data"}
    message = f"{first['field']}: {first['message']}" if first["field"] else first["message"]
    return Response(
        _body("validation_error", message, fields=fields),
        status=status.HTTP_422_UNPROCESSABLE_ENTITY,
    )


# "Storage did not answer" rather than "a bug": Postgres (connecting, the pool, a dropped
# connection) and Redis (connecting, a timeout). psycopg's PoolTimeout is an
# OperationalError of psycopg; Django wraps most of them in its own OperationalError.
STORAGE_UNAVAILABLE: tuple[type[BaseException], ...] = (
    django.db.OperationalError,
    django.db.InterfaceError,
    psycopg.OperationalError,
    redis.exceptions.ConnectionError,
    redis.exceptions.TimeoutError,
)


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """DRF EXCEPTION_HANDLER: every error in the {"error": ...} shape."""
    if isinstance(exc, AppError):
        response = Response(_body(exc.code, exc.message), status=exc.status_code)
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            response["WWW-Authenticate"] = "Bearer"
        return response
    if isinstance(exc, exceptions.ValidationError):
        return validation_response(_flatten(exc.detail))
    if isinstance(exc, exceptions.ParseError):
        return validation_response([{"field": "", "message": "JSON decode error"}])
    if isinstance(exc, exceptions.Throttled):
        wait = max(1, int(getattr(exc, "wait", None) or 1))
        return Response(
            _body("rate_limited", f"Too many requests, try again in {wait} s"),
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    if isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        if isinstance(exc, exceptions.NotAuthenticated):
            code, message = "not_authenticated", "Authorization header is missing"
        else:
            code, message = "invalid_token", "Token is invalid or expired"
        return Response(
            _body(code, message),
            status=status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": "Bearer"},
        )
    if isinstance(exc, Http404):
        return Response(_body("not_found", "Not found"), status=status.HTTP_404_NOT_FOUND)
    if isinstance(exc, STORAGE_UNAVAILABLE):
        # R-02: Postgres or Redis did not answer in time. Not a bug: say so, and when.
        logger.warning("Storage unavailable: %r", exc)
        return Response(
            _body("service_unavailable", "Storage is not answering, try again shortly"),
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
            headers={"Retry-After": "3"},
        )
    if isinstance(exc, exceptions.APIException):
        code = exc.default_code if isinstance(exc.default_code, str) else "error"
        return Response(_body(code, str(exc.detail)), status=exc.status_code)
    return None  # a bug: Django logs it and answers 500


def json_404(request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
    """handler404 for URLs that match no route."""
    return JsonResponse(_body("not_found", "Not found"), status=404)


def json_500(request: HttpRequest) -> JsonResponse:
    return JsonResponse(_body("internal_error", "Something went wrong, try again"), status=500)
