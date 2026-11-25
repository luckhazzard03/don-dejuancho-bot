from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.service_dependencies import OrderServiceDep
from app.api.staff_dependencies import RequireStaffPermissions
from app.domain.entities.user import User
from app.domain.enums.order_status import OrderStatus
from app.domain.enums.permission import Permission
from app.schemas.commercial import (
    OrderHistoryResponse,
    OrderResponse,
    OrderStatusUpdate,
    ReasonRequest,
)

router = APIRouter(tags=["Orders"])

OrderReader = Annotated[User, Depends(RequireStaffPermissions(Permission.ORDER_READ))]

OrderCanceller = Annotated[
    User, Depends(RequireStaffPermissions(Permission.ORDER_CANCEL))
]

OrderOperator = Annotated[
    User,
    Depends(
        RequireStaffPermissions(
            Permission.ORDER_ACCEPT,
            Permission.ORDER_REJECT,
            Permission.ORDER_PREPARE,
            Permission.ORDER_READY,
            Permission.ORDER_DISPATCH,
            Permission.ORDER_DELIVER,
            Permission.ORDER_CANCEL,
            require_all=False,
        )
    ),
]


@router.get("/orders", response_model=list[OrderResponse])
def list_orders(
    user: OrderReader,
    service: OrderServiceDep,
    status: OrderStatus | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    return service.list_orders(
        user.restaurant_id,
        status=status,
        limit=limit,
        offset=offset,
    )


@router.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: UUID,
    user: OrderReader,
    service: OrderServiceDep,
):
    return service.get_order(user.restaurant_id, order_id)


@router.get(
    "/customers/{customer_id}/orders",
    response_model=list[OrderResponse],
)
def list_customer_orders(
    customer_id: UUID,
    user: OrderReader,
    service: OrderServiceDep,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    return service.list_customer_orders(
        user.restaurant_id,
        customer_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/orders/{order_id}/history",
    response_model=list[OrderHistoryResponse],
)
def get_history(
    order_id: UUID,
    user: OrderReader,
    service: OrderServiceDep,
):
    return service.get_order(user.restaurant_id, order_id).history


@router.patch(
    "/orders/{order_id}/status",
    response_model=OrderResponse,
)
def change_status(
    order_id: UUID,
    payload: OrderStatusUpdate,
    user: OrderOperator,
    service: OrderServiceDep,
):
    return service.change_status(
        user.restaurant_id,
        order_id,
        payload.status,
        user.id,
        reason=payload.reason,
    )


@router.post(
    "/orders/{order_id}/cancel",
    response_model=OrderResponse,
)
def cancel_order(
    order_id: UUID,
    payload: ReasonRequest,
    user: OrderCanceller,
    service: OrderServiceDep,
):
    return service.change_status(
        user.restaurant_id,
        order_id,
        OrderStatus.CANCELLED,
        user.id,
        reason=payload.reason,
    )
