from collections.abc import Mapping
from types import MappingProxyType

from app.core.permissions import PermissionPolicy
from app.domain.enums.order_status import OrderStatus
from app.domain.enums.permission import Permission
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import AuthorizationError

ORDER_STATUS_PERMISSIONS: Mapping[OrderStatus, Permission] = MappingProxyType(
    {
        OrderStatus.ACCEPTED: Permission.ORDER_ACCEPT,
        OrderStatus.REJECTED: Permission.ORDER_REJECT,
        OrderStatus.PREPARING: Permission.ORDER_PREPARE,
        OrderStatus.READY: Permission.ORDER_READY,
        OrderStatus.DISPATCHED: Permission.ORDER_DISPATCH,
        OrderStatus.DELIVERED: Permission.ORDER_DELIVER,
        OrderStatus.CANCELLED: Permission.ORDER_CANCEL,
    }
)


class OrderPermissionPolicy:
    """Autorizacion de cambios de estado de pedidos."""

    def __init__(
        self,
        permission_policy: PermissionPolicy,
    ) -> None:
        self._permission_policy = permission_policy

    def require_transition(
        self,
        role: UserRole,
        target_status: OrderStatus,
    ) -> None:
        if not isinstance(target_status, OrderStatus):
            raise AuthorizationError("Estado de pedido no autorizado.")

        permission = ORDER_STATUS_PERMISSIONS.get(target_status)

        if permission is None:
            raise AuthorizationError("Cambio de estado no autorizado.")

        self._permission_policy.require_permission(
            role,
            permission,
        )
