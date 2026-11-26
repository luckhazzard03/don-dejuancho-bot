from unittest.mock import MagicMock, patch

import pytest

from app.integrations.n8n_client import N8NClient
from app.workers.runtime_factory import WorkerRuntimeFactory


@pytest.fixture
def settings():
    config = MagicMock()
    config.n8n_enabled = False
    config.whatsapp_enabled = False
    return config


@pytest.fixture
def factory(settings):
    return WorkerRuntimeFactory(
        settings,
        MagicMock(),
    )


def test_local_event_worker(factory):
    with patch("app.workers.runtime_factory.WorkerFactory") as worker_factory:
        uow = MagicMock()

        factory.create_event_worker(uow, "worker-1")

        worker_factory.create_event_worker.assert_called_once_with(
            uow,
            "worker-1",
            message_handler=None,
        )


def test_n8n_event_worker(factory, settings):
    settings.n8n_enabled = True

    with patch("app.workers.runtime_factory.WorkerFactory") as worker_factory:
        factory.create_event_worker(
            MagicMock(),
            "worker-1",
        )

        handler = worker_factory.create_event_worker.call_args.kwargs["message_handler"]

        assert isinstance(handler, N8NClient)


def test_disabled_outbox(factory):
    with pytest.raises(RuntimeError):
        factory.create_outbox_worker(MagicMock())


def test_enabled_outbox(factory, settings):
    settings.whatsapp_enabled = True

    with patch("app.workers.runtime_factory.OutboxWorker") as worker:
        factory.create_outbox_worker(MagicMock())

        worker.assert_called_once()
