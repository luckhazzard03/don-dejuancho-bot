from uuid import UUID

from pydantic import EmailStr, Field

from app.schemas.base import RequestSchema, ResponseSchema


class CustomerCreate(RequestSchema):
    phone: str = Field(min_length=10, max_length=25)
    full_name: str | None = Field(default=None, max_length=150)


class CustomerNameUpdate(RequestSchema):
    full_name: str = Field(min_length=1, max_length=150)


class CustomerEmailUpdate(RequestSchema):
    email: EmailStr | None


class CustomerResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    phone: str
    full_name: str | None
    email: str | None
    active: bool

    @classmethod
    def from_entity(cls, customer):
        return cls(
            id=customer.id,
            restaurant_id=customer.restaurant_id,
            phone=customer.phone.value,
            full_name=customer.full_name,
            email=customer.email,
            active=customer.active,
        )


class AddressData(RequestSchema):
    address: str = Field(min_length=5, max_length=300)
    neighborhood: str = Field(min_length=2, max_length=100)
    city: str = Field(default="Bogotá", min_length=2, max_length=100)
    instructions: str | None = Field(default=None, max_length=500)


class AddressCreate(RequestSchema):
    address: AddressData
    label: str | None = Field(default=None, max_length=100)
    is_default: bool = Field(default=False, strict=True)


class AddressResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    customer_id: UUID
    address: AddressData
    label: str | None
    is_default: bool
    active: bool

    @classmethod
    def from_entity(cls, entity):
        return cls(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
            customer_id=entity.customer_id,
            address=AddressData(
                address=entity.address.address,
                neighborhood=entity.address.neighborhood,
                city=entity.address.city,
                instructions=entity.address.instructions,
            ),
            label=entity.label,
            is_default=entity.is_default,
            active=entity.active,
        )


class CustomerListResponse(ResponseSchema):
    items: list[CustomerResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=500)
    offset: int = Field(ge=0)
    has_more: bool


class CustomerSummaryResponse(ResponseSchema):
    total_customers: int = Field(ge=0)
    active_customers: int = Field(ge=0)
    inactive_customers: int = Field(ge=0)
