from datetime import datetime
from typing import Annotated

from pydantic import EmailStr, Field, StringConstraints, field_validator

from app.models.enums import Role
from app.schemas.common import StrictModel

Password = Annotated[str, Field(min_length=10, max_length=128)]
Email = Annotated[EmailStr, Field(max_length=254)]


class RegisterIn(StrictModel):
    email: Email
    password: Password
    role: Role

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value: str) -> str:
        return value.lower()


class LoginIn(StrictModel):
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, value: str) -> str:
        return value.lower()


class UserOut(StrictModel):
    id: int
    email: str
    role: Role
    created_at: datetime


class TokenOut(StrictModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 - the OAuth scheme name, not a secret
    expires_in: int
    user: UserOut
