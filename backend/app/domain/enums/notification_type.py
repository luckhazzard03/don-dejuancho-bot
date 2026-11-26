from enum import StrEnum


class NotificationType(StrEnum):
    CHATBOT_RESPONSE = "chatbot_response"
    ORDER_CREATED = "order_created"
    ORDER_ACCEPTED = "order_accepted"
    ORDER_PREPARING = "order_preparing"
    ORDER_READY = "order_ready"
    ORDER_DISPATCHED = "order_dispatched"
    ORDER_DELIVERED = "order_delivered"
    ORDER_CANCELLED = "order_cancelled"
    ORDER_REJECTED = "order_rejected"
    PAYMENT_CONFIRMED = "payment_confirmed"
    PAYMENT_REJECTED = "payment_rejected"
    KITCHEN_TICKET = "kitchen_ticket"
    HUMAN_SUPPORT = "human_support"
    REFUND_REQUESTED = "refund_requested"
    REFUND_CONFIRMED = "refund_confirmed"
