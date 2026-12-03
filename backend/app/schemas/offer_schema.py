from typing import List, Optional, Union
from datetime import datetime, date, timezone
from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class NormalizedOffer(BaseModel):
    # 1. Identifiants & Traçabilité
    id_offre: str = Field(
        ...,
        validation_alias=AliasChoices("id_offre", "reference_externe"),
        description="Identifiant unique de l'offre",
    )
    hash_dedup: Optional[str] = Field(None, description="Empreinte SHA-256 pour éviter les doublons")
    source: str = Field(..., description="Origine (ex: 'Linkedin')")
    url_source: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("url_source", "url"),
        description="URL source de l'annonce",
    )
    date_publication: Optional[Union[date, str]] = Field(None, description="Date de publication (YYYY-MM-DD)")
    date_collecte: Optional[Union[datetime, str]] = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="Date et heure de collecte ISO-8601"
    )

    # 2. Informations Poste & Entreprise
    titre_poste: str = Field(
        ...,
        validation_alias=AliasChoices("titre_poste", "titre"),
        description="Intitulé normalisé du poste",
    )
    nom_entreprise: str = Field(
        ...,
        validation_alias=AliasChoices("nom_entreprise", "entreprise"),
        description="Nom de l'entreprise recruteuse",
    )
    secteur: Optional[str] = Field(None, description="Secteur d'activité")
    ville: str = Field("Casablanca", description="Ville du poste")
    mode_travail: Optional[str] = Field("non_specifie", description="'presentiel' | 'hybride' | 'teletravail' | 'non_specifie'")
    type_contrat: str = Field("CDI", description="Type de contrat ('CDI', 'CDD', 'Stage', 'Freelance')")

    # 3. Contenu
    description_texte: str = Field(
        ...,
        validation_alias=AliasChoices("description_texte", "description"),
        description="Texte complet de description de l'offre",
    )

    # 4. Critères pour le Moteur de Matching IA (E4)
    competences_exigees: List[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices(
            "competences_exigees", "competences_demandees"
        ),
        description="Compétences obligatoires requises",
    )
    competences_souhaitees: List[str] = Field(default_factory=list, description="Compétences souhaitées ou bonus")
    niveau_experience: Optional[str] = Field(
        "Junior",
        validation_alias=AliasChoices("niveau_experience", "experience_demandee"),
        description="Niveau d'expérience ('Junior', 'Confirmé', 'Senior')",
    )
    annees_experience_min: Optional[int] = Field(0, description="Années d'expérience minimum requises")
    langues_exigees: List[str] = Field(default_factory=list, description="Langues requises (ex: ['Français', 'Anglais'])")

    model_config = ConfigDict(populate_by_name=True)


class OfferResponse(NormalizedOffer):
    """Schéma de retour d'une offre après persistance en base SQL (E3)."""
    id: Optional[int] = Field(None, description="Clé primaire générée par la base de données")


class OfferFilter(BaseModel):
    mot_cle: Optional[str] = Field(None, description="Recherche par mot-clé dans le titre ou les compétences")
    ville: Optional[str] = Field(None, description="Filtrer par ville")
    type_contrat: Optional[str] = Field(None, description="Filtrer par type de contrat (CDI, Stage...)")
    mode_travail: Optional[str] = Field(None, description="Filtrer par mode de travail")
    experience_max: Optional[int] = Field(None, ge=0, description="Filtrer par années d'expérience max")
    limite: int = Field(20, ge=1, le=100, description="Nombre de résultats par page")
    page: int = Field(1, ge=1, description="Numéro de page")
