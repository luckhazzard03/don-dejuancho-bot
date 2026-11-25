from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.service_dependencies import CatalogServiceDep
from app.api.staff_dependencies import RequireStaffPermissions
from app.domain.entities.user import User
from app.domain.enums.permission import Permission
from app.domain.value_objects import Money
from app.schemas.catalog import (
    AvailabilityUpdate,
    PriceUpdate,
    ProductCreate,
    ProductResponse,
)

router = APIRouter(prefix="/products", tags=["Products"])

ProductReader = Annotated[
    User, Depends(RequireStaffPermissions(Permission.PRODUCT_READ))
]

ProductCreator = Annotated[
    User, Depends(RequireStaffPermissions(Permission.PRODUCT_CREATE))
]

ProductUpdater = Annotated[
    User, Depends(RequireStaffPermissions(Permission.PRODUCT_UPDATE))
]

PriceVerifier = Annotated[
    User, Depends(RequireStaffPermissions(Permission.PRODUCT_VERIFY_PRICE))
]

AvailabilityManager = Annotated[
    User, Depends(RequireStaffPermissions(Permission.PRODUCT_AVAILABILITY))
]


@router.get("", response_model=list[ProductResponse])
def search_products(
    user: ProductReader,
    service: CatalogServiceDep,
    q: str = Query(min_length=1, max_length=150),
    limit: int = Query(default=20, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    products = service.search_products(
        user.restaurant_id, q, limit=limit, offset=offset
    )
    return [ProductResponse.from_entity(p) for p in products]


@router.get("/{product_id}", response_model=ProductResponse)
def get_product(
    product_id: UUID,
    user: ProductReader,
    service: CatalogServiceDep,
):
    return ProductResponse.from_entity(
        service.get_product(user.restaurant_id, product_id)
    )


@router.post("", response_model=ProductResponse, status_code=201)
def create_product(
    payload: ProductCreate,
    user: ProductCreator,
    service: CatalogServiceDep,
):
    product = service.create_product(
        user.restaurant_id,
        payload.category_id,
        payload.name,
        Money(payload.price),
        description=payload.description,
        image_url=payload.image_url,
    )
    return ProductResponse.from_entity(product)


@router.patch("/{product_id}/price", response_model=ProductResponse)
def update_price(
    product_id: UUID,
    payload: PriceUpdate,
    user: ProductUpdater,
    service: CatalogServiceDep,
):
    product = service.change_product_price(
        user.restaurant_id, product_id, Money(payload.price)
    )
    return ProductResponse.from_entity(product)


@router.post("/{product_id}/verify-price", response_model=ProductResponse)
def verify_price(
    product_id: UUID,
    user: PriceVerifier,
    service: CatalogServiceDep,
):
    return ProductResponse.from_entity(
        service.verify_product_price(user.restaurant_id, product_id)
    )


@router.patch("/{product_id}/availability", response_model=ProductResponse)
def update_availability(
    product_id: UUID,
    payload: AvailabilityUpdate,
    user: AvailabilityManager,
    service: CatalogServiceDep,
):
    product = service.set_product_availability(
        user.restaurant_id, product_id, payload.available
    )
    return ProductResponse.from_entity(product)
