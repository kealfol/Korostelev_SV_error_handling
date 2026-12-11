from fastapi import APIRouter, HTTPException, Request

from app.exceptions import CustomExceptionA, CustomExceptionB
from app.logging_config import log_request
from app.schemas import ErrorResponse

router = APIRouter(prefix="/test", tags=["error tests"])


@router.get("/a/{value}")
async def trigger_a(value: int):
    if value < 0:
        raise CustomExceptionA("Value cannot be negative (CustomA)")
    return {"message": f"OK, value={value}"}


@router.get("/b/{item_id}")
async def trigger_b(item_id: int):
    if item_id > 100:
        raise CustomExceptionB(f"Item {item_id} not found")
    return {"message": f"Item {item_id} exists"}


@router.get("/boom")
async def boom():
    raise RuntimeError("Unexpected internal error")


@router.post("/echo")
async def echo(request: Request, fail: bool = False):
    data = await request.json()
    if fail:
        raise CustomExceptionA("Echo error for logging test")
    await log_request(request, 200)
    return data


@router.get(
    "/http",
    responses={401: {"model": ErrorResponse, "description": "Authentication required"}},
)
async def trigger_http_exception():
    raise HTTPException(
        status_code=401,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )
