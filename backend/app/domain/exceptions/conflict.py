from typing import Any

from app.domain.exceptions.business import BusinessError


class ConflictError(BusinessError):
    """Conflicto con el estado actual de un recurso."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "CONFLICT_ERROR",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code=code,
            details=details,
        )


class InvalidStateTransitionError(ConflictError):
    """Transicion de estado no permitida."""

    def __init__(
        self,
        current_state: str,
        target_state: str,
    ) -> None:
        super().__init__(
            message="La transicion de estado no esta permitida.",
            code="INVALID_STATE_TRANSITION",
            details={
                "current_state": current_state,
                "target_state": target_state,
            },
        )


class DuplicateResourceError(ConflictError):
    """Recurso duplicado."""

    def __init__(self, resource: str) -> None:
        super().__init__(
            message=f"{resource} ya existe.",
            code="DUPLICATE_RESOURCE",
            details={"resource": resource},
        )
