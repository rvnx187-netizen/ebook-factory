"""Add structured code examples and table blocks to chapters."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.types import JSON

revision = "0002_chapter_assets"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("chapters")}
    if "code_examples" not in columns:
        op.add_column(
            "chapters",
            sa.Column("code_examples", JSON(), nullable=False, server_default="[]"),
        )
    if "tables" not in columns:
        op.add_column(
            "chapters",
            sa.Column("tables", JSON(), nullable=False, server_default="[]"),
        )


def downgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("chapters")}
    if "tables" in columns:
        op.drop_column("chapters", "tables")
    if "code_examples" in columns:
        op.drop_column("chapters", "code_examples")
