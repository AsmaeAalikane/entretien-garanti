"""Modèle ORM des compteurs mensuels des utilisateurs."""

from sqlalchemy import CheckConstraint, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class UtilisationFormule(Base):
    """Compteurs d'offres consultées et de lettres générées par mois."""

    __tablename__ = "utilisation_formules"
    __table_args__ = (
        CheckConstraint("mois BETWEEN 1 AND 12", name="ck_utilisation_formules_mois"),
        CheckConstraint(
            "nombre_offres_consultees >= 0",
            name="ck_utilisation_formules_nombre_offres",
        ),
        CheckConstraint(
            "nombre_lettres_generees >= 0",
            name="ck_utilisation_formules_nombre_lettres",
        ),
        UniqueConstraint(
            "id_utilisateur", "mois", "annee", name="uq_utilisation_formules_user_mois"
        ),
    )

    id_utilisation: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_utilisateur: Mapped[str] = mapped_column(
        ForeignKey("utilisateurs.id_utilisateur", ondelete="CASCADE"), nullable=False
    )
    mois: Mapped[int] = mapped_column(Integer, nullable=False)
    annee: Mapped[int] = mapped_column(Integer, nullable=False)
    nombre_offres_consultees: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    nombre_lettres_generees: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    utilisateur: Mapped["Utilisateur"] = relationship(back_populates="utilisations_formule")
