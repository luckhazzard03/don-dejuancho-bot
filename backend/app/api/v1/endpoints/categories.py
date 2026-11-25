from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.service_dependencies import CatalogServiceDep
from app.api.staff_dependencies import RequireStaffPermissions
from app.domain.entities.user import User
from app.domain.enums.permission import Permission
from app.schemas.catalog import (
    CategoryCreate,
    CategoryResponse,
    ProductResponse,
)

router = APIRouter(prefix="/categories", tags=["Categories"])

CategoryReader = Annotated[
    User, Depends(RequireStaffPermissions(Permission.CATEGORY_READ))
]

CategoryCreator = Annotated[
    User, Depends(RequireStaffPermissions(Permission.CATEGORY_CREATE))
]

ProductReader = Annotated[
    User, Depends(RequireStaffPermissions(Permission.PRODUCT_READ))
]


@router.get("", response_model=list[CategoryResponse])
def list_categories(
    user: CategoryReader,
    service: CatalogServiceDep,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    return service.list_categories(user.restaurant_id, limit=limit, offset=offset)


@router.post("", response_model=CategoryResponse, status_code=201)
def create_category(
    payload: CategoryCreate,
    user: CategoryCreator,
    service: CatalogServiceDep,
):
    return service.create_category(
        user.restaurant_id,
        payload.name,
        description=payload.description,
        sort_order=payload.sort_order,
    )


@router.get(
    "/{category_id}/products",
    response_model=list[ProductResponse],
)
def list_category_products(
    category_id: UUID,
    user: ProductReader,
    service: CatalogServiceDep,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    products = service.list_products(
        user.restaurant_id,
        category_id,
        limit=limit,
        offset=offset,
    )
    return [ProductResponse.from_entity(p) for p in products]
