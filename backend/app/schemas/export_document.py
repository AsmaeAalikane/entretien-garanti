"""Entrée validée pour l'export des documents de candidature (E5)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DemandeExportDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contenu: str = Field(..., min_length=1, max_length=50000)
    titre: str = Field(default="candidature", min_length=1, max_length=120)
    format: Literal["pdf", "docx"]

    @field_validator("contenu")
    @classmethod
    def verifier_contenu_non_vide(cls, valeur: str) -> str:
        if not valeur.strip():
            raise ValueError("Le contenu du document ne peut pas être vide.")
        return valeur

    @field_validator("titre")
    @classmethod
    def verifier_titre_non_vide(cls, valeur: str) -> str:
        if not valeur.strip():
            raise ValueError("Le titre du document ne peut pas être vide.")
        return valeur
