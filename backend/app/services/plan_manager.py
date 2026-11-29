"""Services de gestion des formules et des quotas mensuels."""

from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Formule, Utilisateur, UtilisationFormule


def get_or_create_usage(db: Session, id_utilisateur: str) -> UtilisationFormule:
    """Renvoie le compteur du mois courant, en évitant les doublons concurrents."""
    aujourd_hui = date.today()
    db.execute(
        insert(UtilisationFormule)
        .values(
            id_utilisateur=id_utilisateur,
            mois=aujourd_hui.month,
            annee=aujourd_hui.year,
            nombre_offres_consultees=0,
            nombre_lettres_generees=0,
        )
        .on_conflict_do_nothing(
            index_elements=[
                UtilisationFormule.id_utilisateur,
                UtilisationFormule.mois,
                UtilisationFormule.annee,
            ]
        )
    )
    return db.scalar(
        select(UtilisationFormule).where(
            UtilisationFormule.id_utilisateur == id_utilisateur,
            UtilisationFormule.mois == aujourd_hui.month,
            UtilisationFormule.annee == aujourd_hui.year,
        )
    )


def _verifier_quota(db: Session, user: Utilisateur, champ: str, limite: int, libelle: str) -> None:
    """Refuse une action si le compteur mensuel a atteint sa limite."""
    if limite == -1:
        return
    usage = get_or_create_usage(db, user.id_utilisateur)
    compteur = getattr(usage, champ)
    if compteur >= limite:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Votre formule a atteint sa limite mensuelle de {libelle}.",
        )


def verifier_quota_offres(db: Session, user: Utilisateur) -> None:
    """Vérifie que l'utilisateur peut encore consulter une offre."""
    _verifier_quota(
        db,
        user,
        "nombre_offres_consultees",
        user.formule.limite_offres,
        "consultation d'offres",
    )


def verifier_quota_lettres(db: Session, user: Utilisateur) -> None:
    """Vérifie que l'utilisateur peut encore générer une lettre."""
    _verifier_quota(
        db,
        user,
        "nombre_lettres_generees",
        user.formule.limite_lettres,
        "génération de lettres",
    )


def _incrementer_compteur(
    db: Session,
    user: Utilisateur,
    champ: str,
    limite_colonne: str,
    libelle: str,
) -> UtilisationFormule:
    """Incrémente un compteur uniquement si la limite reste disponible."""
    usage = get_or_create_usage(db, user.id_utilisateur)
    compteur = getattr(UtilisationFormule, champ)
    limite = select(getattr(Formule, limite_colonne)).where(
        Formule.id_formule == user.id_formule
    ).scalar_subquery()
    resultat = db.execute(
        update(UtilisationFormule)
        .where(
            UtilisationFormule.id_utilisation == usage.id_utilisation,
            or_(limite == -1, compteur < limite),
        )
        .values({champ: compteur + 1})
        .execution_options(synchronize_session=False)
    )
    if resultat.rowcount != 1:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Votre formule a atteint sa limite mensuelle de {libelle}.",
        )
    db.refresh(usage)
    return usage


def incrementer_offres(db: Session, user: Utilisateur) -> UtilisationFormule:
    """Incrémente de façon atomique les consultations d'offres."""
    return _incrementer_compteur(
        db, user, "nombre_offres_consultees", "limite_offres", "consultation d'offres"
    )


def incrementer_lettres(db: Session, user: Utilisateur) -> UtilisationFormule:
    """Incrémente de façon atomique les générations de lettres."""
    return _incrementer_compteur(
        db, user, "nombre_lettres_generees", "limite_lettres", "génération de lettres"
    )


def verifier_fonctionnalite(user: Utilisateur, fonctionnalite: str) -> None:
    """Vérifie l'accès à une fonctionnalité prévue par la formule."""
    if fonctionnalite != "matching_ia":
        raise ValueError(f"Fonctionnalité inconnue : {fonctionnalite}")
    if not user.formule.matching_ia:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Le matching par intelligence artificielle n'est pas inclus dans votre formule.",
        )


def changer_formule(db: Session, user: Utilisateur, id_formule_cible: int) -> Utilisateur:
    """Change la formule après vérification de son existence et de son activité."""
    formule = db.get(Formule, id_formule_cible)
    if formule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La formule demandée est introuvable.",
        )
    if not formule.active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cette formule est inactive et ne peut pas être sélectionnée.",
        )
    user.formule = formule
    user.id_formule = formule.id_formule
    return user
