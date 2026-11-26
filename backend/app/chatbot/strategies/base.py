from abc import ABC, abstractmethod

from app.chatbot.context import IncomingMessage
from app.chatbot.responses import ChatbotResponse
from app.domain.entities.conversation import ConversationSession


class ConversationStrategy(ABC):
    @abstractmethod
    def process(
        self,
        message: IncomingMessage,
        conversation: ConversationSession,
    ) -> ChatbotResponse:
        """Procesa un mensaje de una conversacion."""
