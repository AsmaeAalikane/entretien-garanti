"""Modèle ORM des utilisateurs."""

import secrets

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint, event, select, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.formule import Formule


def _nouvel_id_utilisateur() -> str:
    """Génère un identifiant utilisateur au format USR-xxxxxxxx."""
    return f"USR-{secrets.token_hex(4)}"


class Utilisateur(Base):
    """Compte utilisateur et relations vers ses données personnelles."""

    __tablename__ = "utilisateurs"
    __table_args__ = (UniqueConstraint("email", name="uq_utilisateurs_email"),)

    id_utilisateur: Mapped[str] = mapped_column(
        String(50), primary_key=True, default=_nouvel_id_utilisateur
    )
    id_formule: Mapped[int] = mapped_column(
        ForeignKey("formules.id_formule"),
        nullable=False,
        index=True,
    )
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    prenom: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    mot_de_passe_hache: Mapped[str] = mapped_column(Text, nullable=False)
    notifications_actives: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )

    formule: Mapped[Formule] = relationship(back_populates="utilisateurs")
    profil: Mapped["Profil | None"] = relationship(
        back_populates="utilisateur",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    utilisations_formule: Mapped[list["UtilisationFormule"]] = relationship(
        back_populates="utilisateur",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


@event.listens_for(Utilisateur, "before_insert")
def _affecter_formule_gratuite(mapper, connection, utilisateur: Utilisateur) -> None:
    """Assigne la formule GRATUITE si aucune formule n'a été choisie."""
    if utilisateur.id_formule is not None:
        return
    id_formule = connection.scalar(
        select(Formule.id_formule).where(Formule.nom == "GRATUITE")
    )
    if id_formule is None:
        raise ValueError("La formule GRATUITE doit être initialisée avant les utilisateurs.")
    utilisateur.id_formule = id_formule
