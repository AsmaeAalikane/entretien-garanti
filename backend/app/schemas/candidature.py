"""Schémas Pydantic pour la création et le suivi des candidatures."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

StatutCandidature = Literal["POSTULEE", "ACCEPTE", "ENTRETIEN", "REFUS"]
StatutCandidatureInput = Literal[
    "POSTULEE", "ACCEPTE", "ENTRETIEN", "ENTRETIEN_OBTENU", "REFUS"
]
OrdreCandidatures = Literal["recent", "ancien"]


class CandidatureCreate(BaseModel):
    """Requête de création / envoi d'une candidature."""

    id_matching: int | None = Field(
        default=None, gt=0, description="Identifiant du résultat de matching ciblé"
    )
    id_offre: int | None = Field(
        default=None, gt=0, description="Identifiant de l'offre ciblée (si id_matching absent)"
    )
    lettre_motivation: str | None = Field(
        default=None, description="Lettre de motivation associée à la candidature"
    )

    @model_validator(mode="after")
    def _verifier_cible_renseignee(self) -> "CandidatureCreate":
        if self.id_matching is None and self.id_offre is None:
            raise ValueError("Vous devez fournir 'id_matching' ou 'id_offre'.")
        return self


class CandidatureStatutUpdate(BaseModel):
    """Requête de mise à jour du statut d'une candidature."""

    statut: StatutCandidatureInput


class CandidatureResponse(BaseModel):
    """Représentation sérialisée d'une candidature."""

    model_config = ConfigDict(from_attributes=True)

    id_candidature: int
    id_matching: int
    statut: str
    lettre_motivation: str | None = None
    date_creation: datetime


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

    statut: StatutCandidatureInput
