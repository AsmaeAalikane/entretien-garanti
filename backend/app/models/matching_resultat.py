"""Modèle ORM des scores de correspondance profil-offre."""

from typing import Any

from sqlalchemy import CheckConstraint, Float, ForeignKey, Index, Integer, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class MatchingResultat(Base):
    """Résultat de matching calculé entre un profil et une offre."""

    __tablename__ = "matching_resultats"
    __table_args__ = (
        CheckConstraint(
            "score_matching >= 0 AND score_matching <= 100",
            name="ck_matching_resultats_score",
        ),
        UniqueConstraint("id_profil", "id_offre", name="uq_matching_resultats_profil_offre"),
        Index(
            "ix_matching_resultats_profil_score",
            "id_profil",
            text("score_matching DESC"),
        ),
        Index("ix_matching_resultats_id_offre", "id_offre"),
    )

    id_matching: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_profil: Mapped[int] = mapped_column(
        ForeignKey("profils.id_profil", ondelete="CASCADE"), nullable=False
    )
    id_offre: Mapped[int] = mapped_column(
        ForeignKey("offres.id_offre", ondelete="CASCADE"), nullable=False
    )
    score_matching: Mapped[float] = mapped_column(Float, nullable=False)
    explication_score: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    profil: Mapped["Profil"] = relationship(back_populates="matching_resultats")
    offre: Mapped["Offre"] = relationship(back_populates="matching_resultats")
    candidature: Mapped["Candidature | None"] = relationship(
        back_populates="matching",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
