from string import punctuation
from typing import Any

from pydantic import BaseModel, EmailStr, Field, field_validator


class ErrorResponse(BaseModel):
    status_code: int
    error_type: str
    message: str
    details: Any | None = None


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    age: int = Field(..., gt=18)
    email: EmailStr
    password: str = Field(
        ...,
        min_length=8,
        max_length=16,
        description="8-16 characters, including at least one digit and one special character",
        examples=["Secure1!"],
    )
    phone: str | None = "Unknown"

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not any(char.isdigit() for char in value):
            raise ValueError("Password must contain at least one digit")
        if not any(char in punctuation for char in value):
            raise ValueError("Password must contain at least one special character")
        return value


class ValidationErrorDetail(BaseModel):
    field: str
    message: str
    code: str


class ProblemDetails(BaseModel):
    type: str = "https://example.com/problems/validation-error"
    title: str = "Validation Error"
    status: int = 422
    detail: str = "The request body failed validation."
    instance: str
    errors: list[ValidationErrorDetail] | None = None
