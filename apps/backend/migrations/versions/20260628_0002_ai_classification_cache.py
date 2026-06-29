"""add ai merchant classification cache

Revision ID: 20260628_0002
Revises: 20260623_0001
Create Date: 2026-06-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260628_0002"
down_revision: str | None = "20260623_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_merchant_classifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("normalized_merchant", sa.String(length=180), nullable=False),
        sa.Column("merchant", sa.String(length=180), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=False),
        sa.Column("subcategory", sa.String(length=120), nullable=True),
        sa.Column("confidence", sa.Numeric(precision=5, scale=4, asdecimal=True), nullable=False),
        sa.Column("ai_provider", sa.String(length=40), nullable=False),
        sa.Column("ai_model", sa.String(length=80), nullable=False),
        sa.Column("ai_version", sa.String(length=80), nullable=False),
        sa.Column("prompt_version", sa.String(length=80), nullable=False),
        sa.Column("raw_response", sa.Text(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_merchant_classifications")),
        sa.UniqueConstraint(
            "normalized_merchant",
            name="uq_ai_merchant_classifications_normalized_merchant",
        ),
    )
    op.create_index(
        "ix_ai_merchant_classifications_category",
        "ai_merchant_classifications",
        ["category"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ai_merchant_classifications_category",
        table_name="ai_merchant_classifications",
    )
    op.drop_table("ai_merchant_classifications")
