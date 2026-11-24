from enum import StrEnum


class UserRole(StrEnum):
    SUPERADMIN = "superadmin"
    OWNER = "owner"
    ADMIN = "admin"
    CASHIER = "cashier"
    KITCHEN = "kitchen"
    DISPATCHER = "dispatcher"
