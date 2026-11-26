import argparse
import logging
import signal
from threading import Event
from uuid import UUID, uuid4

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import LoggingConfigurator
from app.db.session import DatabaseManager
from app.db.unit_of_work import SQLAlchemyUnitOfWork
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.workers.runner import WorkerRunner
from app.workers.runtime_factory import WorkerRuntimeFactory

logger = logging.getLogger(__name__)


class RestaurantResolver:
    """Identifica el restaurante configurado."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    def resolve(self, slug: str) -> UUID:
        with self._uow:
            restaurant = self._uow.restaurants.get_by_slug(slug)

            if restaurant is None:
                raise RuntimeError("Restaurante configurado no encontrado.")

            restaurant.ensure_active()

            return restaurant.id


class WorkerApplication:
    """Administra el ciclo de vida del proceso."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._stop = Event()

    def request_stop(
        self,
        signum: int,
        frame: object,
    ) -> None:
        self._stop.set()

    def run(self, mode: str) -> int:
        if mode not in {"events", "outbox"}:
            raise ValueError("Modo de worker invalido.")

        if mode == "outbox" and not self._settings.whatsapp_enabled:
            logger.warning("Outbox disabled: WhatsApp is not enabled.")
            return 2

        previous_int = signal.signal(
            signal.SIGINT,
            self.request_stop,
        )

        previous_term = signal.signal(
            signal.SIGTERM,
            self.request_stop,
        )

        try:
            return self._execute(mode)

        finally:
            signal.signal(signal.SIGINT, previous_int)
            signal.signal(signal.SIGTERM, previous_term)

    def _execute(self, mode: str) -> int:
        manager = DatabaseManager(self._settings)

        try:
            uow = SQLAlchemyUnitOfWork(
                manager.create_session,
            )

            restaurant_id = RestaurantResolver(uow).resolve(
                self._settings.business_slug,
            )

            with httpx.Client(
                follow_redirects=False,
                trust_env=False,
            ) as client:
                factory = WorkerRuntimeFactory(
                    self._settings,
                    client,
                )

                if mode == "events":
                    worker = factory.create_event_worker(
                        uow,
                        worker_id=f"events-{uuid4().hex}",
                    )
                else:
                    worker = factory.create_outbox_worker(uow)

                runner = WorkerRunner(
                    worker=worker,
                    restaurant_id=restaurant_id,
                    settings=self._settings,
                    stop_event=self._stop,
                )

                runner.run()

            return 0

        finally:
            manager.dispose()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Don Dejuancho workers",
    )

    parser.add_argument(
        "mode",
        choices=("events", "outbox"),
        help="Worker que se desea ejecutar.",
    )

    return parser


def main() -> int:
    args = build_parser().parse_args()

    settings = get_settings()

    LoggingConfigurator(settings).configure()

    return WorkerApplication(settings).run(args.mode)


if __name__ == "__main__":
    raise SystemExit(main())
