"""Schémas des formules, de l'abonnement et des erreurs de quota."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ActionQuota = Literal["offres", "lettres"]


class FormuleReponse(BaseModel):
    """Formule et ses limites mensuelles ; null signifie illimité."""

    model_config = ConfigDict(from_attributes=True)

    id_formule: int
    nom: str
    description: str | None
    limite_offres: int | None
    limite_lettres: int | None
    matching_ia: bool


class UtilisationReponse(BaseModel):
    """Utilisation d'une action pendant le mois en cours."""

    action: ActionQuota
    limite: int | None
    utilise: int = Field(ge=0)
    restant: int | None
    renouvellement: date


class AbonnementReponse(BaseModel):
    """Formule actuelle et utilisation du mois."""

    formule: FormuleReponse
    offres: UtilisationReponse
    lettres: UtilisationReponse
    renouvellement: date


class ChangementFormule(BaseModel):
    """Formule demandée par l'utilisateur."""

    id_formule: int


class DetailQuota(BaseModel):
    """Détail de l'erreur 403 quand une limite mensuelle est atteinte."""

    code: Literal["QUOTA_DEPASSE"] = "QUOTA_DEPASSE"
    action: ActionQuota
    message: str
    formule: str
    limite: int | None
    utilise: int
    restant: int | None
    renouvellement: date


class DetailFonctionnalite(BaseModel):
    """Détail de l'erreur 403 quand la formule n'inclut pas une fonctionnalité."""

    code: Literal["FONCTIONNALITE_NON_INCLUSE"] = "FONCTIONNALITE_NON_INCLUSE"
    action: Literal["matching"]
    formule: str
    message: str
