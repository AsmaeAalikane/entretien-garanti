"""Routeur FastAPI pour la création, consultation et mise à jour des candidatures."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import Utilisateur
from app.schemas.candidature import (
    CandidatureCreate,
    CandidatureResponse,
    CandidatureStatutUpdate,
)
from app.services.application_manager import (
    creer_candidature,
    lister_candidatures_utilisateur,
    mettre_a_jour_statut,
    obtenir_candidature_utilisateur,
)

router = APIRouter(prefix="/candidatures", tags=["Candidatures"])


@router.post(
    "",
    response_model=CandidatureResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Postuler à une offre",
)
def postuler(
    payload: CandidatureCreate,
    db: Session = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
) -> CandidatureResponse:
    """Crée une candidature après vérification de la règle d'arrêt."""
    candidature = creer_candidature(
        db,
        current_user,
        id_matching=payload.id_matching,
        id_offre=payload.id_offre,
        lettre_motivation=payload.lettre_motivation,
        source_action="api_post_candidatures",
    )
    db.commit()
    db.refresh(candidature)
    return CandidatureResponse.model_validate(candidature)


@router.get(
    "",
    response_model=list[CandidatureResponse],
    summary="Lister ses candidatures",
)
def lister_candidatures(
    statut: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
) -> list[CandidatureResponse]:
    """Liste les candidatures de l'utilisateur connecté, avec filtre optionnel sur le statut."""
    lignes = lister_candidatures_utilisateur(
        db, current_user.id_utilisateur, statut=statut
    )
    return [CandidatureResponse.model_validate(ligne) for ligne in lignes]


@router.get(
    "/{id_candidature}",
    response_model=CandidatureResponse,
    summary="Détail d'une candidature",
)
def detail_candidature(
    id_candidature: int,
    db: Session = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
) -> CandidatureResponse:
    """Retourne le détail d'une candidature appartenant à l'utilisateur connecté."""
    candidature = obtenir_candidature_utilisateur(
        db, current_user.id_utilisateur, id_candidature
    )
    return CandidatureResponse.model_validate(candidature)


@router.patch(
    "/{id_candidature}/statut",
    response_model=CandidatureResponse,
    summary="Mettre à jour le statut d'une candidature",
)
def changer_statut_candidature(
    id_candidature: int,
    payload: CandidatureStatutUpdate,
    db: Session = Depends(get_db),
    current_user: Utilisateur = Depends(get_current_user),
) -> CandidatureResponse:
    """Change le statut d'une candidature (ex. passage à ENTRETIEN)."""
    candidature = obtenir_candidature_utilisateur(
        db, current_user.id_utilisateur, id_candidature
    )
    mettre_a_jour_statut(db, candidature, payload.statut)
    db.commit()
    db.refresh(candidature)
    return CandidatureResponse.model_validate(candidature)
