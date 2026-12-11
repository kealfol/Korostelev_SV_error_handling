import pytest

from app.schemas import ProblemDetails

pytestmark = pytest.mark.anyio

VALID_USER = {
    "username": "alice", "age": 25, "email": "alice@example.com", "password": "Secure1!",
}


async def test_valid_registration_does_not_return_password(client, read_logs):
    response = await client.post("/users/register", json=VALID_USER)
    assert response.status_code == 200
    assert response.json() == {"username": "alice", "email": "alice@example.com"}
    assert await read_logs() == []


async def test_validation_reports_all_invalid_fields_and_logs(client, read_logs):
    response = await client.post("/users/register", json={
        "username": "a", "age": 17, "email": "not-email", "password": "V9!x",
    })
    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"
    problem = ProblemDetails.model_validate(response.json())
    assert problem.status == 422
    assert problem.instance == "/users/register"
    assert {error.field for error in problem.errors} == {
        "body.username", "body.age", "body.email", "body.password",
    }
    assert all(error.message and error.code for error in problem.errors)
    assert "V9!x" not in response.text
    entries = await read_logs()
    assert len(entries) == 1
    context = entries[0]["record"]["extra"]
    assert context["error_type"] == "RequestValidationError"
    assert context["request_id"] == response.headers["x-request-id"]


@pytest.mark.parametrize(
    "password,status,code",
    [
        ("Onlyletters", 422, "value_error"),
        ("Letters123", 422, "value_error"),
        ("Abcdef1 ", 422, "value_error"),
        ("Abc1!", 422, "string_too_short"),
        ("Abcdefghijklmnop1!", 422, "string_too_long"),
        ("Abcdef1!", 200, None),
        ("Abcdefghijklm1!?", 200, None),
    ],
)
async def test_password_constraints(client, password, status, code):
    response = await client.post("/users/register", json={**VALID_USER, "password": password})
    assert response.status_code == status
    if status == 422:
        assert response.json()["errors"][0]["field"] == "body.password"
        assert response.json()["errors"][0]["code"] == code


@pytest.mark.parametrize("body,code", [(None, "missing"), ('{"username":', "json_invalid")])
async def test_missing_and_malformed_body(client, body, code):
    response = await client.post(
        "/users/register", content=body, headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["errors"][0]["code"] == code


async def test_path_validation_uses_problem_details(client):
    response = await client.get("/test/a/not-an-int")
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "path.value"


async def test_openapi_documents_problem_details(client):
    schema = (await client.get("/openapi.json")).json()
    response = schema["paths"]["/users/register"]["post"]["responses"]["422"]
    assert set(response["content"]) == {"application/problem+json"}
    documented = response["content"]["application/problem+json"]
    assert documented["schema"]["title"] == "ProblemDetails"
    assert ProblemDetails.model_validate(documented["example"]).status == 422
