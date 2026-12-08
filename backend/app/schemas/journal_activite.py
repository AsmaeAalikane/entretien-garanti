"""Schémas Pydantic pour le journal d'activité."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

StatutJournal = Literal["SUCCES", "ECHEC", "EN_COURS", "AVERTISSEMENT"]


class JournalActiviteCreate(BaseModel):
    """Données requises pour enregistrer une entrée dans le journal."""

    utilisateur_id: str | None = Field(default=None, max_length=50)
    agent_module: str = Field(..., min_length=1, max_length=100)
    type_action: str = Field(..., min_length=1, max_length=100)
    statut: StatutJournal = Field(default="SUCCES")
    description: str = Field(..., min_length=1)
    metadonnees: dict[str, Any] | None = None


class JournalActiviteResponse(BaseModel):
    """Représentation d'une ligne du journal d'activité."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    utilisateur_id: str | None
    agent_module: str
    type_action: str
    statut: str
    description: str
    metadonnees: dict[str, Any] | None
    cree_le: datetime


class JournalActiviteListResponse(BaseModel):
    """Réponse paginée de la consultation du journal d'activité."""

    total: int
    limit: int
    offset: int
    items: list[JournalActiviteResponse]
