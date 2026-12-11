import json
import logging
import sys
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from loguru import logger

from app.config import settings

SENSITIVE_HEADERS = {"authorization", "cookie", "set-cookie", "x-api-key", "x-auth-token"}
SENSITIVE_BODY_FIELDS = {
    "password", "token", "refresh_token", "access_token", "secret",
    "old_password", "new_password", "api_key",
}


def mask_sensitive_data(data: Any, mask: str = "***") -> Any:
    if isinstance(data, dict):
        return {
            key: mask if str(key).lower() in SENSITIVE_BODY_FIELDS | SENSITIVE_HEADERS
            else mask_sensitive_data(value, mask)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [mask_sensitive_data(value, mask) for value in data]
    return data


def mask_headers(headers: dict) -> dict:
    return {
        key: "***" if key.lower() in SENSITIVE_HEADERS else value
        for key, value in headers.items()
    }


class MaskAccessQuery(logging.Filter):
    """Mask sensitive query values in Uvicorn's separate access log too."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and len(record.args) >= 3:
            args = list(record.args)
            if isinstance(args[2], str):
                url = urlsplit(args[2])
                query = [
                    (key, "***" if key.lower() in SENSITIVE_BODY_FIELDS | SENSITIVE_HEADERS else value)
                    for key, value in parse_qsl(url.query, keep_blank_values=True)
                ]
                args[2] = urlunsplit(url._replace(query=urlencode(query)))
                record.args = tuple(args)
        return True


def setup_logging():
    access_logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(item, MaskAccessQuery) for item in access_logger.filters):
        access_logger.addFilter(MaskAccessQuery())
    logger.remove()
    logger.add(
        sys.stdout,
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name} | {message} | {extra}",
        level=settings.log_level,
        colorize=False,
        backtrace=False,
        diagnose=False,
    )
    logger.add(
        settings.log_file,
        rotation=["10 MB", "1 day"],
        retention="7 days",
        compression="gz",
        serialize=True,
        level="ERROR",
        enqueue=True,
        encoding="utf-8",
        backtrace=False,
        diagnose=False,
    )


async def get_request_body(request: Request, max_bytes: int = 2048) -> str:
    """Returns a bounded, masked representation for logging only."""
    cached = getattr(request.state, "log_body", None)
    if cached is not None:
        return cached
    try:
        body = await request.body()
        if len(body) > max_bytes:
            return f"[TRUNCATED] (total {len(body)} bytes; content omitted)"
        if not body:
            return ""
        try:
            data = json.loads(body)
        except (ValueError, UnicodeDecodeError, RecursionError):
            return "[NON-JSON BODY OMITTED]"
        masked = json.dumps(mask_sensitive_data(data), ensure_ascii=False)
        if len(masked.encode("utf-8")) > max_bytes:
            return "[TRUNCATED] (masked body exceeds logging limit)"
        return masked
    except Exception:
        return "[UNABLE TO READ BODY]"


async def request_context(request: Request, request_id: str | None = None) -> dict:
    request_id = request_id or getattr(request.state, "request_id", None)
    request_id = request_id or request.headers.get("X-Request-ID") or str(uuid4())
    try:
        query_params = {
            key: request.query_params.getlist(key)
            if len(request.query_params.getlist(key)) > 1 else request.query_params[key]
            for key in request.query_params
        }
        query_params = mask_sensitive_data(query_params)
        safe_url = str(request.url.replace(query=urlencode(query_params, doseq=True)))
        body = None
        if request.method in {"POST", "PUT", "PATCH"}:
            body = await get_request_body(request)
        return {
            "request_id": request_id,
            "method": request.method,
            "path": safe_url,
            "client_host": request.client.host if request.client else None,
            "client_port": request.client.port if request.client else None,
            "headers": mask_headers(dict(request.headers)),
            "query_params": query_params,
            "path_params": mask_sensitive_data(dict(request.path_params)),
            "cookies": {key: "***" for key in request.cookies},
            "body": body,
            "content_type": request.headers.get("content-type"),
        }
    except Exception:
        return {"request_id": request_id, "context_error": "Unable to extract request context"}


async def log_request(request: Request, status_code: int):
    context = await request_context(request)
    logger.bind(**context, status_code=status_code).info("Request completed")


async def log_error(
    request: Request, exc: Exception, status_code: int, request_id: str | None = None,
):
    context = await request_context(request, request_id)
    logged_exc = exc
    if isinstance(exc, RequestValidationError):
        # Pydantic error text includes raw input values unless they are removed.
        safe_errors = [
            {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
            for error in exc.errors()
        ]
        logged_exc = RequestValidationError(safe_errors)
    logger.bind(
        **context,
        status_code=status_code,
        error_type=type(exc).__name__,
        error_message=str(logged_exc),
    ).opt(exception=(type(logged_exc), logged_exc, exc.__traceback__)).error("Request error")
