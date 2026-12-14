"""
Suite de tests unitaires pour le pipeline d'ingestion (Semaines 1 & 2).
Vérifie le nettoyeur, l'analyseur d'entités, le validateur Pydantic et le schéma d'offres.
"""
import pytest
from backend.app.nlp.parser.text_cleaner import clean_text, check_extraction_quality
from backend.app.nlp.parser.cv_analyzer import (
    extract_contact,
    extract_skills_and_languages,
    extract_experiences,
    extract_formations,
    analyze_cv_text
)
from backend.app.nlp.schemas.cv_schema import ParsedCVSchema
from backend.app.schemas.offer_schema import NormalizedOffer
from backend.app.nlp.parser.profile_validator import parse_cv


# --- Données de test fictives mais réalistes ---
SAMPLE_CV_TEXT = """
Youssef El Mansouri
Email: youssef.elmansouri@example.com | Tel: +212 6 00 00 00 00
Agadir, Maroc
https://linkedin.com/in/youssef-elmansouri | https://github.com/yelmansouri

Profil:
Data Engineer Junior passionné par le Big Data, le Cloud et les pipelines de données.

Compétences Techniques:
• Python, SQL, Apache Spark, Docker, Git, scikit-learn, PyTorch
• Outils: PostgreSQL, Linux, FastAPI, AWS
• Soft Skills: Rigueur, Travail en équipe, Résolution de problèmes
• Langues: Arabe (Natif), Français (Courant), Anglais (Professionnel)

Expériences Professionnelles:
Stagiaire Data Engineer - Atlas Data Lab (Agadir)
Période: 2026-02 à 2026-07
- Nettoyage et structuration de jeux de données en Python
- Mise en place de traitements batch et pipelines ETL sous Docker

Formations:
Master en Analyse de Données et Intelligence Artificielle (ADIA)
Faculté des Sciences, Université Ibn Zohr, Agadir (2025-2026)
"""


def test_text_cleaner_removes_bullets_and_normalizes():
    """Vérifie que les puces exotiques et les espaces multiples sont nettoyés."""
    dirty_text = "• Python  \t  SQL  \n\n\n➢ Docker   ★ Git"
    cleaned = clean_text(dirty_text)
    
    assert "•" not in cleaned
    assert "➢" not in cleaned
    assert "★" not in cleaned
    assert "\t" not in cleaned
    assert "\n\n\n" not in cleaned
    assert "Python SQL" in cleaned
    assert "Docker Git" in cleaned


def test_check_extraction_quality_scanned_cv():
    """Vérifie la détection d'un CV scanné (moins de 50 caractères)."""
    short_text = "CV Jean"
    est_scanne, avertissements = check_extraction_quality(short_text)
    assert est_scanne is True
    assert "CV_IMAGE_NON_PARSABLE" in avertissements

    long_text = "Ce document contient largement plus de cinquante caractères pour passer le contrôle qualité initial avec succès."
    est_scanne_long, avertissements_long = check_extraction_quality(long_text)
    assert est_scanne_long is False
    assert len(avertissements_long) == 0


def test_cv_analyzer_extract_contact():
    """Vérifie l'extraction des coordonnées marocaines et des profils."""
    contact = extract_contact(SAMPLE_CV_TEXT)
    
    assert contact["nom_complet"] == "Youssef El Mansouri"
    assert contact["email"] == "youssef.elmansouri@example.com"
    assert contact["telephone"] == "+212 6 00 00 00 00"
    assert contact["ville"] == "Agadir"
    assert contact["liens"]["linkedin"] == "https://linkedin.com/in/youssef-elmansouri"
    assert contact["liens"]["github"] == "https://github.com/yelmansouri"


def test_cv_analyzer_extract_skills():
    """Vérifie l'extraction catégorisée des compétences et des langues."""
    skills = extract_skills_and_languages(SAMPLE_CV_TEXT)
    
    assert "Python" in skills["techniques_hard_skills"]
    assert "SQL" in skills["techniques_hard_skills"]
    assert "Docker" in skills["techniques_hard_skills"]
    assert "PostgreSQL" in skills["outils_plateformes"]
    assert "Rigueur" in skills["soft_skills"]
    
    noms_langues = [l["langue"] for l in skills["langues"]]
    assert "Français" in noms_langues
    assert "Anglais" in noms_langues


def test_cv_analyzer_full_pipeline_to_pydantic():
    """Vérifie que le résultat de l'analyseur est convertible directement en ParsedCVSchema."""
    cleaned = clean_text(SAMPLE_CV_TEXT)
    entities = analyze_cv_text(cleaned)

    payload = {
        "cv_id": "CV-TEST-001",
        "user_id": "USR-001",
        "statut_parsing": "SUCCES",
        "erreur": None,
        "metadata_ingestion": {
            "nom_fichier_original": "test_cv.docx",
            "extension_fichier": ".docx",
            "taille_octets": 1024,
            "taille_mo": 0.01,
            "limite_taille_mo_max": 10,
            "encodage": "UTF-8",
            "date_traitement": "2026-11-24T16:00:00Z",
            "moteur_extraction": "python-docx",
            "mode_extraction": "paragraphe_par_paragraphe",
            "nettoyage_regex_applique": True,
            "longueur_texte_extrait": len(cleaned),
            "seuil_min_caracteres": 50,
            "est_cv_image_non_parsable": False,
            "langue_detectee": "fr",
            "score_confiance_extraction": 0.95,
            "avertissements": []
        },
        "identite_contact": entities["identite_contact"],
        "resume_profil": entities["resume_profil"],
        "competences": entities["competences"],
        "experiences": entities["experiences"],
        "formations": entities["formations"],
        "projets": entities["projets"],
        "certifications": entities["certifications"],
        "texte_brut_nettoye": cleaned
    }

    # Validation Pydantic
    parsed_cv = ParsedCVSchema(**payload)
    assert parsed_cv.cv_id == "CV-TEST-001"
    assert parsed_cv.identite_contact.ville == "Agadir"
    assert len(parsed_cv.competences.techniques_hard_skills) >= 4


def test_normalized_offer_schema():
    """Vérifie la validation de l'offre DEMO-MA-001 (Semaine 1)."""
    offer_data = {
        "id_offre": "DEMO-MA-001",
        "hash_dedup": "sha256:9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
        "source": "Jeu de Démonstration Tech (M2 ADIA)",
        "url_source": "https://rekrute.demo.ma/offres/demo-ma-001",
        "date_publication": "2026-11-10",
        "date_collecte": "2026-11-19T16:46:00Z",
        "titre_poste": "Data Engineer Junior (Big Data & Cloud)",
        "nom_entreprise": "OCP Solutions",
        "secteur": "Industrie & Énergie",
        "ville": "Casablanca",
        "mode_travail": "non_specifie",
        "type_contrat": "CDI",
        "description_texte": "Nous recherchons un(e) Data Engineer Junior...",
        "competences_exigees": ["Python", "SQL", "Spark", "Docker"],
        "competences_souhaitees": ["AWS", "Snowflake"],
        "niveau_experience": "Junior",
        "annees_experience_min": 1,
        "langues_exigees": ["Français", "Anglais"]
    }

    offer = NormalizedOffer(**offer_data)
    assert offer.id_offre == "DEMO-MA-001"
    assert offer.nom_entreprise == "OCP Solutions"
    assert "Python" in offer.competences_exigees


def test_profile_validator_file_not_found():
    """Vérifie que profile_validator lève FileNotFoundError si le fichier n'existe pas."""
    with pytest.raises(FileNotFoundError):
        parse_cv("chemin/fictif/inexistant_cv.pdf")


def test_profile_validator_invalid_extension(tmp_path):
    """Vérifie le rejet d'extensions non autorisées (ex: .txt ou .png)."""
    fake_file = tmp_path / "cv_invalide.txt"
    fake_file.write_text("Ceci est un fichier texte non autorisé pour un CV.")
    
    with pytest.raises(ValueError) as excinfo:
        parse_cv(str(fake_file))
    assert "Format de fichier non supporté" in str(excinfo.value)
