from decimal import Decimal
from uuid import UUID

from pydantic import Field

from app.schemas.base import RequestSchema, ResponseSchema


class CategoryCreate(RequestSchema):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    sort_order: int = Field(default=0, ge=0)


class CategoryResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    name: str
    description: str | None
    sort_order: int
    active: bool


class ProductCreate(RequestSchema):
    category_id: UUID
    name: str = Field(min_length=1, max_length=150)
    price: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    description: str | None = None
    image_url: str | None = None


class ProductResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    category_id: UUID
    name: str
    price: Decimal
    description: str | None
    image_url: str | None
    active: bool
    available: bool
    price_verified: bool

    @classmethod
    def from_entity(cls, product):
        return cls(
            id=product.id,
            restaurant_id=product.restaurant_id,
            category_id=product.category_id,
            name=product.name,
            price=product.price.amount,
            description=product.description,
            image_url=product.image_url,
            active=product.active,
            available=product.available,
            price_verified=product.price_verified,
        )


class PriceUpdate(RequestSchema):
    price: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class AvailabilityUpdate(RequestSchema):
    available: bool = Field(strict=True)


class ModifierGroupCreate(RequestSchema):
    name: str = Field(min_length=1, max_length=100)
    min_select: int = Field(default=0, ge=0, strict=True)
    max_select: int = Field(default=1, ge=1, strict=True)


class ModifierGroupResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    name: str
    min_select: int
    max_select: int
    active: bool


class ModifierCreate(RequestSchema):
    name: str = Field(min_length=1, max_length=100)
    extra_price: Decimal = Field(
        default=Decimal(0),
        ge=0,
        max_digits=14,
        decimal_places=2,
    )


class ModifierResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    group_id: UUID
    name: str
    extra_price: Decimal
    active: bool
    available: bool

    @classmethod
    def from_entity(cls, modifier):
        return cls(
            id=modifier.id,
            restaurant_id=modifier.restaurant_id,
            group_id=modifier.group_id,
            name=modifier.name,
            extra_price=modifier.extra_price.amount,
            active=modifier.active,
            available=modifier.available,
        )


class ModifierOptionsResponse(ResponseSchema):
    group: ModifierGroupResponse
    modifiers: list[ModifierResponse]
