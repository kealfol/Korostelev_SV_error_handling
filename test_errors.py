import asyncio
from uuid import UUID

import pytest

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize(
    "path,status,error_type,exception_type,message",
    [
        ("/test/a/-5", 409, "CustomAError", "CustomExceptionA", "Value cannot be negative (CustomA)"),
        ("/test/b/200", 404, "CustomBError", "CustomExceptionB", "Item 200 not found"),
    ],
)
async def test_custom_exceptions(client, read_logs, path, status, error_type, exception_type, message):
    response = await client.get(path)
    assert response.status_code == status
    assert response.json() == {
        "status_code": status, "error_type": error_type, "message": message, "details": None,
    }
    entries = await read_logs()
    assert len(entries) == 1
    context = entries[0]["record"]["extra"]
    assert context["error_type"] == exception_type
    assert context["status_code"] == status
    assert context["request_id"] == response.headers["x-request-id"]
    assert context["method"] == "GET"
    assert context["path"].endswith(path)
    assert entries[0]["record"]["level"]["name"] == "ERROR"


async def test_unexpected_error_is_safe_and_logged(client, read_logs):
    response = await client.get("/test/boom")
    assert response.status_code == 500
    assert response.json() == {
        "status_code": 500,
        "error_type": "InternalServerError",
        "message": "Internal Server Error",
        "details": None,
    }
    assert "Unexpected internal error" not in response.text
    assert UUID(response.headers["x-request-id"]).version == 4
    entries = await read_logs()
    assert len(entries) == 1
    record = entries[0]["record"]
    assert record["extra"]["error_type"] == "RuntimeError"
    assert record["extra"]["request_id"] == response.headers["x-request-id"]
    assert record["exception"] is not None
    assert "Traceback" in entries[0]["text"]
    assert "Unexpected internal error" in entries[0]["text"]
    assert (await client.get("/")).status_code == 200


@pytest.mark.parametrize(
    "method,path,status,expected_header,expected_value",
    [
        ("GET", "/test/http", 401, "www-authenticate", "Bearer"),
        ("GET", "/missing", 404, None, None),
        ("POST", "/", 405, "allow", "GET"),
    ],
)
async def test_http_exceptions(client, read_logs, method, path, status, expected_header, expected_value):
    response = await client.request(method, path)
    assert response.status_code == status
    assert response.json()["error_type"] == "HTTPException"
    assert response.json()["status_code"] == status
    if expected_header:
        assert expected_value in response.headers[expected_header]
    entries = await read_logs()
    assert len(entries) == 1
    assert entries[0]["record"]["extra"]["status_code"] == status
    assert entries[0]["record"]["extra"]["request_id"] == response.headers["x-request-id"]


async def test_request_ids_are_unique_and_correlate_under_concurrency(client, read_logs):
    responses = await asyncio.gather(*[
        client.get(path, headers={"X-Request-ID": "same-client-id"})
        for path in ["/", "/test/a/-5"] * 4
    ])
    request_ids = [response.headers["x-request-id"] for response in responses]
    assert len(set(request_ids)) == len(responses)
    assert all(UUID(request_id).version == 4 for request_id in request_ids)
    error_ids = {
        response.headers["x-request-id"]
        for response in responses if response.status_code == 409
    }
    assert len(error_ids) == 4
    entries = await read_logs()
    assert len(entries) == 4
    assert {entry["record"]["extra"]["request_id"] for entry in entries} == error_ids
