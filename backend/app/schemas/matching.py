"""Résultat du matching entre un profil CV et une offre (rôle E4, version 1.0).

Produit par ``services/matching.py``, sans modèle de langage. Ne contient aucune
donnée personnelle : seulement des compétences, des booléens et des scores.
L'identifiant du CV n'est pas ici : l'API (E1) l'ajoute elle-même.
Documentation : docs/ia/matching.md.
"""

from __future__ import annotations

from datetime import date
from typing import Any
from typing import Optional, Union

from pydantic import BaseModel, Field


class ResultatMatching(BaseModel):
    """Compatibilité d'une offre avec un profil, calculée entièrement par le code."""

    offre_id: Optional[Union[int, str]] = Field(
        None, description="id_offre de l'offre, recopié tel quel : texte (NormalizedOffer) ou entier (base)")
    score: int = Field(..., ge=0, le=100, description="Score de 0 à 100 tiré du cosinus")
    cosinus: Optional[float] = Field(
        None, description="Similarité cosinus brute ; null si l'offre n'a pas de texte exploitable")
    competences_communes: list[str] = Field(
        default_factory=list, description="Compétences exigées par l'offre et présentes dans le profil")
    competences_manquantes: list[str] = Field(
        default_factory=list, description="Compétences exigées par l'offre et absentes du profil")
    competences_souhaitees_communes: list[str] = Field(
        default_factory=list, description="Compétences souhaitées par l'offre et présentes dans le profil")
    ville_correspond: Optional[bool] = Field(
        None, description="Ville de l'offre = ville ou mobilité du profil ; null si inconnu")
    explication: str = Field(..., description="Phrase en français simple, écrite à partir des faits ci-dessus")


class OffreRecommandee(BaseModel):
    """Offre persistée recommandée pour le profil connecté."""

    id_matching: int
    id_offre: int
    titre: str
    entreprise: str
    ville: str | None
    type_contrat: str | None
    mode_travail: str | None
    date_limite: date | None
    url: str
    score_matching: float
    explication_score: str | None
    details: dict[str, Any] | None
    deja_candidat: bool


class ReponseRecommandations(BaseModel):
    """Résultats paginés de la consultation des recommandations."""

    total: int
    limit: int
    offset: int
    items: list[OffreRecommandee]
    message: str | None = None
