from collections.abc import Mapping
from types import MappingProxyType
from uuid import UUID

from app.domain.enums.permission import Permission
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import AuthorizationError

CATALOG_READ = frozenset(
    {
        Permission.CATEGORY_READ,
        Permission.PRODUCT_READ,
        Permission.MODIFIER_READ,
    }
)

CATALOG_MANAGE = CATALOG_READ | frozenset(
    {
        Permission.CATEGORY_CREATE,
        Permission.CATEGORY_UPDATE,
        Permission.CATEGORY_DEACTIVATE,
        Permission.PRODUCT_CREATE,
        Permission.PRODUCT_UPDATE,
        Permission.PRODUCT_DEACTIVATE,
        Permission.PRODUCT_AVAILABILITY,
        Permission.PRODUCT_VERIFY_PRICE,
        Permission.MODIFIER_CREATE,
        Permission.MODIFIER_UPDATE,
        Permission.MODIFIER_DEACTIVATE,
    }
)

CUSTOMER_MANAGE = frozenset(
    {
        Permission.CUSTOMER_READ,
        Permission.CUSTOMER_CREATE,
        Permission.CUSTOMER_UPDATE,
    }
)

CART_MANAGE = frozenset(
    {
        Permission.CART_READ,
        Permission.CART_CREATE,
        Permission.CART_UPDATE,
        Permission.CART_CHECKOUT,
    }
)

ORDER_MANAGE = frozenset(
    {
        Permission.ORDER_READ,
        Permission.ORDER_CREATE,
        Permission.ORDER_ACCEPT,
        Permission.ORDER_REJECT,
        Permission.ORDER_PREPARE,
        Permission.ORDER_READY,
        Permission.ORDER_DISPATCH,
        Permission.ORDER_DELIVER,
        Permission.ORDER_CANCEL,
    }
)

PAYMENT_MANAGE = frozenset(
    {
        Permission.PAYMENT_METHOD_READ,
        Permission.PAYMENT_READ,
        Permission.PAYMENT_CREATE,
        Permission.PAYMENT_CONFIRM,
        Permission.PAYMENT_FAIL,
    }
)

REFUND_MANAGE = frozenset(
    {
        Permission.REFUND_READ,
        Permission.REFUND_CREATE,
        Permission.REFUND_CONFIRM,
        Permission.REFUND_CANCEL,
    }
)

CONVERSATION_MANAGE = frozenset(
    {
        Permission.CONVERSATION_READ,
        Permission.CONVERSATION_HANDOFF,
        Permission.CONVERSATION_ASSIGN,
        Permission.CONVERSATION_RESUME,
        Permission.CONVERSATION_RESET,
    }
)

REPORT_READ = frozenset(
    {
        Permission.REPORT_SALES,
        Permission.REPORT_ORDERS,
        Permission.REPORT_CUSTOMERS,
        Permission.REPORT_PAYMENTS,
    }
)

USER_MANAGE = frozenset(
    {
        Permission.USER_READ,
        Permission.USER_CREATE,
        Permission.USER_UPDATE,
        Permission.USER_DEACTIVATE,
        Permission.USER_ASSIGN_ROLE,
    }
)

ADMIN_PERMISSIONS = (
    CATALOG_MANAGE
    | CUSTOMER_MANAGE
    | CART_MANAGE
    | ORDER_MANAGE
    | PAYMENT_MANAGE
    | CONVERSATION_MANAGE
    | REPORT_READ
    | frozenset(
        {
            Permission.RESTAURANT_READ,
            Permission.USER_READ,
            Permission.REFUND_READ,
            Permission.NOTIFICATION_READ,
            Permission.NOTIFICATION_RETRY,
        }
    )
)

OWNER_PERMISSIONS = (
    ADMIN_PERMISSIONS
    | USER_MANAGE
    | REFUND_MANAGE
    | frozenset(
        {
            Permission.RESTAURANT_UPDATE,
            Permission.PAYMENT_METHOD_MANAGE,
            Permission.AUDIT_READ,
        }
    )
)

CASHIER_PERMISSIONS = (
    CATALOG_READ
    | CUSTOMER_MANAGE
    | CART_MANAGE
    | PAYMENT_MANAGE
    | frozenset(
        {
            Permission.ORDER_READ,
            Permission.ORDER_CREATE,
            Permission.ORDER_ACCEPT,
            Permission.CONVERSATION_READ,
            Permission.CONVERSATION_HANDOFF,
            Permission.CONVERSATION_RESUME,
        }
    )
)

KITCHEN_PERMISSIONS = CATALOG_READ | frozenset(
    {
        Permission.PRODUCT_AVAILABILITY,
        Permission.ORDER_READ,
        Permission.ORDER_PREPARE,
        Permission.ORDER_READY,
    }
)

DISPATCHER_PERMISSIONS = frozenset(
    {
        Permission.ORDER_READ,
        Permission.ORDER_DISPATCH,
        Permission.ORDER_DELIVER,
    }
)


ROLE_PERMISSIONS: Mapping[UserRole, frozenset[Permission]] = MappingProxyType(
    {
        UserRole.SUPERADMIN: frozenset(Permission),
        UserRole.OWNER: OWNER_PERMISSIONS,
        UserRole.ADMIN: ADMIN_PERMISSIONS,
        UserRole.CASHIER: CASHIER_PERMISSIONS,
        UserRole.KITCHEN: KITCHEN_PERMISSIONS,
        UserRole.DISPATCHER: DISPATCHER_PERMISSIONS,
    }
)


class PermissionPolicy:
    """Politica centralizada de autorizacion RBAC."""

    def get_permissions(
        self,
        role: UserRole,
    ) -> frozenset[Permission]:
        if not isinstance(role, UserRole):
            return frozenset()

        return ROLE_PERMISSIONS.get(
            role,
            frozenset(),
        )

    def has_permission(
        self,
        role: UserRole,
        permission: Permission,
    ) -> bool:
        if not isinstance(permission, Permission):
            return False

        return permission in self.get_permissions(role)

    def has_all_permissions(
        self,
        role: UserRole,
        *permissions: Permission,
    ) -> bool:
        return bool(permissions) and all(
            self.has_permission(role, permission) for permission in permissions
        )

    def has_any_permission(
        self,
        role: UserRole,
        *permissions: Permission,
    ) -> bool:
        return any(self.has_permission(role, permission) for permission in permissions)

    def require_permission(
        self,
        role: UserRole,
        permission: Permission,
    ) -> None:
        if not self.has_permission(role, permission):
            raise AuthorizationError("No tiene permisos para esta operacion.")

    def require_all_permissions(
        self,
        role: UserRole,
        *permissions: Permission,
    ) -> None:
        if not self.has_all_permissions(role, *permissions):
            raise AuthorizationError("No tiene todos los permisos requeridos.")

    def require_any_permission(
        self,
        role: UserRole,
        *permissions: Permission,
    ) -> None:
        if not self.has_any_permission(role, *permissions):
            raise AuthorizationError("No tiene ninguno de los permisos requeridos.")

    def require_restaurant_access(
        self,
        user_restaurant_id: UUID,
        resource_restaurant_id: UUID,
    ) -> None:
        if (
            not isinstance(user_restaurant_id, UUID)
            or not isinstance(resource_restaurant_id, UUID)
            or user_restaurant_id != resource_restaurant_id
        ):
            raise AuthorizationError("No tiene acceso al recurso solicitado.")

    def require_role_assignment(
        self,
        actor_role: UserRole,
        target_role: UserRole,
    ) -> None:
        self.require_permission(
            actor_role,
            Permission.USER_ASSIGN_ROLE,
        )

        if not isinstance(target_role, UserRole):
            raise AuthorizationError("Rol de usuario no autorizado.")

        if target_role == UserRole.SUPERADMIN:
            raise AuthorizationError(
                "El rol tecnico no puede asignarse por esta operacion."
            )

        if actor_role == UserRole.SUPERADMIN:
            return

        if actor_role == UserRole.OWNER and target_role in {
            UserRole.ADMIN,
            UserRole.CASHIER,
            UserRole.KITCHEN,
            UserRole.DISPATCHER,
        }:
            return

        raise AuthorizationError("No tiene permisos para asignar este rol.")

    def require_user_management(
        self,
        actor_role: UserRole,
        target_role: UserRole,
        permission: Permission,
    ) -> None:
        if permission not in {
            Permission.USER_UPDATE,
            Permission.USER_DEACTIVATE,
            Permission.USER_ASSIGN_ROLE,
        }:
            raise AuthorizationError("Operacion de usuario no autorizada.")

        self.require_permission(actor_role, permission)
        self.require_role_assignment(actor_role, target_role)
