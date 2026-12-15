"""optimisation index et pg_trgm

Revision ID: a8f3c2d1e904
Revises: 718b4bfd4fcb
Create Date: 2026-12-15 21:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "a8f3c2d1e904"
down_revision: Union[str, Sequence[str], None] = "718b4bfd4fcb"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Supprime les index redondants et crée les index optimisés + pg_trgm."""
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.drop_index(op.f("ix_utilisateurs_email"), table_name="utilisateurs")
    op.drop_index(op.f("ix_journal_activite_id"), table_name="journal_activite")

    op.create_index(
        "ix_journal_activite_user_cree_le_id",
        "journal_activite",
        ["utilisateur_id", sa.literal_column("cree_le DESC"), sa.literal_column("id DESC")],
        unique=False,
    )
    op.create_index(
        "ix_matching_resultats_id_offre",
        "matching_resultats",
        ["id_offre"],
        unique=False,
    )
    op.create_index(
        "ix_offres_titre_trgm",
        "offres",
        ["titre"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"titre": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_offres_entreprise_trgm",
        "offres",
        ["entreprise"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"entreprise": "gin_trgm_ops"},
    )


def downgrade() -> None:
    """Restaure les index de 718b4bfd4fcb sans supprimer l'extension pg_trgm."""
    op.drop_index("ix_offres_entreprise_trgm", table_name="offres", postgresql_using="gin")
    op.drop_index("ix_offres_titre_trgm", table_name="offres", postgresql_using="gin")
    op.drop_index("ix_matching_resultats_id_offre", table_name="matching_resultats")
    op.drop_index("ix_journal_activite_user_cree_le_id", table_name="journal_activite")

    op.create_index(op.f("ix_journal_activite_id"), "journal_activite", ["id"], unique=False)
    op.create_index(op.f("ix_utilisateurs_email"), "utilisateurs", ["email"], unique=False)
