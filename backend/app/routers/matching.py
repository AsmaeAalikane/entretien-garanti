from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import Offre, Profil, Utilisateur
from app.schemas.matching import ResultatMatching
from app.services.matching import MatchingIndisponible, calculer_matching
from app.services.matching_persistence import sauvegarder_matchings
from app.services.plan_manager import verifier_fonctionnalite

router = APIRouter(prefix="/matching", tags=["Matching"])


@router.post("/lancer", response_model=list[ResultatMatching])
def lancer_matching(
    db: Session = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
) -> list[ResultatMatching]:
    """Calcule puis persiste les scores des offres pour le profil connecté."""
    verifier_fonctionnalite(current_user, "matching_ia")
    profil = db.scalar(
        select(Profil).where(Profil.id_utilisateur == current_user.id_utilisateur)
    )
    if profil is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Aucun profil CV n'est enregistré pour cet utilisateur.",
        )

    offres = list(db.scalars(select(Offre)).all())
    try:
        resultats = calculer_matching(profil, offres)
    except MatchingIndisponible as erreur:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(erreur),
        ) from erreur

    sauvegarder_matchings(db, profil, resultats, offres_persistees=offres)
    db.commit()
    return resultats
