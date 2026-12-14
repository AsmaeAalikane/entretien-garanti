import re
from typing import Tuple, List

# Seuil défini dans les spécifications de la Semaine 1 (docs/SPECIFICATIONS_PARSEUR_CV.md)
SEUIL_MIN_CARACTERES = 50

# Puces et symboles graphiques exotiques à nettoyer
BULLET_PATTERNS = r'[•➢★✔▸⁃▪●■◆▶►\*\t]'


def clean_text(raw_text: str) -> str:
    """
    Nettoie le texte brut extrait d'un CV :
    - Élimine les puces et symboles graphiques non textuels
    - Compacte les espaces horizontaux multiples
    - Réduit les sauts de ligne consécutifs
    - Supprime les espaces inutiles en bordure de lignes
    """
    if not raw_text:
        return ""

    # 1. Remplacer les puces exotiques par un espace simple
    text = re.sub(BULLET_PATTERNS, ' ', raw_text)

    # 2. Remplacer les espaces multiples horizontaux par un espace unique
    text = re.sub(r'[ ]{2,}', ' ', text)

    # 3. Réduire les sauts de ligne multiples consécutifs
    text = re.sub(r'\n{2,}', '\n', text)

    # 4. Nettoyer les espaces en début et fin de chaque ligne
    lines = [line.strip() for line in text.split('\n')]
    cleaned_lines = [line for line in lines if line]

    return '\n'.join(cleaned_lines)


def check_extraction_quality(cleaned_text: str) -> Tuple[bool, List[str]]:
    """
    Contrôle qualité initial du document :
    Vérifie si le document est exploitable ou s'il s'agit d'un PDF scanné (image sans texte).
    Retourne : (est_cv_image_non_parsable, avertissements)
    """
    longueur = len(cleaned_text)
    avertissements = []

    if longueur < SEUIL_MIN_CARACTERES:
        avertissements.append("CV_IMAGE_NON_PARSABLE")
        return True, avertissements

    return False, avertissements