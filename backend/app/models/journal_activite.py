"""Modèle ORM du journal d'activité des agents et actions utilisateurs."""

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class JournalActivite(Base):
    """Trace les actions effectuées par les modules IA et les utilisateurs."""

    __tablename__ = "journal_activite"
    __table_args__ = (
        CheckConstraint(
            "statut IN ('SUCCES','ECHEC','EN_COURS','AVERTISSEMENT')",
            name="ck_journal_activite_statut",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True, index=True
    )
    utilisateur_id: Mapped[str | None] = mapped_column(
        String(50),
        ForeignKey("utilisateurs.id_utilisateur", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    agent_module: Mapped[str] = mapped_column(
        String(100), nullable=False, index=True
    )
    type_action: Mapped[str] = mapped_column(
        String(100), nullable=False, index=True
    )
    statut: Mapped[str] = mapped_column(
        String(30), nullable=False, default="SUCCES", server_default=text("'SUCCES'")
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    metadonnees: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    cree_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    utilisateur: Mapped["Utilisateur | None"] = relationship("Utilisateur")
