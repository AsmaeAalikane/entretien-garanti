"""Routeur FastAPI pour la création, consultation et mise à jour des candidatures."""

from typing import get_args

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import Candidature, MatchingResultat, Offre, Profil, Utilisateur
from app.schemas.candidature import (
    CandidatureCreate,
    CandidatureResponse,
    CandidatureSuivi,
    ChangementStatut,
    OrdreCandidatures,
    PageCandidatures,
    StatutCandidature,
)
from app.services.application_manager import (
    creer_candidature,
    mettre_a_jour_statut,
    obtenir_candidature_utilisateur,
)

router = APIRouter(prefix="/candidatures", tags=["Candidatures"])

MESSAGE_INTROUVABLE = "Candidature introuvable."


def _de_l_utilisateur(requete: Select, utilisateur: Utilisateur) -> Select:
    return (
        requete.join(
            MatchingResultat, MatchingResultat.id_matching == Candidature.id_matching
        )
        .join(Profil, Profil.id_profil == MatchingResultat.id_profil)
        .join(Offre, Offre.id_offre == MatchingResultat.id_offre)
        .where(Profil.id_utilisateur == utilisateur.id_utilisateur)
    )


def _colonnes() -> Select:
    return select(
        Candidature.id_candidature,
        Candidature.statut,
        Candidature.date_creation.label("date_envoi"),
        Offre.id_offre,
        Offre.titre,
        Offre.entreprise,
        Offre.ville,
        MatchingResultat.score_matching,
    ).select_from(Candidature)


def _motif_recherche(recherche: str) -> str:
    echappe = (
        recherche.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    )
    return f"%{echappe}%"


def _resume(db: Session, utilisateur: Utilisateur) -> dict[str, int]:
    requete = _de_l_utilisateur(
        select(Candidature.statut, func.count()).select_from(Candidature), utilisateur
    ).group_by(Candidature.statut)
    comptes = {statut: 0 for statut in get_args(StatutCandidature)}
    for statut_candidature, nombre in db.execute(requete).all():
        comptes[statut_candidature] = nombre
    return comptes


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


@router.get("", response_model=PageCandidatures, summary="Lister ses candidatures")
def lister_candidatures(
    statut: StatutCandidature | None = None,
    recherche: str | None = Query(default=None, max_length=100),
    ordre: OrdreCandidatures = "recent",
    limit: int = Query(default=10, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    utilisateur: Utilisateur = Depends(get_current_user),
) -> PageCandidatures:
    """Liste paginée des candidatures, avec filtre, recherche et nombre par statut."""
    requete = _de_l_utilisateur(_colonnes(), utilisateur)
    if statut is not None:
        requete = requete.where(Candidature.statut == statut)
    if recherche and recherche.strip():
        motif = _motif_recherche(recherche.strip())
        requete = requete.where(
            or_(
                Offre.titre.ilike(motif, escape="\\"),
                Offre.entreprise.ilike(motif, escape="\\"),
            )
        )

    total = db.scalar(select(func.count()).select_from(requete.subquery()))
    tri = Candidature.date_creation.asc() if ordre == "ancien" else Candidature.date_creation.desc()
    lignes = db.execute(
        requete.order_by(tri, Candidature.id_candidature.desc()).offset(offset).limit(limit)
    ).mappings()
    return PageCandidatures(
        total=total,
        limit=limit,
        offset=offset,
        items=[CandidatureSuivi(**ligne) for ligne in lignes],
        resume=_resume(db, utilisateur),
    )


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
    response_model=CandidatureSuivi,
    summary="Mettre à jour le statut d'une candidature",
)
def changer_statut(
    id_candidature: int,
    demande: ChangementStatut,
    db: Session = Depends(get_db),
    utilisateur: Utilisateur = Depends(get_current_user),
) -> CandidatureSuivi:
    """Change le statut d'une candidature de l'utilisateur connecté."""
    candidature = db.scalar(
        _de_l_utilisateur(select(Candidature), utilisateur).where(
            Candidature.id_candidature == id_candidature
        )
    )
    if candidature is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=MESSAGE_INTROUVABLE
        )

    mettre_a_jour_statut(db, candidature, demande.statut)
    db.commit()

    ligne = db.execute(
        _de_l_utilisateur(_colonnes(), utilisateur).where(
            Candidature.id_candidature == id_candidature
        )
    ).mappings().one()
    return CandidatureSuivi(**ligne)
