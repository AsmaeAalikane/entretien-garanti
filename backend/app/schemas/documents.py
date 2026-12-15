"""Schémas Pydantic pour la génération de lettres et l'adaptation des mots-clés du CV (E4 - Section 4).

Ces schémas définissent :
- les sorties structurées strictes attendues du LLM (`LettreMotivationGeneree`, `AdaptationCV`) ;
- l'enveloppe de résultat traçable (`ResultatGenerationDocument`) destinée aux appelants (E1, E2, E5)
  et au contrôle indépendant de conformité (E6).
"""

from __future__ import annotations

from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _StrictBase(BaseModel):
    """Configuration commune : tout champ inconnu est refusé."""

    model_config = ConfigDict(extra="forbid")


class FaitUtilise(_StrictBase):
    """Affirmation factuelle utilisée dans la lettre, reliée à sa source exacte."""

    fait: str = Field(..., min_length=1, description="Fait précis utilisé dans la lettre")
    origine: Literal["profil", "offre"] = Field(
        ..., description="Provenance du fait : 'profil' (candidat) ou 'offre' (entreprise/poste)"
    )
    source: str = Field(
        ...,
        min_length=1,
        description="Chemin exact dans le profil ou l'offre (ex. experiences[0].realisations[0], nom_entreprise)",
    )


class LettreMotivationGeneree(_StrictBase):
    """Sortie JSON structurée d'une lettre de motivation personnalisée."""

    objet: str = Field(..., min_length=1, description="Objet de la lettre de motivation")
    salutation: str = Field(..., min_length=1, description="Formule d'appel")
    corps: list[str] = Field(
        ...,
        min_length=2,
        max_length=4,
        description="Paragraphes du corps de la lettre (2 à 4 paragraphes)",
    )
    formule_politesse: str = Field(..., min_length=1, description="Formule de politesse finale")
    faits_utilises: list[FaitUtilise] = Field(
        ...,
        min_length=1,
        description="Liste des faits utilisés avec leur origine ('profil' ou 'offre') et chemin source",
    )

    @field_validator("corps")
    @classmethod
    def _verifier_paragraphes_non_vides(cls, valeur: list[str]) -> list[str]:
        nettoyes = [p.strip() for p in valeur if p and p.strip()]
        if not 2 <= len(nettoyes) <= 4:
            raise ValueError("Le corps de la lettre doit contenir entre 2 et 4 paragraphes non vides.")
        return nettoyes


class MotCleMisEnAvant(_StrictBase):
    """Mot-clé pertinent du profil mis en avant pour l'offre, avec sa source exacte."""

    mot_cle: str = Field(..., min_length=1, description="Mot-clé issu du profil du candidat")
    source: str = Field(
        ...,
        min_length=1,
        description="Chemin exact dans le profil (ex. competences.outils[2], experiences[0].technologies[0])",
    )


class CompetencesReordonnees(_StrictBase):
    """Compétences du profil réordonnées par pertinence, en conservant les 3 catégories d'origine."""

    techniques: list[str] = Field(...)
    outils: list[str] = Field(...)
    transversales: list[str] = Field(...)


class AdaptationCV(_StrictBase):
    """Sortie JSON structurée pour l'adaptation des mots-clés du CV à une offre."""

    mots_cles_mis_en_avant: list[MotCleMisEnAvant] = Field(...)
    competences_reordonnees: CompetencesReordonnees


class MetadonneesLLM(BaseModel):
    """Métadonnées d'exécution LLM réellement observées (aucune donnée personnelle)."""

    fournisseur: str
    modele: str
    duree_s: Optional[float] = None
    duree_ms: Optional[int] = None
    tentatives_generation: int = 1
    tentatives_json: int = 1
    tentatives_correction_semantique: int = 0
    requetes_http_totales: int = 0
    tokens_prompt: Optional[int] = None
    tokens_generes: Optional[int] = None
    cache_hits: int = 0
    cache_misses: int = 0
    cout_estime_usd: Optional[float] = None


class ResultatGenerationDocument(BaseModel):
    """Résultat complet, validé et traçable renvoyé par le service E4."""

    type_document: Literal["lettre_motivation", "adaptation_cv"]
    contenu: Union[LettreMotivationGeneree, AdaptationCV]
    texte_final: Optional[str] = None
    valide: bool = True
    avertissements: list[str] = Field(default_factory=list)
    corrections: list[dict[str, str]] = Field(default_factory=list)
    metadonnees_llm: MetadonneesLLM
