from app.chatbot.message_processor import MessageProcessor
from app.domain.entities.event import AutomationEvent
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.services.order_notification_service import (
    OrderNotificationService,
)
from app.services.payment_notification_service import (
    PaymentNotificationService,
)
from app.workers.event_worker import EventHandler, EventWorker


class WorkerFactory:
    """Construccion centralizada de workers."""

    @staticmethod
    def _response_recorded(event: AutomationEvent) -> None:
        """Evento de respuesta ya persistida en el outbox."""

    @staticmethod
    def create_event_worker(
        uow: UnitOfWork,
        worker_id: str,
        *,
        message_handler: EventHandler | None = None,
    ) -> EventWorker:
        messages = (
            message_handler if message_handler is not None else MessageProcessor(uow)
        )
        orders = OrderNotificationService(uow)
        payments = PaymentNotificationService(uow)

        return EventWorker(
            uow=uow,
            worker_id=worker_id,
            handlers={
                "message.received": messages,
                "chatbot.response.created": (WorkerFactory._response_recorded),
                "order.created": orders,
                "order.status_changed": orders,
                "payment.confirmed": payments,
                "payment.failed": payments,
                "refund.requested": payments,
                "refund.confirmed": payments,
            },
        )
