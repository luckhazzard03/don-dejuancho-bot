from dataclasses import dataclass, field
from uuid import UUID

from app.domain.enums.user_role import UserRole
from app.domain.exceptions.authorization import AuthorizationError
from app.domain.value_objects.phone_number import PhoneNumber


@dataclass(slots=True)
class User:
    """Representacion de dominio de un empleado."""

    id: UUID
    restaurant_id: UUID
    role: UserRole
    full_name: str
    email: str
    password_hash: str = field(repr=False)
    phone: PhoneNumber | None = None
    active: bool = True
    whatsapp_authorized: bool = False

    def ensure_active(self) -> None:
        if not self.active:
            raise AuthorizationError("Usuario inactivo.")

    def can_use_whatsapp(self) -> bool:
        return self.active and self.whatsapp_authorized and self.phone is not None

    def activate(self) -> None:
        self.active = True

    def deactivate(self) -> None:
        self.active = False
        self.whatsapp_authorized = False

    def revoke_whatsapp(self) -> None:
        self.whatsapp_authorized = False
