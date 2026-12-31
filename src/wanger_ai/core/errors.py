"""One error shape for every answer, the same as Wanger Platform's. Input is never repeated in an error."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from wanger_ai.core.logging import request_id

_HTTP_CODES = {404: "not_found", 405: "method_not_allowed"}


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, /, **details: Any) -> None:
        super().__init__(code)
        self.status, self.code, self.message, self.details = status, code, message, details


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message, "request_id": request_id.get()}
    return {"error": error | ({"details": details} if details else {})}


def _place(location: tuple[int | str, ...], kind: str) -> str:
    """Where the problem is, without names that the caller made up."""
    parts = location[:-1] if kind == "extra_forbidden" else location
    if "variables" in parts:
        parts = parts[: parts.index("variables") + 1]
    return ".".join(str(part) for part in parts)


def install(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def on_app_error(_: Request, error: AppError) -> JSONResponse:
        return JSONResponse(error_body(error.code, error.message, error.details), error.status)

    @app.exception_handler(RequestValidationError)
    async def on_validation(_: Request, error: RequestValidationError) -> JSONResponse:
        problems = [{"at": _place(e["loc"], e["type"]), "type": e["type"]} for e in error.errors()[:20]]
        body = error_body("validation_failed", "The request is not valid", {"problems": problems})
        return JSONResponse(body, 422)

    @app.exception_handler(HTTPException)
    async def on_http(_: Request, error: HTTPException) -> JSONResponse:
        code = _HTTP_CODES.get(error.status_code, "http_error")
        return JSONResponse(error_body(code, code.replace("_", " ")), error.status_code, error.headers)
