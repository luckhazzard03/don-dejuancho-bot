from app.chatbot.strategies.staff_strategy import StaffStrategy
from app.chatbot.transactional_engine import (
    TransactionalChatbotEngine,
)
from app.domain.interfaces.unit_of_work import UnitOfWork


class ChatbotFactory:
    """Construccion centralizada del motor conversacional."""

    @staticmethod
    def create(
        uow: UnitOfWork,
    ) -> TransactionalChatbotEngine:
        return TransactionalChatbotEngine(
            uow=uow,
            strategy=StaffStrategy(uow),
        )
