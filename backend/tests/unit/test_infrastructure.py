from pathlib import Path

import yaml
from alembic.config import Config
from alembic.script import ScriptDirectory

import app.models  # noqa: F401
from app.db.base import Base
from app.models.restaurant import Restaurant
from app.models.role import Role
from app.models.user import User

BACKEND = Path(__file__).resolve().parents[2]
ROOT = BACKEND.parent


def load_compose():
    return yaml.safe_load((ROOT / "docker-compose.yml").read_text())


def test_metadata_tables():
    assert len(Base.metadata.tables) == 24


def test_initial_migration():
    config = Config(str(BACKEND / "alembic.ini"))
    scripts = ScriptDirectory.from_config(config)

    assert scripts.get_heads() == ["0002_payment_method_snapshot"]

    initial = scripts.get_revision("0001_initial_schema")
    snapshot = scripts.get_revision("0002_payment_method_snapshot")

    assert initial.down_revision is None
    assert snapshot.down_revision == initial.revision


def test_generated_sql():
    path = ROOT / "database" / "migrations" / "0001_initial_schema.sql"

    sql = path.read_text()

    assert sql.count("CREATE TABLE ") == 25

    for table in Base.metadata.tables:
        assert f"CREATE TABLE {table} (" in sql


def test_active_fields():
    assert hasattr(Restaurant, "active")
    assert hasattr(Role, "active")
    assert hasattr(User, "active")


def test_compose_services():
    services = load_compose()["services"]

    assert set(services) == {
        "postgres",
        "migrate",
        "backend",
        "event-worker",
        "outbox-worker",
        "n8n",
    }


def test_shared_backend_image():
    services = load_compose()["services"]

    images = {
        services[name]["image"]
        for name in (
            "backend",
            "migrate",
            "event-worker",
            "outbox-worker",
        )
    }

    assert len(images) == 1


def test_backend_healthcheck():
    healthcheck = load_compose()["services"]["backend"]["healthcheck"]

    command = " ".join(healthcheck["test"])

    assert "/api/v1/health" in command
    assert "/openapi.json" not in command


def test_persistent_volumes():
    volumes = load_compose()["volumes"]

    assert "postgres_data" in volumes
    assert "n8n_data" in volumes


def test_migration_dependency():
    services = load_compose()["services"]

    assert (
        services["backend"]["depends_on"]["migrate"]["condition"]
        == "service_completed_successfully"
    )


def test_database_not_public():
    services = load_compose()["services"]

    assert "ports" not in services["postgres"]


def test_docker_non_root_user():
    source = (BACKEND / "Dockerfile").read_text()

    assert "USER juancho" in source


def test_docker_excludes_secrets():
    source = (BACKEND / ".dockerignore").read_text()

    assert ".env" in source.splitlines()
    assert "secrets" in source.splitlines()
    assert "credentials" in source.splitlines()
