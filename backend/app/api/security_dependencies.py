from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import (
    APIKeyHeader,
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

from app.core.authentication import (
    InternalAuthenticator,
    TokenClaims,
    TokenManager,
)
from app.core.permissions import PermissionPolicy
from app.core.security import (
    get_internal_authenticator,
    get_permission_policy,
    get_token_manager,
)
from app.domain.enums.permission import Permission
from app.domain.exceptions import AuthenticationError

bearer_scheme = HTTPBearer(
    scheme_name="StaffBearer",
    description="Token JWT de empleados autorizados.",
    auto_error=False,
)

internal_scheme = APIKeyHeader(
    name=InternalAuthenticator.HEADER_NAME,
    scheme_name="InternalServiceToken",
    description="Credencial exclusiva de servicios internos.",
    auto_error=False,
)


TokenManagerDep = Annotated[
    TokenManager,
    Depends(get_token_manager),
]

PermissionPolicyDep = Annotated[
    PermissionPolicy,
    Depends(get_permission_policy),
]

InternalAuthenticatorDep = Annotated[
    InternalAuthenticator,
    Depends(get_internal_authenticator),
]

BearerCredentialsDep = Annotated[
    HTTPAuthorizationCredentials | None,
    Depends(bearer_scheme),
]

InternalCredentialsDep = Annotated[
    str | None,
    Depends(internal_scheme),
]


def get_token_claims(
    request: Request,
    credentials: BearerCredentialsDep,
    token_manager: TokenManagerDep,
) -> TokenClaims:
    """Valida las credenciales JWT de la solicitud."""

    if (
        len(request.headers.getlist("authorization")) != 1
        or credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
        raise AuthenticationError("Credenciales de acceso invalidas.")

    return token_manager.decode_access_token(credentials.credentials)


TokenClaimsDep = Annotated[
    TokenClaims,
    Depends(get_token_claims),
]


def require_internal_auth(
    request: Request,
    token: InternalCredentialsDep,
    authenticator: InternalAuthenticatorDep,
) -> None:
    """Autentica solicitudes provenientes de servicios internos."""

    if len(request.headers.getlist(InternalAuthenticator.HEADER_NAME)) != 1:
        raise AuthenticationError("Credenciales internas invalidas.")

    authenticator.authenticate(token)


InternalAuthDep = Annotated[
    None,
    Depends(require_internal_auth),
]


class RequirePermissions:
    """Dependencia reutilizable para autorizacion RBAC."""

    def __init__(
        self,
        *permissions: Permission,
        require_all: bool = True,
    ) -> None:
        if not permissions:
            raise ValueError("Debe especificar al menos un permiso.")

        if not all(isinstance(permission, Permission) for permission in permissions):
            raise ValueError("Los permisos configurados son invalidos.")

        if not isinstance(require_all, bool):
            raise TypeError("La politica de permisos es invalida.")

        self._permissions = permissions
        self._require_all = require_all

    def __call__(
        self,
        claims: TokenClaimsDep,
        policy: PermissionPolicyDep,
    ) -> TokenClaims:
        if self._require_all:
            policy.require_all_permissions(
                claims.role,
                *self._permissions,
            )
        else:
            policy.require_any_permission(
                claims.role,
                *self._permissions,
            )

        return claims
