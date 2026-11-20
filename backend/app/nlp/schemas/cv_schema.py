from typing import List, Optional, Union
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


# --- 1. Bloc Liens & Identité ---
class LiensContact(BaseModel):
    """Liens professionnels du candidat"""
    linkedin: Optional[str] = None
    github: Optional[str] = None
    portfolio: Optional[str] = None


class IdentiteContact(BaseModel):
    """Informations personnelles et coordonnées"""
    nom_complet: Optional[str] = None
    prenom: Optional[str] = None
    nom: Optional[str] = None
    email: Optional[str] = None
    telephone: Optional[str] = None
    ville: Optional[str] = None
    pays: Optional[str] = "Maroc"
    mobilite: List[str] = Field(default_factory=list)
    liens: LiensContact = Field(default_factory=LiensContact)


# --- 2. Bloc Métadonnées d'Ingestion ---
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


# --- 3. Bloc Résumé Profil ---
class ResumeProfil(BaseModel):
    """Synthèse du profil candidat"""
    titre_cible: Optional[str] = None
    accroche: Optional[str] = None
    annees_experience_estimees: Optional[float] = 0.0


# --- 4. Bloc Compétences & Langues ---
class LangueItem(BaseModel):
    """Langues maîtrisées et niveaux"""
    langue: str
    niveau: str  # 'Natif', 'Courant', 'Professionnel', 'Intermédiaire', 'Notions'


class Competences(BaseModel):
    """Compétences pour le moteur de matching"""
    techniques_hard_skills: List[str] = Field(default_factory=list)
    outils_plateformes: List[str] = Field(default_factory=list)
    soft_skills: List[str] = Field(default_factory=list)
    langues: List[LangueItem] = Field(default_factory=list)


# --- 5. Bloc Expériences Professionnelles ---
class ExperienceItem(BaseModel):
    """Expériences professionnelles"""
    poste: str
    entreprise: Optional[str] = None
    secteur: Optional[str] = None
    ville: Optional[str] = None
    date_debut: Optional[str] = None  # Format 'YYYY-MM'
    date_fin: Optional[str] = None
    en_cours: bool = False
    missions: List[str] = Field(default_factory=list)
    technologies_utilisees: List[str] = Field(default_factory=list)


# Alias rétrocompatible pour le code existant
Experience = ExperienceItem


# --- 6. Bloc Formations Académiques ---
class FormationItem(BaseModel):
    """Formation ou diplôme académique"""
    diplome: str
    etablissement: Optional[str] = None
    ville: Optional[str] = None
    date_debut: Optional[str] = None
    date_fin: Optional[str] = None
    en_cours: bool = False
    mention: Optional[str] = None


# --- 7. Blocs Projets & Certifications ---
class ProjetItem(BaseModel):
    """Projet technique significatif."""
    titre: str
    contexte: Optional[str] = None  # 'Projet académique', 'Projet personnel'
    description: Optional[str] = None
    technologies: List[str] = Field(default_factory=list)


class CertificationItem(BaseModel):
    """Certification professionnelle obtenue."""
    intitule: str
    organisme: Optional[str] = None
    date_obtention: Optional[str] = None


# --- 8. Modèle Racine du CV Parsé ---
class ParsedCVSchema(BaseModel):
    """
    Structure complète du CV après extraction et validation.
    Utilisé par le parseur, la persistance SQL et le matching IA.
    """
    cv_id: str = Field(..., description="Identifiant unique du CV")
    user_id: str = Field(..., description="Identifiant du compte utilisateur")
    statut_parsing: str = Field(..., description="'SUCCES' | 'SUCCES_AVEC_AVERTISSEMENTS' | 'ERREUR'")
    erreur: Optional[str] = None

    metadata_ingestion: MetadataIngestion
    identite_contact: IdentiteContact
    resume_profil: ResumeProfil
    competences: Competences
    experiences: List[ExperienceItem] = Field(default_factory=list)
    formations: List[FormationItem] = Field(default_factory=list)
    projets: List[ProjetItem] = Field(default_factory=list)
    certifications: List[CertificationItem] = Field(default_factory=list)

    texte_brut_nettoye: str

    model_config = ConfigDict(populate_by_name=True)


# Alias rétrocompatible pour profile_validator.py et cv_analyzer.py
CandidateProfile = ParsedCVSchema
