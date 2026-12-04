from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.service_dependencies import CustomerServiceDep
from app.api.staff_dependencies import RequireStaffPermissions
from app.domain.entities.user import User
from app.domain.enums.permission import Permission
from app.domain.value_objects import Address
from app.schemas.customer import (
    AddressCreate,
    AddressResponse,
    CustomerCreate,
    CustomerEmailUpdate,
    CustomerListResponse,
    CustomerNameUpdate,
    CustomerResponse,
    CustomerSummaryResponse,
)

router = APIRouter(prefix="/customers", tags=["Customers"])

CustomerReader = Annotated[
    User, Depends(RequireStaffPermissions(Permission.CUSTOMER_READ))
]

CustomerCreator = Annotated[
    User, Depends(RequireStaffPermissions(Permission.CUSTOMER_CREATE))
]

CustomerUpdater = Annotated[
    User, Depends(RequireStaffPermissions(Permission.CUSTOMER_UPDATE))
]


@router.get("", response_model=CustomerListResponse)
def list_customers(
    user: CustomerReader,
    service: CustomerServiceDep,
    search: str | None = Query(default=None, max_length=150),
    active: bool | None = None,
    limit: int = Query(default=20, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    customers, total = service.list_customers(
        user.restaurant_id,
        search=search,
        active=active,
        limit=limit,
        offset=offset,
    )

    return CustomerListResponse(
        items=[CustomerResponse.from_entity(customer) for customer in customers],
        total=total,
        limit=limit,
        offset=offset,
        has_more=offset + len(customers) < total,
    )


@router.get("/summary", response_model=CustomerSummaryResponse)
def get_customer_summary(
    user: CustomerReader,
    service: CustomerServiceDep,
):
    return CustomerSummaryResponse(**service.get_customer_summary(user.restaurant_id))


@router.post("", response_model=CustomerResponse)
def create_customer(
    payload: CustomerCreate,
    user: CustomerCreator,
    service: CustomerServiceDep,
):
    customer = service.get_or_create(
        user.restaurant_id,
        payload.phone,
        payload.full_name,
    )
    return CustomerResponse.from_entity(customer)


@router.get("/by-phone", response_model=CustomerResponse | None)
def get_by_phone(
    user: CustomerReader,
    service: CustomerServiceDep,
    phone: str = Query(min_length=10, max_length=25),
):
    customer = service.get_by_phone(user.restaurant_id, phone)
    if customer is None:
        return None
    return CustomerResponse.from_entity(customer)


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(
    customer_id: UUID,
    user: CustomerReader,
    service: CustomerServiceDep,
):
    return CustomerResponse.from_entity(
        service.get_customer(user.restaurant_id, customer_id)
    )


@router.patch("/{customer_id}/name", response_model=CustomerResponse)
def update_name(
    customer_id: UUID,
    payload: CustomerNameUpdate,
    user: CustomerUpdater,
    service: CustomerServiceDep,
):
    customer = service.update_name(user.restaurant_id, customer_id, payload.full_name)
    return CustomerResponse.from_entity(customer)


@router.patch("/{customer_id}/email", response_model=CustomerResponse)
def update_email(
    customer_id: UUID,
    payload: CustomerEmailUpdate,
    user: CustomerUpdater,
    service: CustomerServiceDep,
):
    customer = service.update_email(
        user.restaurant_id,
        customer_id,
        str(payload.email) if payload.email is not None else None,
    )
    return CustomerResponse.from_entity(customer)


@router.get(
    "/{customer_id}/addresses",
    response_model=list[AddressResponse],
)
def list_addresses(
    customer_id: UUID,
    user: CustomerReader,
    service: CustomerServiceDep,
):
    addresses = service.list_addresses(user.restaurant_id, customer_id)
    return [AddressResponse.from_entity(a) for a in addresses]


@router.get(
    "/{customer_id}/addresses/default",
    response_model=AddressResponse | None,
)
def get_default_address(
    customer_id: UUID,
    user: CustomerReader,
    service: CustomerServiceDep,
):
    address = service.get_default_address(user.restaurant_id, customer_id)
    if address is None:
        return None
    return AddressResponse.from_entity(address)


@router.post(
    "/{customer_id}/addresses",
    response_model=AddressResponse,
    status_code=201,
)
def add_address(
    customer_id: UUID,
    payload: AddressCreate,
    user: CustomerUpdater,
    service: CustomerServiceDep,
):
    address = service.add_address(
        user.restaurant_id,
        customer_id,
        Address(**payload.address.model_dump()),
        label=payload.label,
        is_default=payload.is_default,
    )
    return AddressResponse.from_entity(address)


@router.put(
    "/{customer_id}/addresses/{address_id}/default",
    status_code=204,
)
def set_default_address(
    customer_id: UUID,
    address_id: UUID,
    user: CustomerUpdater,
    service: CustomerServiceDep,
):
    service.set_default_address(user.restaurant_id, customer_id, address_id)
    return Response(status_code=204)


@router.delete(
    "/{customer_id}/addresses/{address_id}",
    status_code=204,
)
def deactivate_address(
    customer_id: UUID,
    address_id: UUID,
    user: CustomerUpdater,
    service: CustomerServiceDep,
):
    service.deactivate_address(user.restaurant_id, customer_id, address_id)
    return Response(status_code=204)
