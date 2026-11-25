from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.api.service_dependencies import ModifierServiceDep
from app.api.staff_dependencies import RequireStaffPermissions
from app.domain.entities.user import User
from app.domain.enums.permission import Permission
from app.domain.value_objects import Money
from app.schemas.catalog import (
    ModifierCreate,
    ModifierGroupCreate,
    ModifierGroupResponse,
    ModifierOptionsResponse,
    ModifierResponse,
)

router = APIRouter(tags=["Modifiers"])

ModifierReader = Annotated[
    User, Depends(RequireStaffPermissions(Permission.MODIFIER_READ))
]

ModifierCreator = Annotated[
    User, Depends(RequireStaffPermissions(Permission.MODIFIER_CREATE))
]

ModifierUpdater = Annotated[
    User, Depends(RequireStaffPermissions(Permission.MODIFIER_UPDATE))
]


@router.get(
    "/products/{product_id}/modifiers",
    response_model=list[ModifierOptionsResponse],
)
def list_options(
    product_id: UUID,
    user: ModifierReader,
    service: ModifierServiceDep,
):
    options = service.list_options(user.restaurant_id, product_id)
    return [
        ModifierOptionsResponse(
            group=ModifierGroupResponse.model_validate(option.group),
            modifiers=[
                ModifierResponse.from_entity(modifier) for modifier in option.modifiers
            ],
        )
        for option in options
    ]


@router.post(
    "/modifier-groups",
    response_model=ModifierGroupResponse,
    status_code=201,
)
def create_group(
    payload: ModifierGroupCreate,
    user: ModifierCreator,
    service: ModifierServiceDep,
):
    return service.create_group(
        user.restaurant_id,
        payload.name,
        min_select=payload.min_select,
        max_select=payload.max_select,
    )


@router.post(
    "/modifier-groups/{group_id}/modifiers",
    response_model=ModifierResponse,
    status_code=201,
)
def create_modifier(
    group_id: UUID,
    payload: ModifierCreate,
    user: ModifierCreator,
    service: ModifierServiceDep,
):
    modifier = service.create_modifier(
        user.restaurant_id,
        group_id,
        payload.name,
        Money(payload.extra_price),
    )
    return ModifierResponse.from_entity(modifier)


@router.put(
    "/products/{product_id}/modifier-groups/{group_id}",
    status_code=204,
)
def assign_group(
    product_id: UUID,
    group_id: UUID,
    user: ModifierUpdater,
    service: ModifierServiceDep,
):
    service.assign_group(user.restaurant_id, product_id, group_id)
    return Response(status_code=204)
