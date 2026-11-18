import pdfplumber

def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extrait tout le texte d'un fichier PDF de manière séquentielle.
    """
    text = ""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
    except Exception as e:
        print(f"Erreur lors de la lecture du PDF {pdf_path}: {e}")
    
    return text