from fastapi import APIRouter, Response

from app.api.security_dependencies import PermissionPolicyDep
from app.api.service_dependencies import AuthServiceDep
from app.api.staff_dependencies import CurrentUserDep
from app.schemas.auth import (
    CurrentUserResponse,
    LoginRequest,
    TokenResponse,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Iniciar sesion",
)
def login(
    payload: LoginRequest,
    response: Response,
    service: AuthServiceDep,
) -> TokenResponse:
    result = service.login(
        restaurant_id=payload.restaurant_id,
        email=str(payload.email),
        password=payload.password.get_secret_value(),
    )

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    return TokenResponse.model_validate(result)


@router.get(
    "/me",
    response_model=CurrentUserResponse,
    summary="Consultar usuario autenticado",
)
def get_me(
    user: CurrentUserDep,
    policy: PermissionPolicyDep,
    response: Response,
) -> CurrentUserResponse:
    response.headers["Cache-Control"] = "no-store"

    return CurrentUserResponse(
        id=user.id,
        restaurant_id=user.restaurant_id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        active=user.active,
        whatsapp_authorized=user.whatsapp_authorized,
        permissions=sorted(
            policy.get_permissions(user.role),
            key=lambda permission: permission.value,
        ),
    )
