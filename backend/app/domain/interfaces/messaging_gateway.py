from abc import ABC, abstractmethod
from typing import Any

from app.domain.value_objects import PhoneNumber


class MessagingGateway(ABC):
    """Contrato de comunicacion con proveedores externos."""

    @abstractmethod
    def send_message(
        self,
        recipient: PhoneNumber,
        payload: dict[str, Any],
    ) -> str:
        """Envia un mensaje y retorna el ID del proveedor."""
