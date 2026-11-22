"""Schémas Pydantic du profil CV structuré (version 1.0).

À quoi sert ce fichier : définir le format JSON exact que le LLM doit produire
quand il structure le texte d'un CV. Le même schéma sert :
- à forcer la sortie du LLM (paramètre ``format`` d'Ollama, ou schéma adapté
  pour Gemini par ``services/llm_client.py``) ;
- à valider la réponse du LLM (Pydantic rejette tout JSON non conforme) ;
- de référence pour la base de données (E3), l'API (E1) et l'affichage (E2).

Règles de conception (détail dans docs/ia/schemas-json.md) :
- aucun champ obligatoire : une information absente vaut ``null`` ou ``[]`` ;
- le LLM recopie, il n'invente rien et ne calcule rien ;
- listes fermées (Literal) pour le type de contrat, le niveau de langue
  et le niveau de formation ;
- dates au format "AAAA-MM" (ou "AAAA" si le mois n'est pas écrit dans le CV) ;
- profondeur maximale : 3 niveaux ;
- champs inconnus interdits (``extra="forbid"``) ;
- ``schema_version`` est rempli par le code, jamais par le LLM.
"""

from __future__ import annotations

import copy
from typing import Annotated, Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"

# Date "AAAA-MM" (ex. 2025-07). "AAAA" seul est accepté quand le CV
# n'indique pas le mois : on ne veut pas que le LLM invente un mois.
DateCV = Annotated[
    str,
    Field(pattern=r"^\d{4}(-(0[1-9]|1[0-2]))?$", examples=["2025-07", "2023"]),
]

TypeContrat = Literal["stage", "cdi", "cdd", "alternance", "freelance", "benevolat", "autre"]
NiveauLangue = Literal["A1", "A2", "B1", "B2", "C1", "C2", "natif"]
NiveauFormation = Literal["Bac", "Bac+2", "Bac+3", "Bac+5", "Doctorat", "autre"]


class _Base(BaseModel):
    """Configuration commune : aucun champ inconnu n'est accepté."""

    model_config = ConfigDict(extra="forbid")


class Liens(_Base):
    """Liens publics cités dans le CV (recopiés tels quels)."""

    linkedin: Optional[str] = None
    github: Optional[str] = None
    portfolio: Optional[str] = None


class Identite(_Base):
    """Coordonnées du candidat. Séparées du reste pour pouvoir les anonymiser.

    Minimisation des données : pas de date de naissance, de nationalité,
    de situation familiale ni de photo, même si le CV les contient.
    """

    nom_complet: Optional[str] = None
    email: Optional[str] = None
    telephone: Optional[str] = None
    ville: Optional[str] = None
    pays: Optional[str] = None
    liens: Optional[Liens] = None


class Competences(_Base):
    """Compétences citées explicitement dans le CV. Jamais déduites."""

    techniques: list[str] = Field(default_factory=list)
    outils: list[str] = Field(default_factory=list)
    transversales: list[str] = Field(default_factory=list)


class _Periode(_Base):
    """Contrôle commun aux expériences et aux formations (pas de champ ici).

    Important : l'ordre des champs du schéma JSON est l'ordre imposé au LLM
    par ``format``. Un champ optionnel placé avant un champ déjà écrit ne peut
    plus être produit. Les champs sont donc déclarés dans chaque classe, dans
    le même ordre que le gabarit du prompt (vérifié par verifier_schema_cv.py).
    """

    @model_validator(mode="after")
    def _verifier_en_cours(self) -> "_Periode":
        """Un élément en cours n'a pas de date de fin."""
        if getattr(self, "en_cours", None) is True and getattr(self, "date_fin", None) is not None:
            raise ValueError("en_cours=true impose date_fin=null")
        return self


class Experience(_Periode):
    """Une expérience professionnelle. Missions et réalisations recopiées du CV."""

    poste: Optional[str] = None
    entreprise: Optional[str] = None
    lieu: Optional[str] = None
    type_contrat: Optional[TypeContrat] = None
    date_debut: Optional[DateCV] = None
    date_fin: Optional[DateCV] = None
    en_cours: Optional[bool] = None
    missions: list[str] = Field(default_factory=list)
    realisations: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)


class Formation(_Periode):
    """Un diplôme ou une formation suivie."""

    diplome: Optional[str] = None
    niveau: Optional[NiveauFormation] = None
    etablissement: Optional[str] = None
    domaine: Optional[str] = None
    lieu: Optional[str] = None
    date_debut: Optional[DateCV] = None
    date_fin: Optional[DateCV] = None
    en_cours: Optional[bool] = None
    mention: Optional[str] = None


class Projet(_Base):
    """Un projet cité dans le CV. La description est recopiée, jamais enrichie."""

    nom: Optional[str] = None
    description: Optional[str] = None
    technologies: list[str] = Field(default_factory=list)
    lien: Optional[str] = None
    date: Optional[DateCV] = None


class Certification(_Base):
    """Une certification citée dans le CV."""

    nom: Optional[str] = None
    organisme: Optional[str] = None
    date: Optional[DateCV] = None


class Langue(_Base):
    """Une langue et son niveau (null si le CV n'indique pas de niveau clair)."""

    langue: Optional[str] = None
    niveau: Optional[NiveauLangue] = None


class InformationsPratiques(_Base):
    """Informations pratiques utiles à la candidature."""

    permis_conduire: Optional[str] = None
    mobilite: Optional[str] = None
    disponibilite: Optional[str] = None


class ProfilCV(_Base):
    """Profil CV complet, version 1.0.

    ``titre_profil`` et ``resume`` sont recopiés du CV s'ils existent,
    sinon ``null`` : le LLM ne les rédige jamais.
    Les années d'expérience ne sont pas stockées ici : le code les calcule
    à partir des dates.
    """

    schema_version: str = SCHEMA_VERSION
    langue_cv: Optional[str] = Field(default=None, pattern=r"^[a-z]{2}$", examples=["fr", "en"])
    identite: Optional[Identite] = None
    titre_profil: Optional[str] = None
    resume: Optional[str] = None
    competences: Optional[Competences] = None
    experiences: list[Experience] = Field(default_factory=list)
    formations: list[Formation] = Field(default_factory=list)
    projets: list[Projet] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    langues: list[Langue] = Field(default_factory=list)
    informations_pratiques: Optional[InformationsPratiques] = None
    centres_interet: list[str] = Field(default_factory=list)


def schema_pour_llm() -> dict[str, Any]:
    """Schéma JSON à passer au paramètre ``format`` d'Ollama.

    Identique à ``ProfilCV.model_json_schema()``, sans ``schema_version`` :
    ce champ est rempli par le code. Moins de champs = moins de tokens générés.
    """
    schema = copy.deepcopy(ProfilCV.model_json_schema())
    schema["properties"].pop("schema_version", None)
    if "required" in schema:
        schema["required"] = [c for c in schema["required"] if c != "schema_version"]
    return schema


def valider_sortie_llm(texte_json: str) -> ProfilCV:
    """Valide la réponse brute du LLM et ajoute la version du schéma.

    Lève ``pydantic.ValidationError`` si le JSON est invalide ou non conforme.
    """
    profil = ProfilCV.model_validate_json(texte_json)
    profil.schema_version = SCHEMA_VERSION
    return profil
