"""Modèle ORM des formules d'abonnement."""

from sqlalchemy import Boolean, CheckConstraint, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Formule(Base):
    """Formule et limites d'utilisation associées."""

    __tablename__ = "formules"
    __table_args__ = (
        CheckConstraint("limite_offres >= -1", name="ck_formules_limite_offres"),
        CheckConstraint("limite_lettres >= -1", name="ck_formules_limite_lettres"),
        UniqueConstraint("nom", name="uq_formules_nom"),
        {"comment": "Formules d'abonnement"},
    )

    id_formule: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    limite_offres: Mapped[int] = mapped_column(Integer, nullable=False)
    limite_lettres: Mapped[int] = mapped_column(Integer, nullable=False)
    matching_ia: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )

    utilisateurs: Mapped[list["Utilisateur"]] = relationship(
        back_populates="formule"
    )
