"""Exporte les modèles pour enregistrer toutes les tables dans Base.metadata."""

from app.models.candidature import Candidature
from app.models.formule import Formule
from app.models.matching_resultat import MatchingResultat
from app.models.offre import Offre
from app.models.profil import Profil
from app.models.utilisateur import Utilisateur
from app.models.utilisation_formule import UtilisationFormule

__all__ = [
    "Candidature",
    "Formule",
    "MatchingResultat",
    "Offre",
    "Profil",
    "Utilisateur",
    "UtilisationFormule",
]