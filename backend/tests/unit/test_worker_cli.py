import signal
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from app.workers.cli import (
    RestaurantResolver,
    WorkerApplication,
    build_parser,
)


@pytest.fixture
def settings():
    config = MagicMock()
    config.whatsapp_enabled = False
    config.business_slug = "don-dejuancho"
    return config


@pytest.fixture
def uow():
    result = MagicMock()
    result.restaurants.get_by_slug.return_value.id = uuid4()
    return result


@pytest.mark.parametrize("mode", ["events", "outbox"])
def test_valid_cli_mode(mode):
    assert build_parser().parse_args([mode]).mode == mode


def test_invalid_cli_mode():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["invalid"])


def test_resolve_restaurant(uow):
    restaurant = uow.restaurants.get_by_slug.return_value

    result = RestaurantResolver(uow).resolve("don-dejuancho")

    assert result == restaurant.id

    uow.restaurants.get_by_slug.assert_called_once_with("don-dejuancho")

    restaurant.ensure_active.assert_called_once()


def test_missing_restaurant(uow):
    uow.restaurants.get_by_slug.return_value = None

    with pytest.raises(RuntimeError):
        RestaurantResolver(uow).resolve("don-dejuancho")


def test_disabled_outbox(settings):
    with patch("app.workers.cli.DatabaseManager") as manager:
        result = WorkerApplication(settings).run("outbox")

        assert result == 2
        manager.assert_not_called()


def test_invalid_application_mode(settings):
    with pytest.raises(ValueError):
        WorkerApplication(settings).run("invalid")


def test_stop_signal(settings):
    application = WorkerApplication(settings)

    application.request_stop(
        signal.SIGTERM,
        None,
    )

    assert application._stop.is_set()


def test_event_execution(settings):
    application = WorkerApplication(settings)

    with (
        patch("app.workers.cli.DatabaseManager") as manager,
        patch("app.workers.cli.RestaurantResolver") as resolver,
        patch("app.workers.cli.WorkerRuntimeFactory") as factory,
        patch("app.workers.cli.WorkerRunner") as runner,
    ):
        resolver.return_value.resolve.return_value = uuid4()

        assert application.run("events") == 0

        factory.return_value.create_event_worker.assert_called_once()
        runner.return_value.run.assert_called_once()
        manager.return_value.dispose.assert_called_once()


def test_outbox_execution(settings):
    settings.whatsapp_enabled = True

    application = WorkerApplication(settings)

    with (
        patch("app.workers.cli.DatabaseManager") as manager,
        patch("app.workers.cli.RestaurantResolver") as resolver,
        patch("app.workers.cli.WorkerRuntimeFactory") as factory,
        patch("app.workers.cli.WorkerRunner") as runner,
    ):
        resolver.return_value.resolve.return_value = uuid4()

        assert application.run("outbox") == 0

        factory.return_value.create_outbox_worker.assert_called_once()
        runner.return_value.run.assert_called_once()
        manager.return_value.dispose.assert_called_once()


def test_cleanup_after_failure(settings):
    application = WorkerApplication(settings)

    with (
        patch("app.workers.cli.DatabaseManager") as manager,
        patch("app.workers.cli.RestaurantResolver") as resolver,
    ):
        resolver.return_value.resolve.side_effect = RuntimeError("Startup failed")

        with pytest.raises(RuntimeError):
            application.run("events")

        manager.return_value.dispose.assert_called_once()
