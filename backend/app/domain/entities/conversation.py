from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from app.domain.entities.cart import Cart
from app.domain.entities.customer import Customer
from app.domain.enums.conversation_state import ConversationState
from app.domain.enums.conversation_status import ConversationStatus
from app.domain.exceptions import ConflictError, ValidationError
from app.domain.value_objects import PhoneNumber


@dataclass(slots=True)
class ConversationSession:
    """Sesion de conversacion del cliente."""

    id: UUID
    restaurant_id: UUID
    phone: PhoneNumber

    customer_id: UUID | None = None
    cart_id: UUID | None = None
    assigned_user_id: UUID | None = None

    state: ConversationState = ConversationState.MAIN_MENU
    status: ConversationStatus = ConversationStatus.ACTIVE

    version: int = 1

    last_message_at: datetime | None = None
    last_customer_message_at: datetime | None = None
    expires_at: datetime | None = None
    closed_at: datetime | None = None

    _context: dict[str, Any] = field(
        default_factory=dict,
        repr=False,
    )

    def __post_init__(self) -> None:
        if not isinstance(self.phone, PhoneNumber):
            raise ValidationError(
                "Telefono de conversacion invalido.",
                field="phone",
            )

        if not isinstance(self.state, ConversationState):
            raise ValidationError(
                "Estado de conversacion invalido.",
                field="state",
            )

        if not isinstance(self.status, ConversationStatus):
            raise ValidationError(
                "Estado de sesion invalido.",
                field="status",
            )

        if (
            isinstance(self.version, bool)
            or not isinstance(self.version, int)
            or self.version < 1
        ):
            raise ValidationError(
                "Version de conversacion invalida.",
                field="version",
            )

        if not isinstance(self._context, dict):
            raise ValidationError(
                "Contexto de conversacion invalido.",
                field="context",
            )

        self._context = deepcopy(self._context)

        for name in (
            "last_message_at",
            "last_customer_message_at",
            "expires_at",
            "closed_at",
        ):
            value = getattr(self, name)

            if value is not None and (
                not isinstance(value, datetime) or value.utcoffset() is None
            ):
                raise ValidationError(
                    "La fecha debe incluir zona horaria.",
                    field=name,
                )

        if self.status == ConversationStatus.HUMAN_HANDOFF:
            if self.state != ConversationState.HUMAN_SUPPORT:
                raise ValidationError(
                    "Estado de atencion humana inconsistente.",
                    field="state",
                )

        elif self.state == ConversationState.HUMAN_SUPPORT:
            raise ValidationError(
                "La sesion no corresponde a atencion humana.",
                field="state",
            )

        if (
            self.status
            in {
                ConversationStatus.CLOSED,
                ConversationStatus.EXPIRED,
            }
            and self.closed_at is None
        ):
            raise ValidationError(
                "La sesion requiere fecha de cierre.",
                field="closed_at",
            )

    @classmethod
    def create(
        cls,
        restaurant_id: UUID,
        phone: PhoneNumber,
        timeout_minutes: int = 60,
    ) -> "ConversationSession":
        cls._validate_timeout(timeout_minutes)

        now = datetime.now(UTC)

        return cls(
            id=uuid4(),
            restaurant_id=restaurant_id,
            phone=phone,
            expires_at=now + timedelta(minutes=timeout_minutes),
        )

    @staticmethod
    def _validate_timeout(timeout_minutes: int) -> None:
        if (
            isinstance(timeout_minutes, bool)
            or not isinstance(timeout_minutes, int)
            or timeout_minutes <= 0
        ):
            raise ValidationError(
                "Tiempo de expiracion invalido.",
                field="timeout_minutes",
            )

    @property
    def context(self) -> dict[str, Any]:
        return deepcopy(self._context)

    @property
    def is_terminal(self) -> bool:
        return self.status in {
            ConversationStatus.CLOSED,
            ConversationStatus.EXPIRED,
        }

    @property
    def is_expired(self) -> bool:
        if self.status == ConversationStatus.EXPIRED:
            return True

        if self.status != ConversationStatus.ACTIVE:
            return False

        if self.expires_at is None:
            return False

        return datetime.now(UTC) >= self.expires_at

    @property
    def is_active(self) -> bool:
        return self.status == ConversationStatus.ACTIVE and not self.is_expired

    @property
    def requires_human(self) -> bool:
        return self.status == ConversationStatus.HUMAN_HANDOFF

    @property
    def can_automate(self) -> bool:
        return self.is_active

    def ensure_open(self) -> None:
        if self.is_terminal:
            raise ConflictError(
                "La conversacion se encuentra cerrada.",
                code="CONVERSATION_CLOSED",
            )

        if self.is_expired:
            raise ConflictError(
                "La conversacion ha expirado.",
                code="CONVERSATION_EXPIRED",
            )

    def ensure_active(self) -> None:
        self.ensure_open()

        if self.requires_human:
            raise ConflictError(
                "La conversacion requiere atencion humana.",
                code="HUMAN_HANDOFF_ACTIVE",
            )

    def attach_customer(self, customer: Customer) -> None:
        self.ensure_active()
        customer.ensure_active()

        if customer.restaurant_id != self.restaurant_id or customer.phone != self.phone:
            raise ConflictError(
                "El cliente no corresponde a la conversacion.",
                code="CUSTOMER_OWNERSHIP_ERROR",
            )

        if self.customer_id not in {None, customer.id}:
            raise ConflictError(
                "La conversacion pertenece a otro cliente.",
                code="CUSTOMER_ALREADY_ASSIGNED",
            )

        self.customer_id = customer.id

    def attach_cart(self, cart: Cart) -> None:
        self.ensure_active()
        cart.ensure_active()

        if (
            self.customer_id is None
            or cart.customer_id != self.customer_id
            or cart.restaurant_id != self.restaurant_id
        ):
            raise ConflictError(
                "El carrito no corresponde a la conversacion.",
                code="CART_OWNERSHIP_ERROR",
            )

        if self.cart_id not in {None, cart.id}:
            raise ConflictError(
                "La conversacion ya tiene un carrito asociado.",
                code="CART_ALREADY_ASSIGNED",
            )

        self.cart_id = cart.id

    def detach_cart(self) -> None:
        self.ensure_active()
        self.cart_id = None

    def change_state(self, state: ConversationState) -> None:
        self.ensure_active()

        if not isinstance(state, ConversationState):
            raise ValidationError(
                "Estado de conversacion invalido.",
                field="state",
            )

        if state == ConversationState.HUMAN_SUPPORT:
            raise ConflictError(
                "Utilice el proceso de atencion humana.",
                code="HANDOFF_REQUIRED",
            )

        self.state = state

    def update_context(self, **values: Any) -> None:
        self.ensure_active()

        updated = deepcopy(self._context)
        updated.update(deepcopy(values))

        self._context = updated

    def get_context_value(
        self,
        key: str,
        default: Any = None,
    ) -> Any:
        return deepcopy(self._context.get(key, default))

    def remove_context_value(self, key: str) -> None:
        self.ensure_active()
        self._context.pop(key, None)

    def clear_context(self) -> None:
        self.ensure_active()
        self._context = {}

    def register_customer_message(
        self,
        timeout_minutes: int = 60,
    ) -> None:
        self.ensure_open()
        self._validate_timeout(timeout_minutes)

        now = datetime.now(UTC)

        self.last_message_at = now
        self.last_customer_message_at = now

        if self.status == ConversationStatus.ACTIVE:
            self.expires_at = now + timedelta(minutes=timeout_minutes)

    def register_outgoing_message(self) -> None:
        self.ensure_open()
        self.last_message_at = datetime.now(UTC)

    def reset(self) -> None:
        self.ensure_active()

        self.state = ConversationState.MAIN_MENU
        self._context = {}

    def request_human_support(self) -> None:
        self.ensure_active()

        self.state = ConversationState.HUMAN_SUPPORT
        self.status = ConversationStatus.HUMAN_HANDOFF
        self.assigned_user_id = None
        self.expires_at = None

    def assign_staff(self, user_id: UUID) -> None:
        self.ensure_open()

        if not self.requires_human:
            raise ConflictError(
                "La conversacion no requiere atencion humana.",
                code="HANDOFF_NOT_ACTIVE",
            )

        if not isinstance(user_id, UUID):
            raise ValidationError(
                "Identificador de empleado invalido.",
                field="user_id",
            )

        self.assigned_user_id = user_id

    def resume_automation(
        self,
        timeout_minutes: int = 60,
    ) -> None:
        self.ensure_open()
        self._validate_timeout(timeout_minutes)

        if not self.requires_human:
            raise ConflictError(
                "La conversacion no esta en atencion humana.",
                code="HANDOFF_NOT_ACTIVE",
            )

        self.status = ConversationStatus.ACTIVE
        self.state = ConversationState.MAIN_MENU
        self.assigned_user_id = None
        self._context = {}

        self.expires_at = datetime.now(UTC) + timedelta(minutes=timeout_minutes)

    def close(self) -> None:
        self.ensure_open()

        self.status = ConversationStatus.CLOSED
        self.state = ConversationState.MAIN_MENU
        self.closed_at = datetime.now(UTC)
        self.assigned_user_id = None
        self.expires_at = None
        self._context = {}

    def expire(self) -> None:
        if self.status != ConversationStatus.ACTIVE or not self.is_expired:
            raise ConflictError(
                "La conversacion no puede expirar.",
                code="CONVERSATION_NOT_EXPIRED",
            )

        self.status = ConversationStatus.EXPIRED
        self.closed_at = datetime.now(UTC)
        self.assigned_user_id = None
        self._context = {}
