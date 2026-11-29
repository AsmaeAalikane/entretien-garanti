"""Modèle ORM des candidatures associées aux matchings."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Candidature(Base):
    """Suivi d'une candidature envoyée pour une offre."""

    __tablename__ = "candidatures"
    __table_args__ = (
        CheckConstraint(
            "statut IN ('POSTULEE','ENTRETIEN','ACCEPTE','REFUS')",
            name="ck_candidatures_statut",
        ),
        UniqueConstraint("id_matching", name="uq_candidatures_id_matching"),
    )

    id_candidature: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_matching: Mapped[int] = mapped_column(
        ForeignKey("matching_resultats.id_matching", ondelete="CASCADE"), nullable=False
    )
    statut: Mapped[str] = mapped_column(
        String(30), nullable=False, default="POSTULEE", server_default=text("'POSTULEE'")
    )
    lettre_motivation: Mapped[str | None] = mapped_column(Text)
    date_creation: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    matching: Mapped["MatchingResultat"] = relationship(back_populates="candidature")
