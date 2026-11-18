from docx import Document

def extract_text_from_docx(docx_path: str) -> str:
    """
    Extrait tout le texte d'un fichier Word .docx.
    """
    text = ""
    try:
        doc = Document(docx_path)
        for paragraph in doc.paragraphs:
            if paragraph.text.strip():
                text += paragraph.text + "\n"
    except Exception as e:
        print(f"Erreur lors de la lecture du DOCX {docx_path}: {e}")
        
    return text