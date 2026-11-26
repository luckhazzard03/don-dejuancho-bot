from pathlib import Path

from alembic.autogenerate import render_python_code
from alembic.migration import MigrationContext
from alembic.operations import ops
from sqlalchemy.dialects import postgresql

import app.models  # noqa: F401
from app.db.base import Base


class InitialMigrationGenerator:
    """Genera la migracion inicial desde los modelos."""

    def generate(self) -> Path:
        directory = Path("migrations/versions")
        directory.mkdir(parents=True, exist_ok=True)

        if list(directory.glob("*.py")):
            raise RuntimeError("Ya existen migraciones. No se sobrescribiran.")

        tables = list(Base.metadata.sorted_tables)

        if len(tables) != 24:
            raise RuntimeError(f"Se esperaban 24 tablas, se encontraron {len(tables)}.")

        upgrade_operations = []

        for table in tables:
            upgrade_operations.append(ops.CreateTableOp.from_table(table))

            for index in sorted(
                table.indexes,
                key=lambda item: item.name or "",
            ):
                upgrade_operations.append(ops.CreateIndexOp.from_index(index))

        upgrade = ops.UpgradeOps(
            ops=upgrade_operations,
        )

        downgrade = upgrade.reverse()

        context = MigrationContext.configure(
            dialect=postgresql.dialect(),
        )

        upgrade_code = render_python_code(
            upgrade,
            migration_context=context,
        )

        downgrade_code = render_python_code(
            downgrade,
            migration_context=context,
        )

        content = (
            '"""Initial PostgreSQL schema."""\n\n'
            "from alembic import op\n"
            "import sqlalchemy as sa\n"
            "from sqlalchemy.dialects import postgresql\n\n"
            'revision = "0001_initial_schema"\n'
            "down_revision = None\n"
            "branch_labels = None\n"
            "depends_on = None\n\n\n"
            "def upgrade() -> None:\n"
            f"{upgrade_code}\n\n\n"
            "def downgrade() -> None:\n"
            f"{downgrade_code}\n"
        )

        path = directory / "0001_initial_schema.py"

        compile(content, str(path), "exec")
        path.write_text(content)

        print(f"Tables: {len(tables)}")
        print(f"Migration: {path}")

        return path


if __name__ == "__main__":
    InitialMigrationGenerator().generate()
