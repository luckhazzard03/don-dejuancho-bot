from dataclasses import dataclass
from uuid import UUID

from app.domain.exceptions import ConflictError, ValidationError
from app.domain.value_objects import Address, PhoneNumber


@dataclass(slots=True)
class Customer:
    """Entidad de dominio del cliente."""

    id: UUID
    restaurant_id: UUID
    phone: PhoneNumber
    full_name: str | None = None
    email: str | None = None
    active: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.phone, PhoneNumber):
            raise ValidationError(
                "Numero telefonico invalido.",
                field="phone",
            )

        if self.full_name is not None:
            self.change_name(self.full_name)

        if self.email is not None:
            self.change_email(self.email)

    def change_name(self, name: str) -> None:
        if not isinstance(name, str):
            raise ValidationError(
                "El nombre debe ser texto.",
                field="full_name",
            )

        name = " ".join(name.split())

        if not 2 <= len(name) <= 150:
            raise ValidationError(
                "Nombre del cliente invalido.",
                field="full_name",
            )

        self.full_name = name

    def change_email(self, email: str | None) -> None:
        if email is None:
            self.email = None
            return

        if not isinstance(email, str):
            raise ValidationError(
                "Correo electronico invalido.",
                field="email",
            )

        email = email.strip().lower()
        local, separator, domain = email.partition("@")

        if (
            not separator
            or not local
            or not domain
            or "@" in domain
            or "." not in domain
            or any(char.isspace() for char in email)
            or len(email) > 150
        ):
            raise ValidationError(
                "Correo electronico invalido.",
                field="email",
            )

        self.email = email

    def activate(self) -> None:
        self.active = True

    def deactivate(self) -> None:
        self.active = False

    def ensure_active(self) -> None:
        if not self.active:
            raise ConflictError(
                "El cliente se encuentra inactivo.",
                code="CUSTOMER_INACTIVE",
            )

    @property
    def has_name(self) -> bool:
        return bool(self.full_name)

    @property
    def can_place_order(self) -> bool:
        return self.active and self.has_name


@dataclass(slots=True)
class CustomerAddress:
    """Direccion registrada por un cliente."""

    id: UUID
    restaurant_id: UUID
    customer_id: UUID
    address: Address
    label: str | None = None
    is_default: bool = False
    active: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.address, Address):
            raise ValidationError(
                "Direccion invalida.",
                field="address",
            )

        if self.label is not None:
            self.change_label(self.label)

        if self.is_default and not self.active:
            raise ConflictError(
                "Una direccion inactiva no puede ser principal.",
                code="ADDRESS_INACTIVE",
            )

    def change_label(self, label: str) -> None:
        if not isinstance(label, str):
            raise ValidationError(
                "Etiqueta invalida.",
                field="label",
            )

        label = label.strip()

        if not label or len(label) > 50:
            raise ValidationError(
                "Etiqueta de direccion invalida.",
                field="label",
            )

        self.label = label

    def change_address(self, address: Address) -> None:
        if not isinstance(address, Address):
            raise ValidationError(
                "Direccion invalida.",
                field="address",
            )

        self.address = address

    def set_default(self) -> None:
        self.ensure_active()
        self.is_default = True

    def unset_default(self) -> None:
        self.is_default = False

    def activate(self) -> None:
        self.active = True

    def deactivate(self) -> None:
        self.active = False
        self.is_default = False

    def ensure_active(self) -> None:
        if not self.active:
            raise ConflictError(
                "La direccion se encuentra inactiva.",
                code="ADDRESS_INACTIVE",
            )

    def belongs_to(self, customer: Customer) -> bool:
        return (
            self.customer_id == customer.id
            and self.restaurant_id == customer.restaurant_id
        )
