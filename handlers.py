from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.exceptions import CustomExceptionA, CustomExceptionB
from app.schemas import ErrorResponse, ProblemDetails, ValidationErrorDetail
from app.logging_config import log_error


async def custom_exception_a_handler(request: Request, exc: CustomExceptionA):
    await log_error(request, exc, exc.status_code)
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            status_code=exc.status_code,
            error_type="CustomAError",
            message=exc.message,
            details=None,
        ).model_dump(),
    )


async def custom_exception_b_handler(request: Request, exc: CustomExceptionB):
    await log_error(request, exc, exc.status_code)
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            status_code=exc.status_code,
            error_type="CustomBError",
            message=exc.message,
            details=None,
        ).model_dump(),
    )


async def global_exception_handler(request: Request, exc: Exception):
    await log_error(request, exc, 500)
    return JSONResponse(
        status_code=500,
        # Starlette generates this response outside user middleware.
        headers={"X-Request-ID": request.state.request_id},
        content=ErrorResponse(
            status_code=500,
            error_type="InternalServerError",
            message="Internal Server Error",
            details=None,
        ).model_dump(),
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError):
    await log_error(request, exc, 422)
    errors = [
        ValidationErrorDetail(
            field=".".join(str(loc) for loc in error["loc"]),
            message=error["msg"],
            code=error["type"],
        )
        for error in exc.errors()
    ]
    problem = ProblemDetails(
        # A path is a URI reference and does not expose query-string secrets.
        instance=request.url.path,
        errors=errors or None,
    )
    return JSONResponse(
        status_code=422,
        content=problem.model_dump(),
        media_type="application/problem+json",
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    await log_error(request, exc, exc.status_code)
    string_detail = isinstance(exc.detail, str)
    error = ErrorResponse(
        status_code=exc.status_code,
        error_type="HTTPException",
        message=exc.detail if string_detail else "HTTP request failed",
        details=None if string_detail else exc.detail,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=jsonable_encoder(error),
        headers=exc.headers,
    )
