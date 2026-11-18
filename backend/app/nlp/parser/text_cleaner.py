import re

def clean_text(raw_text: str) -> str:
    """
    Nettoie le texte brut extrait d'un CV.
    """
    # Remplacer les retours à la ligne multiples par un seul
    text = re.sub(r'\n+', '\n', raw_text)
    # Remplacer les espaces multiples ou tabulations par un espace simple
    text = re.sub(r'[ \t]+', ' ', text)
    # Supprimer les espaces en début et fin de ligne
    lines = [line.strip() for line in text.split('\n')]
    cleaned_text = '\n'.join([line for line in lines if line])
    
    return cleaned_text