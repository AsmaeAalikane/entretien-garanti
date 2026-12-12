"""Schémas du suivi des candidatures."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

StatutCandidature = Literal["POSTULEE", "ACCEPTE", "ENTRETIEN", "REFUS"]
OrdreCandidatures = Literal["recent", "ancien"]


class CandidatureSuivi(BaseModel):
    """Candidature avec son offre et le score du matching."""

    id_candidature: int
    statut: StatutCandidature
    date_envoi: datetime
    id_offre: int
    titre: str
    entreprise: str
    ville: str | None
    score_matching: float


class PageCandidatures(BaseModel):
    """Page de candidatures et nombre de candidatures par statut."""

    total: int
    limit: int
    offset: int
    items: list[CandidatureSuivi]
    resume: dict[StatutCandidature, int]


class ChangementStatut(BaseModel):
    """Nouveau statut demandé."""

    statut: StatutCandidature
