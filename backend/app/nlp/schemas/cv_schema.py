"""Schéma du CV analysé, tel qu'il est stocké : une enveloppe technique autour du profil.

Deux parties :
- l'enveloppe, remplie par le code (ingestion et API) : identifiants, statut, métadonnées
  du fichier, texte nettoyé ;
- le contenu du CV, ``profil`` : un ``ProfilCV`` (app/schemas/cv.py), rempli par le LLM puis
  vérifié par les contrôles anti-invention. Le contenu n'est décrit qu'à cet endroit.

Le LLM ne reçoit jamais l'enveloppe : il ne peut donc ni connaître ni inventer cv_id,
user_id ou les métadonnées du fichier.
Table correspondante : ``profils`` (app/models/profil.py), mêmes noms de champs, sauf
user_id -> id_utilisateur. Documentation : docs/SPECIFICATIONS_PARSEUR_CV.md.
"""

from typing import List, Literal, Optional, Union
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict, model_validator

from app.schemas.cv import ProfilCV

# Mêmes valeurs que la contrainte ck_profils_statut_parsing de la table profils.
StatutParsing = Literal["SUCCES", "SUCCES_AVEC_AVERTISSEMENTS", "ECHEC"]


# --- Bloc Métadonnées d'Ingestion ---
class MetadataIngestion(BaseModel):
    """Métadonnées techniques sur l'extraction du document"""
    nom_fichier_original: str
    extension_fichier: str
    taille_octets: int
    taille_mo: float
    limite_taille_mo_max: int = 10
    encodage: str = "UTF-8"
    date_traitement: Union[datetime, str]
    moteur_extraction: str  # 'python-docx' ou 'pdfplumber'
    mode_extraction: str    # 'paragraphe_par_paragraphe', 'bloc_page'
    nettoyage_regex_applique: bool = True
    longueur_texte_extrait: int
    seuil_min_caracteres: int = 50
    est_cv_image_non_parsable: bool = False
    langue_detectee: str = "fr"
    score_confiance_extraction: float = Field(..., ge=0.0, le=1.0)
    avertissements: List[str] = Field(default_factory=list)


# --- Modèle Racine du CV Parsé (enveloppe) ---
class ParsedCVSchema(BaseModel):
    """
    CV analysé : enveloppe technique + contenu (``profil``).
    Utilisé par le parseur, la persistance SQL et le matching IA.
    """
    cv_id: str = Field(..., description="Identifiant unique du CV")
    user_id: str = Field(..., description="Identifiant du compte utilisateur")
    statut_parsing: StatutParsing = Field(
        ..., description="'SUCCES' | 'SUCCES_AVEC_AVERTISSEMENTS' | 'ECHEC'")
    erreur: Optional[str] = None

    metadata_ingestion: MetadataIngestion
    profil: Optional[ProfilCV] = Field(
        None, description="Contenu du CV (ProfilCV), rempli par le LLM ; null seulement si ECHEC")

    texte_brut_nettoye: str

    model_config = ConfigDict(populate_by_name=True)

    @model_validator(mode="after")
    def _verifier_profil_selon_statut(self) -> "ParsedCVSchema":
        """Un CV analysé avec succès a toujours un profil."""
        if self.statut_parsing != "ECHEC" and self.profil is None:
            raise ValueError("statut SUCCES ou SUCCES_AVEC_AVERTISSEMENTS : le profil est obligatoire")
        return self


# Alias rétrocompatible pour profile_validator.py
CandidateProfile = ParsedCVSchema
