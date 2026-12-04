from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.service_dependencies import PaymentServiceDep
from app.api.staff_dependencies import RequireStaffPermissions
from app.domain.entities.user import User
from app.domain.enums.permission import Permission
from app.domain.value_objects import Money
from app.schemas.commercial import (
    PaymentConfirm,
    PaymentCreate,
    PaymentMethodCreate,
    PaymentMethodResponse,
    PaymentMethodUpdate,
    PaymentResponse,
    ReasonRequest,
    RefundConfirm,
    RefundCreate,
    RefundResponse,
)

router = APIRouter(tags=["Payments"])

MethodReader = Annotated[
    User, Depends(RequireStaffPermissions(Permission.PAYMENT_METHOD_READ))
]

MethodManager = Annotated[
    User,
    Depends(RequireStaffPermissions(Permission.PAYMENT_METHOD_MANAGE)),
]


PaymentReader = Annotated[
    User, Depends(RequireStaffPermissions(Permission.PAYMENT_READ))
]

PaymentCreator = Annotated[
    User, Depends(RequireStaffPermissions(Permission.PAYMENT_CREATE))
]

PaymentConfirmer = Annotated[
    User, Depends(RequireStaffPermissions(Permission.PAYMENT_CONFIRM))
]

PaymentFailer = Annotated[
    User, Depends(RequireStaffPermissions(Permission.PAYMENT_FAIL))
]

RefundReader = Annotated[User, Depends(RequireStaffPermissions(Permission.REFUND_READ))]

RefundCreator = Annotated[
    User, Depends(RequireStaffPermissions(Permission.REFUND_CREATE))
]

RefundConfirmer = Annotated[
    User, Depends(RequireStaffPermissions(Permission.REFUND_CONFIRM))
]

RefundCanceller = Annotated[
    User, Depends(RequireStaffPermissions(Permission.REFUND_CANCEL))
]


@router.get(
    "/payment-methods",
    response_model=list[PaymentMethodResponse],
)
def list_methods(
    user: MethodReader,
    service: PaymentServiceDep,
):
    return service.list_methods(user.restaurant_id)


@router.get(
    "/orders/{order_id}/payments",
    response_model=list[PaymentResponse],
)
def list_payments(
    order_id: UUID,
    user: PaymentReader,
    service: PaymentServiceDep,
):
    return service.list_order_payments(user.restaurant_id, order_id)


@router.get(
    "/payments/{payment_id}",
    response_model=PaymentResponse,
)
def get_payment(
    payment_id: UUID,
    user: PaymentReader,
    service: PaymentServiceDep,
):
    return service.get_payment(user.restaurant_id, payment_id)


@router.post(
    "/orders/{order_id}/payments",
    response_model=PaymentResponse,
)
def register_payment(
    order_id: UUID,
    payload: PaymentCreate,
    user: PaymentCreator,
    service: PaymentServiceDep,
):
    return service.register_payment(
        user.restaurant_id,
        order_id,
        payload.method_id,
        Money(payload.amount),
        payload.idempotency_key,
        user.id,
    )


@router.patch(
    "/payments/{payment_id}/confirm",
    response_model=PaymentResponse,
)
def confirm_payment(
    payment_id: UUID,
    payload: PaymentConfirm,
    user: PaymentConfirmer,
    service: PaymentServiceDep,
):
    return service.confirm_payment(
        user.restaurant_id,
        payment_id,
        user.id,
        received_amount=(
            Money(payload.received_amount)
            if payload.received_amount is not None
            else None
        ),
        transaction_reference=payload.transaction_reference,
        receipt_reference=payload.receipt_reference,
    )


@router.patch(
    "/payments/{payment_id}/fail",
    response_model=PaymentResponse,
)
def fail_payment(
    payment_id: UUID,
    payload: ReasonRequest,
    user: PaymentFailer,
    service: PaymentServiceDep,
):
    return service.fail_payment(
        user.restaurant_id,
        payment_id,
        user.id,
        payload.reason,
    )


@router.get(
    "/payments/{payment_id}/refunds",
    response_model=list[RefundResponse],
)
def list_refunds(
    payment_id: UUID,
    user: RefundReader,
    service: PaymentServiceDep,
):
    return service.list_refunds(user.restaurant_id, payment_id)


@router.post(
    "/payments/{payment_id}/refunds",
    response_model=RefundResponse,
)
def request_refund(
    payment_id: UUID,
    payload: RefundCreate,
    user: RefundCreator,
    service: PaymentServiceDep,
):
    return service.request_refund(
        user.restaurant_id,
        payment_id,
        user.id,
        Money(payload.amount),
        payload.reason,
        payload.idempotency_key,
    )


@router.patch(
    "/payments/{payment_id}/refunds/{refund_id}/confirm",
    response_model=RefundResponse,
)
def confirm_refund(
    payment_id: UUID,
    refund_id: UUID,
    payload: RefundConfirm,
    user: RefundConfirmer,
    service: PaymentServiceDep,
):
    return service.confirm_refund(
        user.restaurant_id,
        payment_id,
        refund_id,
        user.id,
        transaction_reference=payload.transaction_reference,
    )


@router.patch(
    "/payments/{payment_id}/refunds/{refund_id}/cancel",
    response_model=RefundResponse,
)
def cancel_refund(
    payment_id: UUID,
    refund_id: UUID,
    user: RefundCanceller,
    service: PaymentServiceDep,
):
    return service.cancel_refund(
        user.restaurant_id,
        payment_id,
        refund_id,
        user.id,
    )


@router.get(
    "/payment-methods/admin",
    response_model=list[PaymentMethodResponse],
)
def list_admin_methods(
    user: MethodManager,
    service: PaymentServiceDep,
    active_only: bool = False,
):
    return service.list_admin_methods(
        user.restaurant_id,
        user.id,
        active_only=active_only,
    )


@router.post(
    "/payment-methods",
    response_model=PaymentMethodResponse,
    status_code=201,
)
def create_method(
    payload: PaymentMethodCreate,
    user: MethodManager,
    service: PaymentServiceDep,
):
    return service.create_method(
        user.restaurant_id,
        user.id,
        **payload.model_dump(),
    )


@router.get(
    "/payment-methods/{method_id}",
    response_model=PaymentMethodResponse,
)
def get_method(
    method_id: UUID,
    user: MethodManager,
    service: PaymentServiceDep,
):
    return service.get_method(
        user.restaurant_id,
        method_id,
        user.id,
    )


@router.patch(
    "/payment-methods/{method_id}",
    response_model=PaymentMethodResponse,
)
def update_method(
    method_id: UUID,
    payload: PaymentMethodUpdate,
    user: MethodManager,
    service: PaymentServiceDep,
):
    return service.update_method(
        user.restaurant_id,
        method_id,
        user.id,
        **payload.model_dump(),
    )


@router.patch(
    "/payment-methods/{method_id}/activate",
    response_model=PaymentMethodResponse,
)
def activate_method(
    method_id: UUID,
    user: MethodManager,
    service: PaymentServiceDep,
):
    return service.set_method_active(
        user.restaurant_id,
        method_id,
        user.id,
        active=True,
    )


@router.patch(
    "/payment-methods/{method_id}/deactivate",
    response_model=PaymentMethodResponse,
)
def deactivate_method(
    method_id: UUID,
    user: MethodManager,
    service: PaymentServiceDep,
):
    return service.set_method_active(
        user.restaurant_id,
        method_id,
        user.id,
        active=False,
    )
