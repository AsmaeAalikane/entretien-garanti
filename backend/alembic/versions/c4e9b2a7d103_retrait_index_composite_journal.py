"""retrait index composite journal

Revision ID: c4e9b2a7d103
Revises: a8f3c2d1e904
Create Date: 2026-12-15 22:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "c4e9b2a7d103"
down_revision: Union[str, Sequence[str], None] = "a8f3c2d1e904"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Supprime l'index composite inutilisé sur journal_activite."""
    op.drop_index("ix_journal_activite_user_cree_le_id", table_name="journal_activite")


def downgrade() -> None:
    """Recrée l'index composite sur journal_activite."""
    op.create_index(
        "ix_journal_activite_user_cree_le_id",
        "journal_activite",
        ["utilisateur_id", sa.literal_column("cree_le DESC"), sa.literal_column("id DESC")],
        unique=False,
    )
