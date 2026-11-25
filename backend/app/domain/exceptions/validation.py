from typing import Any

from app.domain.exceptions.business import BusinessError


class ValidationError(BusinessError):
    """Incumplimiento de una regla de validacion."""

    def __init__(
        self,
        message: str,
        *,
        field: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        error_details = dict(details or {})

        if field is not None:
            error_details["field"] = field

        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            details=error_details,
        )
