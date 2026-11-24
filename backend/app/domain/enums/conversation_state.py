from enum import StrEnum


class ConversationState(StrEnum):
    MAIN_MENU = "main_menu"

    SELECT_CATEGORY = "select_category"
    SELECT_PRODUCT = "select_product"
    SELECT_MODIFIERS = "select_modifiers"
    SELECT_QUANTITY = "select_quantity"

    CART_SUMMARY = "cart_summary"
    SELECT_FULFILLMENT = "select_fulfillment"

    ENTER_NAME = "enter_name"
    ENTER_ADDRESS = "enter_address"

    SELECT_PAYMENT = "select_payment"
    CONFIRM_ORDER = "confirm_order"

    ORDER_CREATED = "order_created"
    ORDER_TRACKING = "order_tracking"
    CANCEL_ORDER = "cancel_order"

    HUMAN_SUPPORT = "human_support"
