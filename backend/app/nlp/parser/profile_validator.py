import os
from backend.app.nlp.parser.pdf_extractor import extract_text_from_pdf
from backend.app.nlp.parser.docx_extractor import extract_text_from_docx
from backend.app.nlp.parser.text_cleaner import clean_text
from backend.app.nlp.parser.cv_analyzer import analyze_cv_text
from backend.app.nlp.schemas.cv_schema import CandidateProfile

def parse_cv(file_path: str) -> CandidateProfile:
    """
    Fonction principale : Prend un CV en entrée, l'extrait, l'analyse
    et retourne un profil validé sous forme d'objet Pydantic.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Le fichier {file_path} est introuvable.")
    
    ext = os.path.splitext(file_path)[1].lower()
    if ext == '.pdf':
        raw_text = extract_text_from_pdf(file_path)
    elif ext in ['.docx', '.doc']:
        raw_text = extract_text_from_docx(file_path)
    else:
        raise ValueError(f"Format de fichier non supporté : {ext}")
        
    cleaned_text = clean_text(raw_text)
    raw_profile_dict = analyze_cv_text(cleaned_text)
    
    validated_profile = CandidateProfile(**raw_profile_dict)
    return validated_profile