from typing import Annotated

from fastapi import Depends

from app.api.dependencies import UnitOfWorkDep
from app.api.security_dependencies import (
    PermissionPolicyDep,
    TokenClaimsDep,
)
from app.domain.entities.user import User
from app.domain.enums.permission import Permission
from app.domain.exceptions import AuthenticationError


def get_current_user(
    claims: TokenClaimsDep,
    uow: UnitOfWorkDep,
) -> User:
    """Valida la identidad vigente del empleado."""

    with uow:
        restaurant = uow.restaurants.get_by_id(claims.restaurant_id)

        user = uow.users.get_by_id(
            claims.restaurant_id,
            claims.user_id,
        )

        if (
            restaurant is None
            or not restaurant.active
            or user is None
            or not user.active
            or user.role != claims.role
            or user.restaurant_id != claims.restaurant_id
            or user.id != claims.user_id
        ):
            raise AuthenticationError("Credenciales de acceso invalidas.")

        return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


class RequireStaffPermissions:
    """Autorizacion RBAC con identidad vigente."""

    def __init__(
        self,
        *permissions: Permission,
        require_all: bool = True,
    ) -> None:
        if not permissions:
            raise ValueError("Debe especificar al menos un permiso.")

        if not all(isinstance(permission, Permission) for permission in permissions):
            raise ValueError("Permisos invalidos.")

        if not isinstance(require_all, bool):
            raise TypeError("Politica de permisos invalida.")

        self._permissions = permissions
        self._require_all = require_all

    def __call__(
        self,
        user: CurrentUserDep,
        policy: PermissionPolicyDep,
    ) -> User:
        if self._require_all:
            policy.require_all_permissions(
                user.role,
                *self._permissions,
            )
        else:
            policy.require_any_permission(
                user.role,
                *self._permissions,
            )

        return user
