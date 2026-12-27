"""Add fallback reasons and score-weight snapshots.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-27

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "candidates",
        sa.Column("fallback_reason", sa.String(50), nullable=False, server_default=""),
    )
    op.add_column(
        "analyses",
        sa.Column("fallback_reason", sa.String(50), nullable=False, server_default=""),
    )
    op.add_column(
        "analyses",
        sa.Column(
            "score_weights", sa.JSON(), nullable=False, server_default=sa.text("'{}'")
        ),
    )


def downgrade() -> None:
    op.drop_column("analyses", "score_weights")
    op.drop_column("analyses", "fallback_reason")
    op.drop_column("candidates", "fallback_reason")
