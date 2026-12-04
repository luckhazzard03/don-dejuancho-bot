from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BeforeValidator, Field

from app.domain.enums.cart_status import CartStatus
from app.domain.enums.fulfillment_type import FulfillmentType
from app.domain.enums.order_status import OrderStatus
from app.domain.enums.payment_status import PaymentStatus
from app.domain.enums.refund_status import RefundStatus
from app.domain.enums.sales_channel import SalesChannel
from app.domain.value_objects import Money, PhoneNumber
from app.schemas.base import RequestSchema, ResponseSchema
from app.schemas.customer import AddressData

MoneyInput = Annotated[
    Decimal,
    Field(ge=0, max_digits=14, decimal_places=2),
]

PositiveMoney = Annotated[
    Decimal,
    Field(gt=0, max_digits=14, decimal_places=2),
]

MoneyOutput = Annotated[
    Decimal,
    BeforeValidator(lambda value: value.amount if isinstance(value, Money) else value),
]

PhoneOutput = Annotated[
    str,
    BeforeValidator(
        lambda value: value.value if isinstance(value, PhoneNumber) else value
    ),
]

Quantity = Annotated[int, Field(ge=1, le=100, strict=True)]

IdempotencyKey = Annotated[str, Field(min_length=1, max_length=150)]


class CartCreate(RequestSchema):
    customer_id: UUID


class ModifierSelection(RequestSchema):
    modifier_id: UUID
    quantity: Quantity = 1


class CartItemCreate(RequestSchema):
    product_id: UUID
    quantity: Quantity = 1
    modifiers: list[ModifierSelection] = Field(default_factory=list, max_length=50)
    notes: str | None = Field(default=None, max_length=500)


class QuantityUpdate(RequestSchema):
    quantity: Quantity


class CartModifierResponse(ResponseSchema):
    id: UUID
    modifier_id: UUID
    name: str
    unit_price: MoneyOutput
    quantity: int
    total: MoneyOutput


class CartItemResponse(ResponseSchema):
    id: UUID
    product_id: UUID
    product_name: str
    unit_price: MoneyOutput
    quantity: int
    modifiers: list[CartModifierResponse]
    notes: str | None
    unit_total: MoneyOutput
    subtotal: MoneyOutput


class CartResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    customer_id: UUID
    status: CartStatus
    expires_at: datetime | None
    items: list[CartItemResponse]
    total_quantity: int
    subtotal: MoneyOutput
    is_empty: bool


class CheckoutRequest(RequestSchema):
    fulfillment_type: FulfillmentType
    expected_total: MoneyInput
    sales_channel: SalesChannel = SalesChannel.COUNTER
    delivery_address: AddressData | None = None


class OrderModifierResponse(ResponseSchema):
    id: UUID
    modifier_id: UUID
    modifier_name: str
    unit_price: MoneyOutput
    quantity: int
    line_total: MoneyOutput


class OrderItemResponse(ResponseSchema):
    id: UUID
    product_id: UUID
    product_name: str
    unit_price: MoneyOutput
    quantity: int
    modifiers: list[OrderModifierResponse]
    notes: str | None
    line_total: MoneyOutput


class OrderHistoryResponse(ResponseSchema):
    previous_status: OrderStatus | None
    new_status: OrderStatus
    actor_type: str
    source: str
    changed_by_user_id: UUID | None
    reason: str | None
    created_at: datetime


class OrderResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    customer_id: UUID
    cart_id: UUID | None
    order_number: str
    customer_name: str
    customer_phone: PhoneOutput
    sales_channel: SalesChannel
    fulfillment_type: FulfillmentType
    status: OrderStatus
    items: list[OrderItemResponse]
    subtotal: MoneyOutput
    delivery_fee: MoneyOutput
    discount: MoneyOutput
    total: MoneyOutput
    total_quantity: int
    history: list[OrderHistoryResponse]


class OrderStatusUpdate(RequestSchema):
    status: OrderStatus
    reason: str | None = Field(default=None, max_length=500)


class ReasonRequest(RequestSchema):
    reason: str = Field(min_length=1, max_length=500)


class PaymentMethodResponse(ResponseSchema):
    id: UUID
    code: str
    name: str
    description: str | None
    instructions: str | None
    requires_reference: bool
    requires_receipt: bool
    active: bool

    account_number: str | None = Field(default=None, max_length=100)
    payment_key: str | None = Field(default=None, max_length=150)
    qr_reference: str | None = Field(default=None, max_length=500)


class PaymentCreate(RequestSchema):
    method_id: UUID
    amount: PositiveMoney
    idempotency_key: IdempotencyKey


class PaymentConfirm(RequestSchema):
    received_amount: MoneyInput | None = None
    transaction_reference: str | None = Field(default=None, max_length=255)
    receipt_reference: str | None = Field(default=None, max_length=255)


class RefundCreate(RequestSchema):
    amount: PositiveMoney
    reason: str = Field(min_length=1, max_length=500)
    idempotency_key: IdempotencyKey


class RefundConfirm(RequestSchema):
    transaction_reference: str | None = Field(default=None, max_length=255)


class RefundResponse(ResponseSchema):
    id: UUID
    payment_id: UUID
    amount: MoneyOutput
    reason: str
    status: RefundStatus
    authorized_by_user_id: UUID
    transaction_reference: str | None
    confirmed_at: datetime | None


class PaymentResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    order_id: UUID
    payment_method_id: UUID
    amount: MoneyOutput
    status: PaymentStatus
    received_amount: MoneyOutput | None
    change_amount: MoneyOutput
    transaction_reference: str | None
    receipt_reference: str | None
    confirmed_at: datetime | None
    refunded_amount: MoneyOutput
    net_paid_amount: MoneyOutput
    refundable_amount: MoneyOutput


class PaymentMethodUpdate(RequestSchema):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    instructions: str | None = Field(default=None, max_length=2000)
    requires_reference: bool = False
    requires_receipt: bool = False

    account_number: str | None = Field(default=None, max_length=100)
    payment_key: str | None = Field(default=None, max_length=150)
    qr_reference: str | None = Field(default=None, max_length=500)


class PaymentMethodCreate(PaymentMethodUpdate):
    code: str = Field(
        min_length=1,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_-]+$",
    )
