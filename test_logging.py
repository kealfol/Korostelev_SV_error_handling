import json

import pytest

pytestmark = pytest.mark.anyio


async def test_sensitive_context_is_masked_in_file(client, read_logs, log_file):
    secrets = {
        "password": "LOG_PASSWORD_SECRET", "token": "LOG_TOKEN_SECRET",
        "authorization": "LOG_AUTH_SECRET", "cookie": "LOG_COOKIE_SECRET",
        "api_key": "LOG_API_SECRET", "query": "LOG_QUERY_SECRET",
    }
    response = await client.post(
        "/test/echo",
        params={"fail": "true", "token": secrets["query"]},
        headers={
            "Authorization": "Bearer " + secrets["authorization"],
            "Cookie": "session=" + secrets["cookie"],
            "X-API-Key": secrets["api_key"],
        },
        json={
            "password": secrets["password"], "data": "visible",
            "items": [[{"refresh_token": secrets["token"]}]],
        },
    )
    assert response.status_code == 409
    entries = await read_logs()
    assert len(entries) == 1
    raw = log_file.read_text(encoding="utf-8")
    assert all(secret not in raw for secret in secrets.values())
    context = entries[0]["record"]["extra"]
    assert context["request_id"] == response.headers["x-request-id"]
    assert context["headers"]["authorization"] == "***"
    assert context["headers"]["cookie"] == "***"
    assert context["headers"]["x-api-key"] == "***"
    assert context["cookies"]["session"] == "***"
    assert context["query_params"]["token"] == "***"
    body = json.loads(context["body"])
    assert body["password"] == "***"
    assert body["items"][0][0]["refresh_token"] == "***"
    assert body["data"] == "visible"


async def test_validation_exception_text_does_not_leak_password(client, read_logs, log_file):
    password = "VALIDATION_LOG_SECRET_OVER_16!"
    response = await client.post("/users/register", json={
        "username": "alice", "age": 25, "email": "alice@example.com", "password": password,
    })
    assert response.status_code == 422
    entries = await read_logs()
    assert len(entries) == 1
    assert entries[0]["record"]["extra"]["error_type"] == "RequestValidationError"
    assert password not in log_file.read_text(encoding="utf-8")
    assert password not in response.text


async def test_oversized_body_is_omitted_from_log(client, read_logs, log_file):
    marker = "OVERSIZED_BODY_SECRET"
    response = await client.post(
        "/test/echo?fail=true", json={"password": marker, "data": "x" * 3000},
    )
    assert response.status_code == 409
    entries = await read_logs()
    assert entries[0]["record"]["extra"]["body"].startswith("[TRUNCATED]")
    assert marker not in log_file.read_text(encoding="utf-8")


async def test_malformed_body_is_omitted_from_log(client, read_logs, log_file):
    marker = "MALFORMED_BODY_SECRET"
    response = await client.post(
        "/test/echo", content='{"password":"' + marker,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 500
    entries = await read_logs()
    assert entries[0]["record"]["extra"]["body"] == "[NON-JSON BODY OMITTED]"
    assert marker not in log_file.read_text(encoding="utf-8")


async def test_successful_echo_is_not_an_error(client, read_logs):
    payload = {"password": "echo-password", "data": "test"}
    response = await client.post("/test/echo", json=payload)
    assert response.status_code == 200
    assert response.json() == payload
    assert await read_logs() == []
