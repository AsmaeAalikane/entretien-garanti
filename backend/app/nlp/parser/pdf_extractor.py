from importlib import import_module
import os


def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extrait tout le texte d'un document PDF de manière séquentielle page par page.
    Utilise pdfplumber pour respecter l'ordre de lecture et la disposition spatiale.
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"Fichier PDF introuvable : {pdf_path}")

    text_parts = []
    try:
        pdfplumber = import_module("pdfplumber")
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text and page_text.strip():
                    text_parts.append(page_text.strip())

    except Exception as e:
        raise RuntimeError(f"Erreur lors de la lecture du fichier PDF ({pdf_path}) : {str(e)}")

    return "\n\n".join(text_parts)
