"""Introduce SaaS tenants and restaurant ownership."""

import sqlalchemy as sa
from alembic import op

revision = "0003_saas_tenants"
down_revision = "0002_payment_method_snapshot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tenants",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False),
        sa.Column("nit", sa.String(30), nullable=True),
        sa.Column("email", sa.String(150), nullable=True),
        sa.Column("phone", sa.String(20), nullable=True),
        sa.Column(
            "active",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_tenants"),
        ),
        sa.UniqueConstraint(
            "slug",
            name=op.f("uq_tenants_slug"),
        ),
    )

    op.add_column(
        "restaurants",
        sa.Column(
            "tenant_id",
            sa.Uuid(as_uuid=True),
            nullable=True,
        ),
    )

    op.create_index(
        op.f("ix_restaurants_tenant_id"),
        "restaurants",
        ["tenant_id"],
        unique=False,
    )

    op.create_foreign_key(
        op.f("fk_restaurants_tenant_id_tenants"),
        "restaurants",
        "tenants",
        ["tenant_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    # Preserve existing restaurants and their identifiers.
    op.execute(
        sa.text(
            """
            INSERT INTO tenants (
                id,
                name,
                slug,
                nit,
                email,
                phone,
                active,
                created_at,
                updated_at
            )
            SELECT
                id,
                name,
                slug,
                nit,
                email,
                phone,
                active,
                created_at,
                updated_at
            FROM restaurants
            """
        )
    )

    op.execute(
        sa.text(
            """
            UPDATE restaurants
            SET tenant_id = id
            WHERE tenant_id IS NULL
            """
        )
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_restaurants_tenant_id_tenants"),
        "restaurants",
        type_="foreignkey",
    )

    op.drop_index(
        op.f("ix_restaurants_tenant_id"),
        table_name="restaurants",
    )

    op.drop_column("restaurants", "tenant_id")
    op.drop_table("tenants")
