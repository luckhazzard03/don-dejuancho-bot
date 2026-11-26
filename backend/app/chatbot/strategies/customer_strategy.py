from app.chatbot.context import IncomingMessage
from app.chatbot.responses import ChatbotResponse, ResponseFactory
from app.chatbot.strategies.base import ConversationStrategy
from app.domain.entities.conversation import ConversationSession
from app.domain.enums.conversation_state import ConversationState
from app.services.conversation_service import ConversationService


class CustomerStrategy(ConversationStrategy):
    def __init__(
        self,
        conversations: ConversationService,
    ) -> None:
        self._conversations = conversations

    def process(
        self,
        message: IncomingMessage,
        conversation: ConversationSession,
    ) -> ChatbotResponse:
        if conversation.requires_human:
            return ChatbotResponse(
                conversation_id=conversation.id,
                state=conversation.state,
                requires_human=True,
            )

        if not conversation.can_automate:
            return ChatbotResponse(
                conversation_id=conversation.id,
                state=conversation.state,
            )

        command = message.command

        if command in {"support", "asesor", "ayuda"}:
            conversation = self._conversations.request_human_support(
                message.restaurant_id,
                conversation.id,
                message.sender,
            )

            return ChatbotResponse(
                conversation_id=conversation.id,
                state=conversation.state,
                messages=(ResponseFactory.human_support(),),
                requires_human=True,
            )

        if command in {"inicio", "hola", "buenas", "principal"}:
            conversation = self._conversations.change_state(
                message.restaurant_id,
                conversation.id,
                ConversationState.MAIN_MENU,
            )

        if command in {"menu", "cart", "orders"}:
            messages = (
                ResponseFactory.unavailable(),
                ResponseFactory.main_menu(),
            )
        else:
            messages = (ResponseFactory.main_menu(),)

        return ChatbotResponse(
            conversation_id=conversation.id,
            state=conversation.state,
            messages=messages,
        )
