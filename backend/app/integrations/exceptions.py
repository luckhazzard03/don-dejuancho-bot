class IntegrationError(Exception):
    """Error de comunicacion con servicios externos."""


class IntegrationDisabledError(IntegrationError):
    """Integracion deshabilitada."""


class ProviderRejectedError(IntegrationError):
    """El proveedor rechazo la solicitud."""


class ProviderUnavailableError(IntegrationError):
    """El proveedor no se encuentra disponible."""


class DeliveryUncertainError(IntegrationError):
    """No es posible confirmar si el mensaje fue enviado."""
