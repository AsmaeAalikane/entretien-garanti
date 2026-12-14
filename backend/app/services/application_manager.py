"""Services de gestion des candidatures et règle d'arrêt des postulations."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Candidature, MatchingResultat, Profil, Utilisateur
from app.services.journal_service import enregistrer_activite

STATUTS_CANDIDATURE = {"POSTULEE", "ENTRETIEN", "ACCEPTE", "REFUS"}
STATUTS_ARRET_POSTULATION = ("ENTRETIEN", "ENTRETIEN_OBTENU")
ALIAS_STATUTS = {
    "ENTRETIEN_OBTENU": "ENTRETIEN",
    "ENTRETIEN OBTENU": "ENTRETIEN",
}
MESSAGE_BLOCAGE_ARRET = "Postulation bloquée : objectif atteint (entretien obtenu)."


class PostulationBloqueeError(HTTPException):
    """Exception métier levée lorsque la règle d'arrêt bloque une postulation."""

    def __init__(self, detail: str = MESSAGE_BLOCAGE_ARRET) -> None:
        super().__init__(status_code=status.HTTP_409_CONFLICT, detail=detail)


def normaliser_statut_candidature(statut: str) -> str:
    """Normalise et valide un statut de candidature selon la contrainte SQL."""
    brut = (statut or "").strip().upper()
    normalise = ALIAS_STATUTS.get(brut, brut)
    if normalise not in STATUTS_CANDIDATURE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Le statut de candidature fourni est invalide.",
        )
    return normalise


def verifier_eligibilite_postulation(
    db: Session,
    utilisateur_id: str,
    *,
    source_action: str | None = None,
    id_matching: int | None = None,
    id_offre: int | None = None,
    commit_journal: bool = True,
) -> None:
    """Vérifie la règle d'arrêt : bloque toute postulation si un entretien est déjà obtenu.

    Si l'utilisateur possède déjà au moins une candidature au statut ``ENTRETIEN``
    (ou ``ENTRETIEN_OBTENU``), enregistre le blocage dans ``journal_activite`` via
    ``enregistrer_activite`` puis lève ``PostulationBloqueeError`` (HTTP 409).
    """
    candidature_entretien = db.scalar(
        select(Candidature)
        .join(MatchingResultat, MatchingResultat.id_matching == Candidature.id_matching)
        .join(Profil, Profil.id_profil == MatchingResultat.id_profil)
        .where(
            Profil.id_utilisateur == utilisateur_id,
            Candidature.statut.in_(STATUTS_ARRET_POSTULATION),
        )
        .limit(1)
    )
    if candidature_entretien is None:
        return

    metadonnees: dict[str, object] = {
        "regle": "regle_arret_postulation",
        "statut_declencheur": candidature_entretien.statut,
        "id_candidature_entretien": candidature_entretien.id_candidature,
        "id_matching_entretien": candidature_entretien.id_matching,
    }
    if source_action is not None:
        metadonnees["source_action"] = source_action
    if id_matching is not None:
        metadonnees["id_matching_cible"] = id_matching
    if id_offre is not None:
        metadonnees["id_offre_cible"] = id_offre

    enregistrer_activite(
        db=db,
        utilisateur_id=utilisateur_id,
        agent_module="regle_arret_postulation",
        type_action="POSTULATION_BLOQUEE",
        statut="AVERTISSEMENT",
        description=MESSAGE_BLOCAGE_ARRET,
        metadonnees=metadonnees,
        commit=commit_journal,
    )
    raise PostulationBloqueeError()


def _resoudre_matching_utilisateur(
    db: Session,
    utilisateur_id: str,
    *,
    id_matching: int | None = None,
    id_offre: int | None = None,
) -> MatchingResultat:
    """Récupère et vérifie l'appartenance d'un MatchingResultat à l'utilisateur."""
    profil = db.scalar(select(Profil).where(Profil.id_utilisateur == utilisateur_id))
    if profil is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Aucun profil CV n'est enregistré pour cet utilisateur.",
        )

    if id_matching is not None:
        matching = db.scalar(
            select(MatchingResultat).where(
                MatchingResultat.id_matching == id_matching,
                MatchingResultat.id_profil == profil.id_profil,
            )
        )
    elif id_offre is not None:
        matching = db.scalar(
            select(MatchingResultat).where(
                MatchingResultat.id_offre == id_offre,
                MatchingResultat.id_profil == profil.id_profil,
            )
        )
    else:
        matching = None

    if matching is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Résultat de matching introuvable pour cet utilisateur.",
        )
    return matching


def creer_candidature(
    db: Session,
    user: Utilisateur,
    *,
    id_matching: int | None = None,
    id_offre: int | None = None,
    lettre_motivation: str | None = None,
    source_action: str = "service_candidatures",
) -> Candidature:
    """Crée une nouvelle candidature après vérification de la règle d'arrêt."""
    verifier_eligibilite_postulation(
        db,
        user.id_utilisateur,
        source_action=source_action,
        id_matching=id_matching,
        id_offre=id_offre,
    )

    matching = _resoudre_matching_utilisateur(
        db,
        user.id_utilisateur,
        id_matching=id_matching,
        id_offre=id_offre,
    )

    existante = db.scalar(
        select(Candidature).where(Candidature.id_matching == matching.id_matching)
    )
    if existante is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Une candidature existe déjà pour cette offre.",
        )

    candidature = Candidature(
        id_matching=matching.id_matching,
        statut="POSTULEE",
        lettre_motivation=lettre_motivation,
    )
    db.add(candidature)
    db.flush()

    enregistrer_activite(
        db=db,
        utilisateur_id=user.id_utilisateur,
        agent_module="application_manager",
        type_action="CANDIDATURE_CREEE",
        statut="SUCCES",
        description=f"Candidature créée pour l'offre #{matching.id_offre}.",
        metadonnees={
            "id_candidature": candidature.id_candidature,
            "id_matching": matching.id_matching,
            "id_offre": matching.id_offre,
            "source_action": source_action,
        },
        commit=False,
    )
    return candidature


def lister_candidatures_utilisateur(
    db: Session,
    utilisateur_id: str,
    *,
    statut: str | None = None,
) -> list[Candidature]:
    """Retourne les candidatures de l'utilisateur connecté, triées par date décroissante."""
    requete = (
        select(Candidature)
        .join(MatchingResultat, MatchingResultat.id_matching == Candidature.id_matching)
        .join(Profil, Profil.id_profil == MatchingResultat.id_profil)
        .where(Profil.id_utilisateur == utilisateur_id)
    )
    if statut is not None:
        statut_norm = normaliser_statut_candidature(statut)
        requete = requete.where(Candidature.statut == statut_norm)

    return list(
        db.scalars(
            requete.order_by(Candidature.date_creation.desc(), Candidature.id_candidature.desc())
        ).all()
    )


def obtenir_candidature_utilisateur(
    db: Session,
    utilisateur_id: str,
    id_candidature: int,
) -> Candidature:
    """Récupère une candidature appartenant à l'utilisateur ou lève 404."""
    candidature = db.scalar(
        select(Candidature)
        .join(MatchingResultat, MatchingResultat.id_matching == Candidature.id_matching)
        .join(Profil, Profil.id_profil == MatchingResultat.id_profil)
        .where(
            Candidature.id_candidature == id_candidature,
            Profil.id_utilisateur == utilisateur_id,
        )
    )
    if candidature is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Candidature introuvable.",
        )
    return candidature


def mettre_a_jour_statut(db: Session, candidature: Candidature, statut: str) -> Candidature:
    """Met à jour le statut, désactive les notifications si embauche et journalise."""
    statut_normalise = normaliser_statut_candidature(statut)
    ancien_statut = candidature.statut
    candidature.statut = statut_normalise
    utilisateur = candidature.matching.profil.utilisateur
    if statut_normalise == "ACCEPTE":
        utilisateur.notifications_actives = False

    enregistrer_activite(
        db=db,
        utilisateur_id=utilisateur.id_utilisateur,
        agent_module="application_manager",
        type_action="STATUT_CANDIDATURE_MAJ",
        statut="SUCCES",
        description=(
            f"Statut de la candidature #{candidature.id_candidature} "
            f"mis à jour : {ancien_statut} → {statut_normalise}."
        ),
        metadonnees={
            "id_candidature": candidature.id_candidature,
            "id_matching": candidature.id_matching,
            "ancien_statut": ancien_statut,
            "nouveau_statut": statut_normalise,
        },
        commit=False,
    )
    return candidature
