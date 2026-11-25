from uuid import uuid4

import pytest

from app.core.order_permissions import OrderPermissionPolicy
from app.core.permissions import (
    ROLE_PERMISSIONS,
    PermissionPolicy,
)
from app.domain.enums.order_status import OrderStatus
from app.domain.enums.permission import Permission
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import AuthorizationError


@pytest.fixture
def policy():
    return PermissionPolicy()


@pytest.fixture
def order_policy(policy):
    return OrderPermissionPolicy(policy)


def test_all_roles_are_configured():
    assert set(ROLE_PERMISSIONS) == set(UserRole)


def test_superadmin_has_all_permissions(policy):
    assert policy.get_permissions(UserRole.SUPERADMIN) == frozenset(Permission)


def test_owner_can_manage_users(policy):
    assert policy.has_permission(
        UserRole.OWNER,
        Permission.USER_CREATE,
    )


def test_owner_can_authorize_refunds(policy):
    assert policy.has_permission(
        UserRole.OWNER,
        Permission.REFUND_CREATE,
    )


def test_owner_can_confirm_refunds(policy):
    assert policy.has_permission(
        UserRole.OWNER,
        Permission.REFUND_CONFIRM,
    )


def test_owner_cannot_manage_system(policy):
    assert not policy.has_permission(
        UserRole.OWNER,
        Permission.SYSTEM_MANAGE,
    )


def test_admin_can_manage_catalog(policy):
    assert policy.has_permission(
        UserRole.ADMIN,
        Permission.PRODUCT_CREATE,
    )


def test_admin_can_confirm_payments(policy):
    assert policy.has_permission(
        UserRole.ADMIN,
        Permission.PAYMENT_CONFIRM,
    )


def test_admin_cannot_assign_roles(policy):
    assert not policy.has_permission(
        UserRole.ADMIN,
        Permission.USER_ASSIGN_ROLE,
    )


def test_admin_cannot_create_refunds(policy):
    assert not policy.has_permission(
        UserRole.ADMIN,
        Permission.REFUND_CREATE,
    )


def test_cashier_can_create_orders(policy):
    assert policy.has_permission(
        UserRole.CASHIER,
        Permission.ORDER_CREATE,
    )


def test_cashier_can_confirm_payments(policy):
    assert policy.has_permission(
        UserRole.CASHIER,
        Permission.PAYMENT_CONFIRM,
    )


def test_cashier_cannot_modify_prices(policy):
    assert not policy.has_permission(
        UserRole.CASHIER,
        Permission.PRODUCT_UPDATE,
    )


def test_cashier_cannot_refund(policy):
    assert not policy.has_permission(
        UserRole.CASHIER,
        Permission.REFUND_CONFIRM,
    )


def test_cashier_cannot_access_financial_reports(policy):
    assert not policy.has_permission(
        UserRole.CASHIER,
        Permission.REPORT_PAYMENTS,
    )


def test_kitchen_can_prepare_orders(policy):
    assert policy.has_permission(
        UserRole.KITCHEN,
        Permission.ORDER_PREPARE,
    )


def test_kitchen_can_mark_orders_ready(policy):
    assert policy.has_permission(
        UserRole.KITCHEN,
        Permission.ORDER_READY,
    )


def test_kitchen_can_change_availability(policy):
    assert policy.has_permission(
        UserRole.KITCHEN,
        Permission.PRODUCT_AVAILABILITY,
    )


def test_kitchen_cannot_confirm_payments(policy):
    assert not policy.has_permission(
        UserRole.KITCHEN,
        Permission.PAYMENT_CONFIRM,
    )


def test_kitchen_cannot_access_customers(policy):
    assert not policy.has_permission(
        UserRole.KITCHEN,
        Permission.CUSTOMER_READ,
    )


def test_dispatcher_can_dispatch(policy):
    assert policy.has_permission(
        UserRole.DISPATCHER,
        Permission.ORDER_DISPATCH,
    )


def test_dispatcher_can_deliver(policy):
    assert policy.has_permission(
        UserRole.DISPATCHER,
        Permission.ORDER_DELIVER,
    )


def test_dispatcher_cannot_prepare(policy):
    assert not policy.has_permission(
        UserRole.DISPATCHER,
        Permission.ORDER_PREPARE,
    )


def test_dispatcher_cannot_confirm_payments(policy):
    assert not policy.has_permission(
        UserRole.DISPATCHER,
        Permission.PAYMENT_CONFIRM,
    )


def test_unknown_role_has_no_permissions(policy):
    assert policy.get_permissions("unknown") == frozenset()


def test_raw_role_string_is_rejected(policy):
    assert not policy.has_permission(
        "superadmin",
        Permission.SYSTEM_MANAGE,
    )


def test_raw_permission_string_is_rejected(policy):
    assert not policy.has_permission(
        UserRole.SUPERADMIN,
        "system:manage",
    )


def test_has_all_permissions(policy):
    assert policy.has_all_permissions(
        UserRole.CASHIER,
        Permission.ORDER_CREATE,
        Permission.PAYMENT_CONFIRM,
    )


def test_has_all_permissions_denied(policy):
    assert not policy.has_all_permissions(
        UserRole.CASHIER,
        Permission.ORDER_CREATE,
        Permission.USER_CREATE,
    )


def test_has_any_permission(policy):
    assert policy.has_any_permission(
        UserRole.KITCHEN,
        Permission.ORDER_PREPARE,
        Permission.PAYMENT_CONFIRM,
    )


def test_has_any_permission_denied(policy):
    assert not policy.has_any_permission(
        UserRole.KITCHEN,
        Permission.PAYMENT_CONFIRM,
        Permission.USER_CREATE,
    )


def test_empty_all_permissions_denied(policy):
    assert not policy.has_all_permissions(UserRole.SUPERADMIN)


def test_empty_any_permissions_denied(policy):
    assert not policy.has_any_permission(UserRole.SUPERADMIN)


def test_require_permission_success(policy):
    policy.require_permission(
        UserRole.CASHIER,
        Permission.ORDER_CREATE,
    )


def test_require_permission_denied(policy):
    with pytest.raises(AuthorizationError):
        policy.require_permission(
            UserRole.KITCHEN,
            Permission.PAYMENT_CONFIRM,
        )


def test_require_all_permissions_success(policy):
    policy.require_all_permissions(
        UserRole.CASHIER,
        Permission.ORDER_CREATE,
        Permission.PAYMENT_CONFIRM,
    )


def test_require_all_permissions_denied(policy):
    with pytest.raises(AuthorizationError):
        policy.require_all_permissions(
            UserRole.CASHIER,
            Permission.ORDER_CREATE,
            Permission.USER_CREATE,
        )


def test_require_any_permission_success(policy):
    policy.require_any_permission(
        UserRole.KITCHEN,
        Permission.ORDER_PREPARE,
        Permission.PAYMENT_CONFIRM,
    )


def test_require_any_permission_denied(policy):
    with pytest.raises(AuthorizationError):
        policy.require_any_permission(
            UserRole.KITCHEN,
            Permission.USER_CREATE,
            Permission.PAYMENT_CONFIRM,
        )


def test_restaurant_access_allowed(policy):
    restaurant_id = uuid4()

    policy.require_restaurant_access(
        restaurant_id,
        restaurant_id,
    )


def test_restaurant_access_denied(policy):
    with pytest.raises(AuthorizationError):
        policy.require_restaurant_access(
            uuid4(),
            uuid4(),
        )


def test_restaurant_invalid_identifier(policy):
    with pytest.raises(AuthorizationError):
        policy.require_restaurant_access(
            None,
            None,
        )


def test_role_permissions_mapping_immutable():
    with pytest.raises(TypeError):
        ROLE_PERMISSIONS[UserRole.KITCHEN] = frozenset()


def test_role_permissions_are_immutable(policy):
    permissions = policy.get_permissions(UserRole.CASHIER)

    assert isinstance(permissions, frozenset)


@pytest.mark.parametrize(
    "target_role",
    [
        UserRole.ADMIN,
        UserRole.CASHIER,
        UserRole.KITCHEN,
        UserRole.DISPATCHER,
    ],
)
def test_owner_can_assign_operational_roles(
    policy,
    target_role,
):
    policy.require_role_assignment(
        UserRole.OWNER,
        target_role,
    )


def test_owner_cannot_assign_superadmin(policy):
    with pytest.raises(AuthorizationError):
        policy.require_role_assignment(
            UserRole.OWNER,
            UserRole.SUPERADMIN,
        )


def test_owner_cannot_assign_owner(policy):
    with pytest.raises(AuthorizationError):
        policy.require_role_assignment(
            UserRole.OWNER,
            UserRole.OWNER,
        )


def test_admin_role_assignment_denied(policy):
    with pytest.raises(AuthorizationError):
        policy.require_role_assignment(
            UserRole.ADMIN,
            UserRole.CASHIER,
        )


def test_cashier_cannot_escalate_privileges(policy):
    with pytest.raises(AuthorizationError):
        policy.require_role_assignment(
            UserRole.CASHIER,
            UserRole.ADMIN,
        )


def test_superadmin_can_assign_owner(policy):
    policy.require_role_assignment(
        UserRole.SUPERADMIN,
        UserRole.OWNER,
    )


def test_superadmin_cannot_assign_superadmin(policy):
    with pytest.raises(AuthorizationError):
        policy.require_role_assignment(
            UserRole.SUPERADMIN,
            UserRole.SUPERADMIN,
        )


def test_owner_can_update_cashier(policy):
    policy.require_user_management(
        UserRole.OWNER,
        UserRole.CASHIER,
        Permission.USER_UPDATE,
    )


def test_owner_cannot_deactivate_superadmin(policy):
    with pytest.raises(AuthorizationError):
        policy.require_user_management(
            UserRole.OWNER,
            UserRole.SUPERADMIN,
            Permission.USER_DEACTIVATE,
        )


def test_owner_cannot_update_another_owner(policy):
    with pytest.raises(AuthorizationError):
        policy.require_user_management(
            UserRole.OWNER,
            UserRole.OWNER,
            Permission.USER_UPDATE,
        )


def test_cashier_can_accept_order(order_policy):
    order_policy.require_transition(
        UserRole.CASHIER,
        OrderStatus.ACCEPTED,
    )


def test_cashier_cannot_prepare_order(order_policy):
    with pytest.raises(AuthorizationError):
        order_policy.require_transition(
            UserRole.CASHIER,
            OrderStatus.PREPARING,
        )


def test_kitchen_can_prepare_order(order_policy):
    order_policy.require_transition(
        UserRole.KITCHEN,
        OrderStatus.PREPARING,
    )


def test_kitchen_can_mark_order_ready(order_policy):
    order_policy.require_transition(
        UserRole.KITCHEN,
        OrderStatus.READY,
    )


def test_kitchen_cannot_cancel_order(order_policy):
    with pytest.raises(AuthorizationError):
        order_policy.require_transition(
            UserRole.KITCHEN,
            OrderStatus.CANCELLED,
        )


def test_dispatcher_can_dispatch_order(order_policy):
    order_policy.require_transition(
        UserRole.DISPATCHER,
        OrderStatus.DISPATCHED,
    )


def test_dispatcher_can_deliver_order(order_policy):
    order_policy.require_transition(
        UserRole.DISPATCHER,
        OrderStatus.DELIVERED,
    )


def test_dispatcher_cannot_accept_order(order_policy):
    with pytest.raises(AuthorizationError):
        order_policy.require_transition(
            UserRole.DISPATCHER,
            OrderStatus.ACCEPTED,
        )


def test_admin_can_cancel_order(order_policy):
    order_policy.require_transition(
        UserRole.ADMIN,
        OrderStatus.CANCELLED,
    )


def test_pending_status_not_authorized(order_policy):
    with pytest.raises(AuthorizationError):
        order_policy.require_transition(
            UserRole.SUPERADMIN,
            OrderStatus.PENDING,
        )


def test_invalid_order_status(order_policy):
    with pytest.raises(AuthorizationError):
        order_policy.require_transition(
            UserRole.SUPERADMIN,
            "invalid",
        )
