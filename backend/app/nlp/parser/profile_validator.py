"""
Coordinateur et validateur du pipeline de parsing de CV (Semaine 2).
Relie l'extraction, le nettoyage, l'analyse et la validation Pydantic.
"""
import os
import uuid
from datetime import datetime
from backend.app.nlp.parser.pdf_extractor import extract_text_from_pdf
from backend.app.nlp.parser.docx_extractor import extract_text_from_docx
from backend.app.nlp.parser.text_cleaner import clean_text, check_extraction_quality
from backend.app.nlp.parser.cv_analyzer import analyze_cv_text
from backend.app.nlp.schemas.cv_schema import ParsedCVSchema

# Limite maximale définie en Semaine 1 (10 Mo)
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024


def parse_cv(file_path: str, user_id: str = "USR-001") -> ParsedCVSchema:
    """
    Fonction principale d'ingestion de CV :
    Prend le chemin d'un CV (.pdf ou .docx), extrait et analyse son contenu,
    et retourne un objet ParsedCVSchema validé.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Le fichier CV est introuvable : {file_path}")

    # 1. Vérification de la taille maximale (10 Mo)
    file_size = os.path.getsize(file_path)
    if file_size > MAX_FILE_SIZE_BYTES:
        raise ValueError("413 Payload Too Large : Le fichier dépasse la taille maximale autorisée de 10 Mo.")

    # 2. Extraction du texte selon le format
    nom_fichier = os.path.basename(file_path)
    ext = os.path.splitext(file_path)[1].lower()

    if ext == '.pdf':
        raw_text = extract_text_from_pdf(file_path)
        moteur = "pdfplumber"
        mode_ext = "bloc_page"
    elif ext in ['.docx', '.doc']:
        raw_text = extract_text_from_docx(file_path)
        moteur = "python-docx"
        mode_ext = "paragraphe_par_paragraphe"
    else:
        raise ValueError(f"Format de fichier non supporté : '{ext}'. Seuls .pdf et .docx sont acceptés.")

    # 3. Nettoyage du texte et contrôle qualité
    cleaned_text = clean_text(raw_text)
    est_scanne, avertissements = check_extraction_quality(cleaned_text)

    # 4. Extraction et structuration des entités
    entities = analyze_cv_text(cleaned_text)

    # 5. Construction des métadonnées d'ingestion
    metadata = {
        "nom_fichier_original": nom_fichier,
        "extension_fichier": ext,
        "taille_octets": file_size,
        "taille_mo": round(file_size / (1024 * 1024), 2),
        "limite_taille_mo_max": 10,
        "encodage": "UTF-8",
        "date_traitement": datetime.utcnow().isoformat() + "Z",
        "moteur_extraction": moteur,
        "mode_extraction": mode_ext,
        "nettoyage_regex_applique": True,
        "longueur_texte_extrait": len(cleaned_text),
        "seuil_min_caracteres": 50,
        "est_cv_image_non_parsable": est_scanne,
        "langue_detectee": "fr",
        "score_confiance_extraction": 0.92 if not est_scanne else 0.10,
        "avertissements": avertissements
    }

    # 6. Détermination du statut global
    if est_scanne:
        statut = "ERREUR"
        erreur_msg = "CV_IMAGE_NON_PARSABLE : Moins de 50 caractères détectés. Veuillez fournir un document textuel natif."
    elif avertissements:
        statut = "SUCCES_AVEC_AVERTISSEMENTS"
        erreur_msg = None
    else:
        statut = "SUCCES"
        erreur_msg = None

    # 7. Assemblage final et validation Pydantic
    payload = {
        "cv_id": f"CV-2026-{uuid.uuid4().hex[:4].upper()}",
        "user_id": user_id,
        "statut_parsing": statut,
        "erreur": erreur_msg,
        "metadata_ingestion": metadata,
        "identite_contact": entities["identite_contact"],
        "resume_profil": entities["resume_profil"],
        "competences": entities["competences"],
        "experiences": entities["experiences"],
        "formations": entities["formations"],
        "projets": entities["projets"],
        "certifications": entities["certifications"],
        "texte_brut_nettoye": cleaned_text
    }

    return ParsedCVSchema(**payload)
