"""add estimated cost (FR-49)

Revision ID: 8d96e2845202
Revises: c24fd80a1686
Create Date: 2026-12-28 03:46:50.919780

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8d96e2845202"
down_revision: str | Sequence[str] | None = "c24fd80a1686"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the hourly rate setting and each reservation's estimated cost."""
    with op.batch_alter_table("reservations", schema=None) as batch_op:
        batch_op.add_column(sa.Column("estimated_cost_cents", sa.Integer(), server_default="0", nullable=False))

    # The existing settings row gets the default rate of 200 ($2.00 per hour).
    with op.batch_alter_table("settings", schema=None) as batch_op:
        batch_op.add_column(sa.Column("hourly_rate_cents", sa.Integer(), server_default="200", nullable=False))
        batch_op.create_check_constraint("ck_settings_hourly_rate", "hourly_rate_cents BETWEEN 0 AND 5000")


def downgrade() -> None:
    with op.batch_alter_table("settings", schema=None) as batch_op:
        batch_op.drop_constraint("ck_settings_hourly_rate", type_="check")
        batch_op.drop_column("hourly_rate_cents")

    with op.batch_alter_table("reservations", schema=None) as batch_op:
        batch_op.drop_column("estimated_cost_cents")
