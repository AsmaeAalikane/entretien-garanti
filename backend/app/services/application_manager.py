"""Services de suivi des candidatures."""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Candidature

STATUTS_CANDIDATURE = {"POSTULEE", "ENTRETIEN", "ACCEPTE", "REFUS"}


def mettre_a_jour_statut(db: Session, candidature: Candidature, statut: str) -> Candidature:
    """Met à jour le statut et désactive les notifications en cas d'embauche."""
    if statut not in STATUTS_CANDIDATURE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Le statut de candidature fourni est invalide.",
        )
    candidature.statut = statut
    if statut == "ACCEPTE":
        candidature.matching.profil.utilisateur.notifications_actives = False
    return candidature
