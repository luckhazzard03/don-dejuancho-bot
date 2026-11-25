from app.domain.exceptions.business import BusinessError


class NotFoundError(BusinessError):
    """Recurso inexistente."""

    def __init__(
        self,
        resource: str,
        identifier: str,
    ) -> None:
        super().__init__(
            message=f"{resource} no encontrado.",
            code="RESOURCE_NOT_FOUND",
            details={
                "resource": resource,
                "identifier": identifier,
            },
        )
