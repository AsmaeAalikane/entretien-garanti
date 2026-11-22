"""Modèle ORM du profil issu du CV d'un utilisateur."""

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Profil(Base):
    """Données structurées et texte nettoyé du CV."""

    __tablename__ = "profils"
    __table_args__ = (
        CheckConstraint(
            "statut_parsing IN ('SUCCES','SUCCES_AVEC_AVERTISSEMENTS','ECHEC')",
            name="ck_profils_statut_parsing",
        ),
        UniqueConstraint("id_utilisateur", name="uq_profils_id_utilisateur"),
    )

    id_profil: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_utilisateur: Mapped[str] = mapped_column(
        ForeignKey("utilisateurs.id_utilisateur", ondelete="CASCADE"), nullable=False
    )
    cv_id: Mapped[str | None] = mapped_column(String(50))
    statut_parsing: Mapped[str | None] = mapped_column(String(50))
    erreur: Mapped[str | None] = mapped_column(Text)
    metadata_ingestion: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    identite_contact: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    resume_profil: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    competences: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    experiences: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    formations: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    projets: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    certifications: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    texte_brut_nettoye: Mapped[str | None] = mapped_column(Text)
    date_mise_a_jour: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

    utilisateur: Mapped["Utilisateur"] = relationship(back_populates="profil")
    matching_resultats: Mapped[list["MatchingResultat"]] = relationship(
        back_populates="profil",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
