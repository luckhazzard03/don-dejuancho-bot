from app.domain.exceptions.business import BusinessError


class AuthenticationError(BusinessError):
    """Identidad no autenticada."""

    def __init__(
        self,
        message: str = "Autenticacion requerida.",
    ) -> None:
        super().__init__(
            message=message,
            code="AUTHENTICATION_ERROR",
        )


class AuthorizationError(BusinessError):
    """Operacion no autorizada."""

    def __init__(
        self,
        message: str = "No tiene permisos para esta operacion.",
    ) -> None:
        super().__init__(
            message=message,
            code="AUTHORIZATION_ERROR",
        )
