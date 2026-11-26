import httpx

from app.core.config import Settings
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.integrations.n8n_client import N8NClient
from app.integrations.whatsapp_client import WhatsAppClient
from app.integrations.whatsapp_gateway import WhatsAppGateway
from app.workers.event_worker import EventWorker
from app.workers.factory import WorkerFactory
from app.workers.outbox_worker import OutboxWorker


class WorkerRuntimeFactory:
    """Configuracion de workers segun el entorno."""

    def __init__(
        self,
        settings: Settings,
        client: httpx.Client,
    ) -> None:
        self._settings = settings
        self._client = client

    def create_event_worker(
        self,
        uow: UnitOfWork,
        worker_id: str,
    ) -> EventWorker:
        handler = (
            N8NClient(
                self._settings,
                self._client,
            )
            if self._settings.n8n_enabled
            else None
        )

        return WorkerFactory.create_event_worker(
            uow,
            worker_id,
            message_handler=handler,
        )

    def create_outbox_worker(
        self,
        uow: UnitOfWork,
    ) -> OutboxWorker:
        if not self._settings.whatsapp_enabled:
            raise RuntimeError("WhatsApp debe habilitarse antes de iniciar el outbox.")

        client = WhatsAppClient(
            self._settings,
            self._client,
        )

        return OutboxWorker(
            uow,
            WhatsAppGateway(client),
        )
