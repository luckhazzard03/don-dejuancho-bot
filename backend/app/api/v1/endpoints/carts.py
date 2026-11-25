from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.service_dependencies import CartServiceDep, OrderServiceDep
from app.api.staff_dependencies import RequireStaffPermissions
from app.domain.entities.user import User
from app.domain.enums.fulfillment_type import FulfillmentType
from app.domain.enums.permission import Permission
from app.domain.exceptions import ConflictError
from app.domain.value_objects import Money
from app.schemas.commercial import (
    CartCreate,
    CartItemCreate,
    CartResponse,
    CheckoutRequest,
    OrderResponse,
    QuantityUpdate,
)

router = APIRouter(tags=["Carts"])

CartReader = Annotated[User, Depends(RequireStaffPermissions(Permission.CART_READ))]

CartCreator = Annotated[User, Depends(RequireStaffPermissions(Permission.CART_CREATE))]

CartUpdater = Annotated[User, Depends(RequireStaffPermissions(Permission.CART_UPDATE))]

CheckoutUser = Annotated[
    User,
    Depends(
        RequireStaffPermissions(
            Permission.CART_CHECKOUT,
            Permission.ORDER_CREATE,
        )
    ),
]


@router.post("/carts", response_model=CartResponse)
def create_cart(
    payload: CartCreate,
    user: CartCreator,
    service: CartServiceDep,
):
    return service.get_or_create(user.restaurant_id, payload.customer_id)


@router.get(
    "/customers/{customer_id}/carts/{cart_id}",
    response_model=CartResponse,
)
def get_cart(
    customer_id: UUID,
    cart_id: UUID,
    user: CartReader,
    service: CartServiceDep,
):
    return service.get_cart(user.restaurant_id, customer_id, cart_id)


@router.post(
    "/customers/{customer_id}/carts/{cart_id}/items",
    response_model=CartResponse,
)
def add_item(
    customer_id: UUID,
    cart_id: UUID,
    payload: CartItemCreate,
    user: CartUpdater,
    service: CartServiceDep,
):
    return service.add_product(
        user.restaurant_id,
        customer_id,
        cart_id,
        payload.product_id,
        quantity=payload.quantity,
        selections=tuple(
            (modifier.modifier_id, modifier.quantity) for modifier in payload.modifiers
        ),
        notes=payload.notes,
    )


@router.patch(
    "/customers/{customer_id}/carts/{cart_id}/items/{item_id}",
    response_model=CartResponse,
)
def update_quantity(
    customer_id: UUID,
    cart_id: UUID,
    item_id: UUID,
    payload: QuantityUpdate,
    user: CartUpdater,
    service: CartServiceDep,
):
    return service.change_quantity(
        user.restaurant_id,
        customer_id,
        cart_id,
        item_id,
        payload.quantity,
    )


@router.delete(
    "/customers/{customer_id}/carts/{cart_id}/items/{item_id}",
    response_model=CartResponse,
)
def remove_item(
    customer_id: UUID,
    cart_id: UUID,
    item_id: UUID,
    user: CartUpdater,
    service: CartServiceDep,
):
    return service.remove_item(user.restaurant_id, customer_id, cart_id, item_id)


@router.delete(
    "/customers/{customer_id}/carts/{cart_id}/items",
    response_model=CartResponse,
)
def clear_cart(
    customer_id: UUID,
    cart_id: UUID,
    user: CartUpdater,
    service: CartServiceDep,
):
    return service.clear(user.restaurant_id, customer_id, cart_id)


@router.post(
    "/customers/{customer_id}/carts/{cart_id}/cancel",
    response_model=CartResponse,
)
def cancel_cart(
    customer_id: UUID,
    cart_id: UUID,
    user: CartUpdater,
    service: CartServiceDep,
):
    return service.cancel(user.restaurant_id, customer_id, cart_id)


@router.post(
    "/customers/{customer_id}/carts/{cart_id}/checkout",
    response_model=OrderResponse,
)
def checkout(
    customer_id: UUID,
    cart_id: UUID,
    payload: CheckoutRequest,
    user: CheckoutUser,
    service: OrderServiceDep,
):
    if payload.fulfillment_type == FulfillmentType.DELIVERY:
        raise ConflictError(
            "La tarifa de domicilio aun no esta configurada.",
            code="DELIVERY_PRICING_NOT_CONFIGURED",
        )

    if payload.delivery_address is not None:
        raise ConflictError(
            "Esta modalidad no requiere direccion de domicilio.",
            code="UNEXPECTED_DELIVERY_ADDRESS",
        )

    return service.checkout(
        user.restaurant_id,
        customer_id,
        cart_id,
        payload.fulfillment_type,
        expected_total=Money(payload.expected_total),
        sales_channel=payload.sales_channel,
    )
