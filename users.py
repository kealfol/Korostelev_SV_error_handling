from fastapi import APIRouter

from app.schemas import ProblemDetails, UserCreate, ValidationErrorDetail

router = APIRouter(prefix="/users", tags=["users"])

# Inline the nested schema so its local $defs reference is valid in OpenAPI.
problem_schema = ProblemDetails.model_json_schema()
problem_schema.pop("$defs", None)
for variant in problem_schema["properties"]["errors"]["anyOf"]:
    if variant.get("type") == "array":
        variant["items"] = ValidationErrorDetail.model_json_schema()


@router.post(
    "/register",
    responses={
        422: {
            "description": "Validation Error",
            "content": {
                "application/problem+json": {
                    "schema": problem_schema,
                    "example": {
                        "type": "https://example.com/problems/validation-error",
                        "title": "Validation Error",
                        "status": 422,
                        "detail": "The request body failed validation.",
                        "instance": "/users/register",
                        "errors": [
                            {
                                "field": "body.age",
                                "message": "Input should be greater than 18",
                                "code": "greater_than",
                            },
                            {
                                "field": "body.email",
                                "message": "value is not a valid email address",
                                "code": "value_error",
                            },
                        ],
                    },
                },
            },
        },
    },
)
async def register(user: UserCreate):
    return {"username": user.username, "email": user.email}
