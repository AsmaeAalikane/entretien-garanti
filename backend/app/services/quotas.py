"""Vérification des quotas mensuels : contrôle avant l'action, comptage après sa réussite."""

from collections.abc import Callable
from datetime import date

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import Formule, Utilisateur, UtilisationFormule
from app.schemas.abonnement import (
    AbonnementReponse,
    ActionQuota,
    DetailFonctionnalite,
    DetailQuota,
    FormuleReponse,
    UtilisationReponse,
)
from app.services.plan_manager import (
    get_or_create_usage,
    incrementer_lettres,
    incrementer_offres,
)

ILLIMITE = -1

_COMPTEURS = {"offres": "nombre_offres_consultees", "lettres": "nombre_lettres_generees"}
_LIMITES = {"offres": "limite_offres", "lettres": "limite_lettres"}
_LIBELLES = {"offres": "consultations d'offres", "lettres": "lettres"}
_INCREMENTS = {"offres": incrementer_offres, "lettres": incrementer_lettres}


def _controler_action(action: str) -> None:
    if action not in _COMPTEURS:
        raise ValueError(f"Action de quota inconnue : {action}")


def _sans_illimite(limite: int) -> int | None:
    return None if limite == ILLIMITE else limite


def premier_jour_mois_suivant(jour: date) -> date:
    """Renvoie le premier jour du mois qui suit ``jour``."""
    if jour.month == 12:
        return date(jour.year + 1, 1, 1)
    return date(jour.year, jour.month + 1, 1)


def lire_utilisation(db: Session, utilisateur: Utilisateur) -> UtilisationFormule:
    """Renvoie le compteur du mois en cours, créé à zéro s'il manque."""
    usage = get_or_create_usage(db, utilisateur.id_utilisateur)
    db.refresh(usage)
    return usage


def formule_en_reponse(formule: Formule) -> FormuleReponse:
    """Convertit une formule ; une limite de -1 devient null (illimité)."""
    return FormuleReponse(
        id_formule=formule.id_formule,
        nom=formule.nom,
        description=formule.description,
        limite_offres=_sans_illimite(formule.limite_offres),
        limite_lettres=_sans_illimite(formule.limite_lettres),
        matching_ia=formule.matching_ia,
    )


def construire_utilisation(
    utilisateur: Utilisateur, usage: UtilisationFormule, action: ActionQuota
) -> UtilisationReponse:
    """Calcule la limite, l'utilisation et le reste d'une action pour le mois du compteur."""
    _controler_action(action)
    limite = _sans_illimite(getattr(utilisateur.formule, _LIMITES[action]))
    utilise = getattr(usage, _COMPTEURS[action])
    return UtilisationReponse(
        action=action,
        limite=limite,
        utilise=utilise,
        restant=None if limite is None else max(limite - utilise, 0),
        renouvellement=premier_jour_mois_suivant(date(usage.annee, usage.mois, 1)),
    )


def construire_detail_quota(
    utilisateur: Utilisateur, usage: UtilisationFormule, action: ActionQuota
) -> DetailQuota:
    """Construit le détail de l'erreur 403 « quota dépassé »."""
    utilisation = construire_utilisation(utilisateur, usage, action)
    nom_formule = utilisateur.formule.nom
    libelle = _LIBELLES[action]
    if utilisation.limite is None:
        message = f"Votre formule {nom_formule} n'a pas de limite pour les {libelle}."
    else:
        message = (
            f"Limite atteinte : votre formule {nom_formule} permet {utilisation.limite} "
            f"{libelle} par mois. Le compteur repart à zéro le "
            f"{utilisation.renouvellement:%d/%m/%Y}."
        )
    return DetailQuota(
        action=action,
        message=message,
        formule=nom_formule,
        limite=utilisation.limite,
        utilise=utilisation.utilise,
        restant=utilisation.restant,
        renouvellement=utilisation.renouvellement,
    )


def _erreur_quota(detail: DetailQuota) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN, detail=detail.model_dump(mode="json")
    )


def controler_quota(db: Session, utilisateur: Utilisateur, action: ActionQuota) -> None:
    """Lève une erreur 403 détaillée si la limite du mois est atteinte, sans rien compter."""
    _controler_action(action)
    usage = lire_utilisation(db, utilisateur)
    if construire_utilisation(utilisateur, usage, action).restant == 0:
        raise _erreur_quota(construire_detail_quota(utilisateur, usage, action))


def verifier_quota(action: ActionQuota) -> Callable[..., Utilisateur]:
    """Dépendance FastAPI : contrôle le quota de ``action`` sans le consommer."""
    _controler_action(action)

    def dependance(
        db: Session = Depends(get_db),
        utilisateur: Utilisateur = Depends(get_current_user),
    ) -> Utilisateur:
        controler_quota(db, utilisateur, action)
        return utilisateur

    return dependance


def verifier_matching_autorise(
    utilisateur: Utilisateur = Depends(get_current_user),
) -> Utilisateur:
    """Dépendance FastAPI : refuse le matching si la formule ne l'inclut pas."""
    if not utilisateur.formule.matching_ia:
        detail = DetailFonctionnalite(
            action="matching",
            formule=utilisateur.formule.nom,
            message=(
                f"Le matching n'est pas inclus dans votre formule {utilisateur.formule.nom}. "
                "Changez de formule pour l'utiliser."
            ),
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=detail.model_dump(mode="json")
        )
    return utilisateur


def enregistrer_usage(
    db: Session, utilisateur: Utilisateur, action: ActionQuota
) -> UtilisationReponse:
    """Compte une action réussie, sans commit : l'endpoint l'appelle après le succès."""
    _controler_action(action)
    try:
        usage = _INCREMENTS[action](db, utilisateur)
    except HTTPException as erreur:
        if erreur.status_code != status.HTTP_403_FORBIDDEN:
            raise
        usage = lire_utilisation(db, utilisateur)
        raise _erreur_quota(construire_detail_quota(utilisateur, usage, action)) from erreur
    return construire_utilisation(utilisateur, usage, action)


def construire_abonnement(db: Session, utilisateur: Utilisateur) -> AbonnementReponse:
    """Renvoie la formule actuelle et l'utilisation du mois en cours."""
    usage = lire_utilisation(db, utilisateur)
    offres = construire_utilisation(utilisateur, usage, "offres")
    return AbonnementReponse(
        formule=formule_en_reponse(utilisateur.formule),
        offres=offres,
        lettres=construire_utilisation(utilisateur, usage, "lettres"),
        renouvellement=offres.renouvellement,
    )
