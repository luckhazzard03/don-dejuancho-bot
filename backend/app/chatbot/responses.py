from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from app.chatbot.builders.list_builder import ListBuilder
from app.chatbot.builders.text_builder import TextBuilder
from app.domain.enums.conversation_state import ConversationState


@dataclass(frozen=True, slots=True)
class ChatbotResponse:
    conversation_id: UUID
    state: ConversationState
    messages: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    requires_human: bool = False


class ResponseFactory:
    """Respuestas reutilizables del chatbot."""

    @staticmethod
    def main_menu() -> dict[str, Any]:
        return ListBuilder.build(
            body=("Bienvenido a Comidas Rapidas Don Dejuancho. Que deseas hacer hoy?"),
            button="Ver opciones",
            section="Menu principal",
            rows=[
                ("menu", "Ver menu", "Consulta nuestros productos"),
                ("cart", "Mi carrito", "Revisa tu pedido actual"),
                ("orders", "Mis pedidos", "Consulta tus pedidos"),
                ("support", "Hablar con asesor", "Atencion personalizada"),
            ],
        )

    @staticmethod
    def unavailable() -> dict[str, Any]:
        return TextBuilder.build("Esta opcion aun no esta habilitada.")

    @staticmethod
    def human_support() -> dict[str, Any]:
        return TextBuilder.build("Tu conversacion fue transferida a atencion humana.")
