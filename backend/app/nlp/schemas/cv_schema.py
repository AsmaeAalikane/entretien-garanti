from typing import List, Optional
from pydantic import BaseModel, Field

class Experience(BaseModel):
    poste: str = Field(..., description="Intitulé du poste occupé")
    entreprise: Optional[str] = Field(None, description="Nom de l'entreprise")
    duree: Optional[str] = Field(None, description="Durée ou période de l'expérience")

class CandidateProfile(BaseModel):
    domain: str = Field(..., description="Domaine principal (ex: Data Science, Développement Web, IA)")
    nom: Optional[str] = Field(None, description="Nom complet du candidat")
    email: Optional[str] = Field(None, description="Adresse e-mail")
    skills: List[str] = Field(default_factory=list, description="Compétences techniques détectées")
    education: List[str] = Field(default_factory=list, description="Diplômes et formations")
    experience: List[Experience] = Field(default_factory=list, description="Expériences professionnelles")
    languages: List[str] = Field(default_factory=list, description="Langues maîtrisées")