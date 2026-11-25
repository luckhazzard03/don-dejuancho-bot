from typing import Literal
from uuid import UUID

from pydantic import EmailStr, Field, SecretStr

from app.domain.enums.permission import Permission
from app.domain.enums.user_role import UserRole
from app.schemas.base import RequestSchema, ResponseSchema


class LoginRequest(RequestSchema):
    restaurant_id: UUID
    email: EmailStr
    password: SecretStr = Field(
        min_length=1,
        max_length=128,
    )


class TokenResponse(ResponseSchema):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user_id: UUID
    restaurant_id: UUID
    full_name: str
    role: UserRole


class CurrentUserResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    full_name: str
    email: EmailStr
    role: UserRole
    active: bool
    whatsapp_authorized: bool
    permissions: list[Permission]
