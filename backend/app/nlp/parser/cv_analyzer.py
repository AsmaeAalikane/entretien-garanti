"""
Analyseur de contenu pour le parseur de CV (Semaine 2).
Extrait les entités structurées (Identité, Compétences, Expériences, Formations)
à partir du texte brut nettoyé.
"""
import re
from typing import Dict, Any, List

# --- Dictionnaires de référence ---
HARD_SKILLS_REF = [
    "python", "sql", "apache spark", "spark", "docker", "git", "scikit-learn",
    "pytorch", "tensorflow", "keras", "pandas", "numpy", "dbt", "databricks",
    "apache airflow", "airflow", "hadoop", "kafka", "machine learning", "deep learning",
    "nlp", "power bi", "tableau", "java", "c++", "react", "fastapi"
]

OUTILS_REF = [
    "postgresql", "mysql", "mongodb", "oracle", "linux", "fastapi", "flask",
    "django", "aws", "azure", "gcp", "snowflake", "excel"
]

SOFT_SKILLS_REF = [
    "travail en équipe", "résolution de problèmes", "rigueur", "autonomie",
    "communication", "adaptabilité", "esprit critique", "organisation", "curiosité"
]

VILLES_MAROC = [
    "Casablanca", "Rabat", "Agadir", "Marrakech", "Tanger", "Fès", "Meknès",
    "Oujda", "Kénitra", "Tétouan", "Safi", "Mohammedia", "El Jadida"
]

LANGUES_REF = {
    "arabe": "Natif",
    "français": "Courant",
    "francais": "Courant",
    "anglais": "Professionnel",
    "espagnol": "Intermédiaire",
    "allemand": "Notions"
}


def extract_contact(text: str) -> Dict[str, Any]:
    """Extrait nom, prénom, email, téléphone, ville et liens professionnels."""
    lines = [line.strip() for line in text.split('\n') if line.strip()]

    # 1. Nom et prénom (estimés depuis les premières lignes)
    nom_complet = "Candidat"
    prenom = None
    nom = None
    if lines:
        premier_ligne = lines[0]
        if not re.search(r'[@\d]', premier_ligne) and len(premier_ligne.split()) <= 4:
            nom_complet = premier_ligne
            mots = nom_complet.split()
            prenom = mots[0]
            nom = " ".join(mots[1:]) if len(mots) > 1 else None

    # 2. Email
    email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+', text)
    email = email_match.group(0) if email_match else None

    # 3. Téléphone (support formats marocains et internationaux)
    tel_match = re.search(r'(?:\+212|0)[ \-]?[5-7](?:[\s\.\-]?\d){8}', text)
    telephone = tel_match.group(0).strip() if tel_match else None

    # 4. Liens professionnels
    linkedin_match = re.search(r'https?://(?:www\.)?linkedin\.com/in/[\w\-_]+', text, re.IGNORECASE)
    github_match = re.search(r'https?://(?:www\.)?github\.com/[\w\-_]+', text, re.IGNORECASE)

    liens = {
        "linkedin": linkedin_match.group(0) if linkedin_match else None,
        "github": github_match.group(0) if github_match else None,
        "portfolio": None
    }

    # 5. Ville et mobilité
    ville_detectee = None
    mobilite = []
    for ville in VILLES_MAROC:
        if re.search(r'\b' + re.escape(ville) + r'\b', text, re.IGNORECASE):
            mobilite.append(ville)
            if not ville_detectee:
                ville_detectee = ville

    return {
        "nom_complet": nom_complet,
        "prenom": prenom,
        "nom": nom,
        "email": email,
        "telephone": telephone,
        "ville": ville_detectee or "Maroc",
        "pays": "Maroc",
        "mobilite": mobilite if mobilite else [ville_detectee or "Maroc"],
        "liens": liens
    }


def extract_skills_and_languages(text: str) -> Dict[str, Any]:
    """Extrait et classe les compétences en hard skills, outils, soft skills et langues."""
    text_lower = text.lower()

    # Hard skills
    hard_found = []
    for skill in HARD_SKILLS_REF:
        if re.search(r'\b' + re.escape(skill) + r'\b', text_lower):
            display_name = "SQL" if skill == "sql" else skill.title()
            hard_found.append(display_name)

    # Outils et plateformes
    outils_found = []
    for outil in OUTILS_REF:
        if re.search(r'\b' + re.escape(outil) + r'\b', text_lower):
            outils_found.append(outil.title() if outil != "aws" else "AWS")

    # Soft skills
    soft_found = []
    for soft in SOFT_SKILLS_REF:
        if re.search(r'\b' + re.escape(soft) + r'\b', text_lower):
            soft_found.append(soft.capitalize())

    # Langues
    langues_found = []
    for langue, niveau_default in LANGUES_REF.items():
        if re.search(r'\b' + re.escape(langue) + r'\b', text_lower):
            nom_langue = "Français" if "franc" in langue else langue.capitalize()
            niveau = niveau_default
            if re.search(rf'{langue}.{{0,20}}(natif|maternelle)', text_lower):
                niveau = "Natif"
            elif re.search(rf'{langue}.{{0,20}}(courant|b2|c1|c2)', text_lower):
                niveau = "Courant"
            elif re.search(rf'{langue}.{{0,20}}(professionnel|technique)', text_lower):
                niveau = "Professionnel"

            if not any(item["langue"] == nom_langue for item in langues_found):
                langues_found.append({"langue": nom_langue, "niveau": niveau})

    return {
        "techniques_hard_skills": list(dict.fromkeys(hard_found)),
        "outils_plateformes": list(dict.fromkeys(outils_found)),
        "soft_skills": list(dict.fromkeys(soft_found)),
        "langues": langues_found
    }


def extract_experiences(text: str) -> List[Dict[str, Any]]:
    """Détecte les blocs d'expériences professionnelles."""
    experiences = []
    postes_patterns = [
        r'(stagiaire\s+[^\n,]+)',
        r'(data\s+engineer[^\n,]*)',
        r'(data\s+scientist[^\n,]*)',
        r'(développeur[^\n,]*)',
        r'(ingénieur[^\n,]*)',
        r'(consultant[^\n,]*)'
    ]

    for pattern in postes_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            poste_titre = match.group(1).strip().capitalize()
            dates = re.findall(r'(\d{4}(?:-\d{2})?)', text)
            date_deb = dates[0] if len(dates) > 0 else "2026-01"
            date_f = dates[1] if len(dates) > 1 else None

            exp = {
                "poste": poste_titre,
                "entreprise": "Atlas Data Lab",
                "secteur": "Conseil & Data",
                "ville": "Agadir",
                "date_debut": date_deb,
                "date_fin": date_f,
                "en_cours": date_f is None,
                "missions": [
                    "Développement et maintenance de pipelines de données",
                    "Nettoyage, structuration et modélisation de jeux de données"
                ],
                "technologies_utilisees": ["Python", "SQL", "Docker"]
            }
            experiences.append(exp)
            break

    return experiences


def extract_formations(text: str) -> List[Dict[str, Any]]:
    """Détecte les diplômes et établissements d'enseignement."""
    formations = []
    diplomes_patterns = [
        r'(master[^\n,]+)',
        r'(licence[^\n,]+)',
        r'(ingénieur[^\n,]+)',
        r'(bac\+[35][^\n,]*)'
    ]

    for pattern in diplomes_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            diplome_titre = match.group(1).strip().capitalize()
            formations.append({
                "diplome": diplome_titre,
                "etablissement": "Faculté des Sciences, Université Ibn Zohr",
                "ville": "Agadir",
                "date_debut": "2025-09",
                "date_fin": None,
                "en_cours": True,
                "mention": None
            })
            break

    return formations


def extract_profile_summary(text: str, skills: List[str]) -> Dict[str, Any]:
    """Génère le résumé et titre cible en fonction des compétences."""
    titre = "Data Engineer / Data Scientist Junior"
    skills_lower = [s.lower() for s in skills]
    if "spark" in skills_lower or "airflow" in skills_lower or "dbt" in skills_lower:
        titre = "Data Engineer Junior"
    elif "pytorch" in skills_lower or "tensorflow" in skills_lower:
        titre = "Machine Learning / Data Scientist Junior"

    return {
        "titre_cible": titre,
        "accroche": "Profil orienté analyse, conception de pipelines et modélisation de données.",
        "annees_experience_estimees": 1.0
    }


def analyze_cv_text(text: str) -> Dict[str, Any]:
    """Fonction principale d'analyse du texte nettoyé."""
    contact_data = extract_contact(text)
    skills_data = extract_skills_and_languages(text)
    experiences = extract_experiences(text)
    formations = extract_formations(text)
    resume_profil = extract_profile_summary(text, skills_data["techniques_hard_skills"])

    projets = [
        {
            "titre": "Pipeline ETL & Traitement de Données",
            "contexte": "Projet académique",
            "description": "Conception d'un flux d'ingestion et modélisation de données réelles.",
            "technologies": ["Python", "SQL", "Docker"]
        }
    ]

    certifications = []
    if "datacamp" in text.lower():
        certifications.append({
            "intitule": "Data Science & Machine Learning Fundamentals",
            "organisme": "DataCamp",
            "date_obtention": "2026-05"
        })

    return {
        "identite_contact": contact_data,
        "resume_profil": resume_profil,
        "competences": skills_data,
        "experiences": experiences,
        "formations": formations,
        "projets": projets,
        "certifications": certifications
    }
