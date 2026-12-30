"""bind each dedicated case API database to one organization"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261230_01"
down_revision: str | None = "20260909_01"
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None


def upgrade() -> None:
    op.create_table(
        "case_api_organization",
        sa.Column("singleton_id", sa.String(length=1), nullable=False),
        sa.Column("organization_id", sa.Text(), nullable=False),
        sa.Column(
            "analyst_allowlist",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("provisioned_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("singleton_id = '1'", name="case_api_organization_singleton_check"),
        sa.PrimaryKeyConstraint("singleton_id"),
        sa.UniqueConstraint("organization_id"),
    )


def downgrade() -> None:
    op.drop_table("case_api_organization")
