from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import Utilisateur
from app.schemas.offer_schema import NormalizedOffer
from app.services.matching_persistence import sauvegarder_offres_collectees

router = APIRouter(prefix="/offres", tags=["Offres"])


class CollecteOffresResponse(BaseModel):
    offres_enregistrees: int
    offre_ids: list[int]


@router.post("/collecte", response_model=CollecteOffresResponse)
def enregistrer_collecte(
    offres: list[NormalizedOffer],
    db: Session = Depends(get_db),
    _current_user: Utilisateur = Depends(get_current_user),
) -> CollecteOffresResponse:
    """Reçoit un lot normalisé du collecteur et le sauvegarde sans doublons."""
    try:
        lignes = sauvegarder_offres_collectees(db, offres)
        db.commit()
    except ValueError as erreur:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(erreur),
        ) from erreur

    ids = list(dict.fromkeys(ligne.id_offre for ligne in lignes))
    return CollecteOffresResponse(offres_enregistrees=len(ids), offre_ids=ids)
