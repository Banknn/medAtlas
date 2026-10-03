"""One error shape for the whole API: RFC 9457 problem details (application/problem+json).

Error bodies never contain document text, request input, or exception messages from unexpected
failures. Validation errors report where and what kind of problem occurred, never the offending
value.
"""

import logging
from http import HTTPStatus
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from medatlas.platform.request_context import current_request_id

PROBLEM_CONTENT_TYPE = "application/problem+json"
_PROBLEM_SCHEMA_REF = "#/components/schemas/Problem"
logger = logging.getLogger("medatlas.errors")


class FieldError(BaseModel):
    location: list[str | int]
    code: str


class Problem(BaseModel):
    """Error response body."""

    type: str = "about:blank"
    title: str
    status: int
    code: str
    detail: str | None = None
    request_id: str | None = None
    errors: list[FieldError] | None = None


class AppError(Exception):
    """Base class for errors a service raises deliberately.

    ``code`` is a stable machine-readable identifier; ``title`` is a short human summary and must
    not contain medical content or user-supplied values.
    """

    status_code: int = 400

    def __init__(self, code: str, title: str, *, status_code: int | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.title = title
        if status_code is not None:
            self.status_code = status_code


def _problem_response(problem: Problem) -> JSONResponse:
    return JSONResponse(
        status_code=problem.status,
        content=problem.model_dump(exclude_none=True),
        media_type=PROBLEM_CONTENT_TYPE,
    )


async def _handle_app_error(_: Request, exc: Exception) -> JSONResponse:
    exc = cast(AppError, exc)
    return _problem_response(
        Problem(
            title=exc.title,
            status=exc.status_code,
            code=exc.code,
            request_id=current_request_id(),
        )
    )


async def _handle_http_exception(_: Request, exc: Exception) -> JSONResponse:
    exc = cast(StarletteHTTPException, exc)
    codes = {404: "not_found", 405: "method_not_allowed"}
    titles = {404: "Resource not found", 405: "Method not allowed"}
    return _problem_response(
        Problem(
            title=titles.get(exc.status_code, "Request failed"),
            status=exc.status_code,
            code=codes.get(exc.status_code, "http_error"),
            request_id=current_request_id(),
        )
    )


async def _handle_validation_error(_: Request, exc: Exception) -> JSONResponse:
    exc = cast(RequestValidationError, exc)
    errors: list[dict[str, Any]] = [
        {
            "location": [str(part) if isinstance(part, str) else part for part in err["loc"]],
            "code": err["type"],
        }
        for err in exc.errors()
    ]
    return _problem_response(
        Problem(
            title="Request validation failed",
            status=422,
            code="validation_error",
            request_id=current_request_id(),
            errors=[FieldError(**error) for error in errors],
        )
    )


async def _handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
    logger.error("unhandled exception", exc_info=exc)  # frames and class only; see logging.py
    return _problem_response(
        Problem(
            title="Internal server error",
            status=500,
            code="internal_error",
            request_id=current_request_id(),
        )
    )


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(Exception, _handle_unexpected)
    _declare_problem_media_type(app)


def problem_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """OpenAPI `responses=` entries saying that these statuses carry a `Problem` body."""
    return {
        status: {"model": Problem, "description": HTTPStatus(status).phrase} for status in statuses
    }


def _declare_problem_media_type(app: FastAPI) -> None:
    """Make the generated contract say `application/problem+json` for `Problem` responses.

    FastAPI documents every extra response under the route's own media type (`application/json`),
    but these bodies are really sent as `application/problem+json` (see `_problem_response`).
    """
    generate = app.openapi

    def openapi() -> dict[str, Any]:
        schema = generate()
        for path_item in schema.get("paths", {}).values():
            for operation in path_item.values():
                if not isinstance(operation, dict):
                    continue  # a path item can also hold non-operation entries
                for response in operation.get("responses", {}).values():
                    content = response.get("content", {})
                    media = content.get("application/json")
                    if media and media.get("schema", {}).get("$ref") == _PROBLEM_SCHEMA_REF:
                        content[PROBLEM_CONTENT_TYPE] = content.pop("application/json")
        return schema

    app.openapi = openapi  # type: ignore[method-assign]
