"""Import du CV : extraction du texte, analyse en ProfilCV, enregistrement du profil."""

import os
import tempfile
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import Profil, Utilisateur
from app.nlp.parser.docx_extractor import extract_text_from_docx
from app.nlp.parser.pdf_extractor import extract_text_from_pdf
from app.nlp.parser.text_cleaner import SEUIL_MIN_CARACTERES, check_extraction_quality, clean_text
from app.nlp.schemas.cv_schema import ParsedCVSchema
from app.schemas.cv import ProfilCV
from app.services.llm_client import ErreurLLM, ErreurSortieInvalide, generer_json
from app.services.profil_manager import remplacer_donnees_profil

router = APIRouter(prefix="/cv", tags=["CV"])

TAILLE_MAX_MO = 10
TAILLE_MAX_OCTETS = TAILLE_MAX_MO * 1024 * 1024
EXTRACTEURS = {
    ".pdf": (extract_text_from_pdf, "pdfplumber", "bloc_page"),
    ".docx": (extract_text_from_docx, "python-docx", "paragraphe_par_paragraphe"),
}


def _erreur(code: int, message: str) -> HTTPException:
    return HTTPException(status_code=code, detail=message)


def _extraire_texte(contenu: bytes, extension: str) -> str:
    """Écrit le fichier dans un dossier temporaire, le lit puis le supprime."""
    extraire = EXTRACTEURS[extension][0]
    descripteur, chemin = tempfile.mkstemp(suffix=extension)
    try:
        with os.fdopen(descripteur, "wb") as fichier:
            fichier.write(contenu)
        return extraire(chemin)
    finally:
        os.remove(chemin)


def _profil_en_reponse(profil: Profil) -> dict:
    return {
        "cv_id": profil.cv_id,
        "statut_parsing": profil.statut_parsing,
        "avertissements": (profil.metadata_ingestion or {}).get("avertissements", []),
        "profil": profil.profil,
        "date_mise_a_jour": profil.date_mise_a_jour,
    }


@router.post("/upload")
def importer_cv(
    fichier: UploadFile = File(...),
    db: Session = Depends(get_db),
    utilisateur: Utilisateur = Depends(get_current_user),
) -> dict:
    """Analyse un CV PDF ou DOCX et remplace le profil de l'utilisateur connecté."""
    nom = os.path.basename(fichier.filename or "cv")
    extension = os.path.splitext(nom)[1].lower()
    if extension not in EXTRACTEURS:
        raise _erreur(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Format non supporté : envoyez un fichier PDF ou DOCX.")

    contenu = fichier.file.read(TAILLE_MAX_OCTETS + 1)
    if len(contenu) > TAILLE_MAX_OCTETS:
        raise _erreur(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"Le fichier dépasse {TAILLE_MAX_MO} Mo.")
    if not contenu:
        raise _erreur(status.HTTP_422_UNPROCESSABLE_ENTITY, "Le fichier est vide.")

    try:
        texte = clean_text(_extraire_texte(contenu, extension))
    except Exception as erreur:
        raise _erreur(status.HTTP_422_UNPROCESSABLE_ENTITY, "Impossible de lire ce fichier.") from erreur

    illisible, avertissements = check_extraction_quality(texte)
    if illisible:
        raise _erreur(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Texte trop court (moins de {SEUIL_MIN_CARACTERES} caractères) : le CV est peut-être une image scannée.",
        )

    noms_connus = [f"{utilisateur.prenom} {utilisateur.nom}".strip()]
    try:
        resultat = generer_json(None, texte, ProfilCV, noms_connus=noms_connus, tache="extraction_cv")
    except ErreurSortieInvalide as erreur:
        raise _erreur(status.HTTP_422_UNPROCESSABLE_ENTITY, "L'analyse du CV n'a pas abouti. Réessayez.") from erreur
    except ErreurLLM as erreur:
        raise _erreur(status.HTTP_503_SERVICE_UNAVAILABLE, str(erreur)) from erreur

    _, moteur, mode = EXTRACTEURS[extension]
    cv = ParsedCVSchema(
        cv_id=f"CV-{uuid.uuid4().hex[:12]}",
        user_id=utilisateur.id_utilisateur,
        statut_parsing="SUCCES_AVEC_AVERTISSEMENTS" if avertissements else "SUCCES",
        metadata_ingestion={
            "nom_fichier_original": nom,
            "extension_fichier": extension,
            "taille_octets": len(contenu),
            "taille_mo": round(len(contenu) / (1024 * 1024), 2),
            "date_traitement": datetime.now(timezone.utc).isoformat(),
            "moteur_extraction": moteur,
            "mode_extraction": mode,
            "longueur_texte_extrait": len(texte),
            "score_confiance_extraction": 1.0 if not avertissements else 0.8,
            "langue_detectee": resultat.objet.langue_cv or "fr",
            "avertissements": avertissements,
        },
        profil=resultat.objet,
        texte_brut_nettoye=texte,
    )
    donnees = cv.model_dump(mode="json")

    profil = db.scalar(select(Profil).where(Profil.id_utilisateur == utilisateur.id_utilisateur))
    if profil is None:
        profil = Profil(id_utilisateur=utilisateur.id_utilisateur)
        db.add(profil)
        db.flush()
    remplacer_donnees_profil(db, profil, donnees)
    profil.cv_id = donnees["cv_id"]
    profil.statut_parsing = donnees["statut_parsing"]
    profil.erreur = None
    profil.texte_brut_nettoye = texte
    db.commit()
    db.refresh(profil)
    return _profil_en_reponse(profil)


@router.get("/profil")
def lire_profil(
    db: Session = Depends(get_db),
    utilisateur: Utilisateur = Depends(get_current_user),
) -> dict:
    """Renvoie le profil CV enregistré de l'utilisateur connecté."""
    profil = db.scalar(select(Profil).where(Profil.id_utilisateur == utilisateur.id_utilisateur))
    if profil is None or not profil.profil:
        raise _erreur(status.HTTP_404_NOT_FOUND, "Aucun profil CV n'est enregistré pour cet utilisateur.")
    return _profil_en_reponse(profil)
