from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from loguru import logger
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.exceptions import CustomExceptionA, CustomExceptionB
from app.handlers import (
    custom_exception_a_handler,
    custom_exception_b_handler,
    global_exception_handler,
    http_exception_handler,
    validation_exception_handler,
)
from app.logging_config import get_request_body, setup_logging
from app.middleware import RequestIDMiddleware
from app.routers import users_router, test_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    try:
        yield
    finally:
        await logger.complete()
        logger.remove()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_exception_handler(CustomExceptionA, custom_exception_a_handler)
app.add_exception_handler(CustomExceptionB, custom_exception_b_handler)
app.add_exception_handler(Exception, global_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.include_router(users_router)
app.include_router(test_router)


@app.middleware("http")
async def capture_log_body(request: Request, call_next):
    # Keep only a masked snapshot in request.state for outer error handlers.
    if request.method in {"POST", "PUT", "PATCH"}:
        request.state.log_body = await get_request_body(request)
    return await call_next(request)


# Register after body capture so the ID exists before any request processing.
app.add_middleware(RequestIDMiddleware)


@app.get("/")
async def root():
    return {"message": "Hello, Error Handling Lab!"}
