"""Modèle ORM des offres d'emploi collectées."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import Date, DateTime, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Offre(Base):
    """Offre d'emploi provenant d'une source externe."""

    __tablename__ = "offres"
    __table_args__ = (
        UniqueConstraint("source", "reference_externe", name="uq_offres_source_reference"),
        Index(
            "ix_offres_titre_trgm",
            "titre",
            postgresql_using="gin",
            postgresql_ops={"titre": "gin_trgm_ops"},
        ),
        Index(
            "ix_offres_entreprise_trgm",
            "entreprise",
            postgresql_using="gin",
            postgresql_ops={"entreprise": "gin_trgm_ops"},
        ),
    )

    id_offre: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    reference_externe: Mapped[str] = mapped_column(String(255), nullable=False)
    titre: Mapped[str] = mapped_column(String(255), nullable=False)
    entreprise: Mapped[str] = mapped_column(String(200), nullable=False)
    ville: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    competences_demandees: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    formation_demandee: Mapped[str | None] = mapped_column(String(200))
    experience_demandee: Mapped[str | None] = mapped_column(String(150))
    type_contrat: Mapped[str | None] = mapped_column(String(50))
    mode_travail: Mapped[str | None] = mapped_column(String(50))
    date_publication: Mapped[date | None] = mapped_column(Date)
    date_limite: Mapped[date | None] = mapped_column(Date)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    date_collecte: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    matching_resultats: Mapped[list["MatchingResultat"]] = relationship(
        back_populates="offre",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
