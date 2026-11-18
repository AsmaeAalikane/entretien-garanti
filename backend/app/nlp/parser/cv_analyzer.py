import re
from typing import Dict, Any, List

# Dictionnaire de référence des compétences à détecter
KNOWN_SKILLS = [
    "python", "java", "c++", "sql", "pandas", "numpy", "scikit-learn", 
    "tensorflow", "keras", "pytorch", "spacy", "fastapi", "flask", 
    "docker", "git", "power bi", "tableau", "excel", "machine learning", 
    "deep learning", "nlp", "big data", "hadoop", "spark", "blockchain"
]

KNOWN_DOMAINS = {
    "Data Science": ["machine learning", "deep learning", "pandas", "numpy", "nlp", "tensorflow", "pytorch"],
    "Développement Web": ["fastapi", "flask", "react", "html", "css", "javascript", "django"],
    "Big Data": ["hadoop", "spark", "hive", "kafka"]
}

def extract_skills(text: str) -> List[str]:
    """Détecte les compétences présentes dans le texte du CV."""
    text_lower = text.lower()
    found_skills = []
    for skill in KNOWN_SKILLS:
        pattern = r'\b' + re.escape(skill) + r'\b'
        if re.search(pattern, text_lower):
            found_skills.append(skill.title())
    return list(set(found_skills))

def detect_domain(skills: List[str]) -> str:
    """Déduit le domaine principal du candidat en fonction de ses compétences."""
    skills_lower = [s.lower() for s in skills]
    for domain, keywords in KNOWN_DOMAINS.items():
        if any(kw in skills_lower for kw in keywords):
            return domain
    return "Général / IT"

def analyze_cv_text(text: str) -> Dict[str, Any]:
    """Analyse le texte du CV pour extraire les entités structurées."""
    skills = extract_skills(text)
    domain = detect_domain(skills)
    
    email_match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+', text)
    email = email_match.group(0) if email_match else None

    profile_data = {
        "domain": domain,
        "nom": "Candidat",
        "email": email,
        "skills": skills,
        "education": ["Formation extraite du CV"],
        "experience": [],
        "languages": ["Français", "Anglais"]
    }
    
    return profile_data