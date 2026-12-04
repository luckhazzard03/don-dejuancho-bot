"""Preserve original payment method configuration."""

import sqlalchemy as sa
from alembic import op

revision = "0002_payment_method_snapshot"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "payment_methods",
        sa.Column("account_number", sa.String(100), nullable=True),
    )
    op.add_column(
        "payment_methods",
        sa.Column("payment_key", sa.String(150), nullable=True),
    )
    op.add_column(
        "payment_methods",
        sa.Column("qr_reference", sa.Text(), nullable=True),
    )
    op.add_column(
        "payments",
        sa.Column(
            "payment_method_snapshot",
            sa.JSON(none_as_null=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("payment_methods", "qr_reference")
    op.drop_column("payment_methods", "payment_key")
    op.drop_column("payment_methods", "account_number")
    op.drop_column(
        "payments",
        "payment_method_snapshot",
    )
