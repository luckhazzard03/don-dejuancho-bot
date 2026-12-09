from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TenantUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=150)
    nit: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=20)


class TenantCreate(TenantUpdate):
    slug: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    )


class TenantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    nit: str | None
    email: str | None
    phone: str | None
    active: bool


class TenantListResponse(BaseModel):
    items: list[TenantResponse]
    total: int
    offset: int
    limit: int


class RestaurantCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=150)
    slug: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    )


class RestaurantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    name: str
    slug: str
    timezone: str
    currency: str
    active: bool


class ActivationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active: bool
