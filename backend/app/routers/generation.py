"""Génération de la lettre de motivation pour une offre, avec contrôle du quota mensuel."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import MatchingResultat, Offre, Profil, Utilisateur
from app.services.controles_documents import ErreurHallucinationDocument
from app.services.generation_documents import generer_lettre_motivation
from app.services.llm_client import ErreurLLM
from app.services.quotas import enregistrer_usage, verifier_quota

router = APIRouter(prefix="/documents", tags=["Documents"])


class DemandeLettre(BaseModel):
    id_offre: int = Field(..., gt=0)
    langue: Literal["fr", "en"] = "fr"


class ReponseLettre(BaseModel):
    id_offre: int
    texte: str
    avertissements: list[str] = Field(default_factory=list)
    lettres_restantes: int | None = None


@router.post("/generate", response_model=ReponseLettre)
def generer_lettre(
    demande: DemandeLettre,
    db: Session = Depends(get_db),
    utilisateur: Utilisateur = Depends(verifier_quota("lettres")),
) -> ReponseLettre:
    """Rédige une lettre à partir du profil CV et de l'offre, puis compte une lettre."""
    profil = db.scalar(select(Profil).where(Profil.id_utilisateur == utilisateur.id_utilisateur))
    if profil is None or not profil.profil:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Importez d'abord votre CV.")
    offre = db.get(Offre, demande.id_offre)
    if offre is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Offre introuvable.")
    matching = db.scalar(
        select(MatchingResultat).where(
            MatchingResultat.id_profil == profil.id_profil,
            MatchingResultat.id_offre == offre.id_offre,
        )
    )

    try:
        resultat = generer_lettre_motivation(profil, offre, langue=demande.langue, matching=matching)
    except ErreurHallucinationDocument as erreur:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "La lettre proposée contenait des faits non vérifiables. Réessayez.",
        ) from erreur
    except ValueError as erreur:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(erreur)) from erreur
    except ErreurLLM as erreur:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(erreur)) from erreur

    usage = enregistrer_usage(db, utilisateur, "lettres")
    db.commit()
    return ReponseLettre(
        id_offre=offre.id_offre,
        texte=resultat.texte_final or "",
        avertissements=resultat.avertissements,
        lettres_restantes=usage.restant,
    )
