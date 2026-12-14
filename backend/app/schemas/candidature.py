"""Schémas Pydantic pour les candidatures et leur suivi de statut."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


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

    statut: str = Field(
        ...,
        min_length=1,
        max_length=30,
        description="Nouveau statut : POSTULEE, ENTRETIEN (ou ENTRETIEN_OBTENU), ACCEPTE, REFUS",
    )


class CandidatureResponse(BaseModel):
    """Représentation sérialisée d'une candidature."""

    model_config = ConfigDict(from_attributes=True)

    id_candidature: int
    id_matching: int
    statut: str
    lettre_motivation: str | None = None
    date_creation: datetime
