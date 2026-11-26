from app.chatbot.context import IncomingMessage
from app.chatbot.responses import ChatbotResponse
from app.chatbot.strategies.base import ConversationStrategy
from app.domain.exceptions import AuthorizationError
from app.services.conversation_service import ConversationService


class ChatbotEngine:
    """Punto de entrada del procesamiento conversacional."""

    def __init__(
        self,
        conversations: ConversationService,
        strategy: ConversationStrategy,
    ) -> None:
        self._conversations = conversations
        self._strategy = strategy

    def process(
        self,
        message: IncomingMessage,
    ) -> ChatbotResponse:
        conversation = self._conversations.register_customer_message(
            message.restaurant_id,
            message.sender,
        )

        if (
            conversation.restaurant_id != message.restaurant_id
            or conversation.phone != message.sender
        ):
            raise AuthorizationError("Conversacion no autorizada.")

        return self._strategy.process(
            message,
            conversation,
        )
