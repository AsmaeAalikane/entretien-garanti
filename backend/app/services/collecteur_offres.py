"""Agent de collecte des offres d'emploi – rôle E5 (Ingestion).

Ce module est la porte d'entrée unique pour l'alimentation en offres d'emploi
du pipeline « Entretien Garanti ». Il met en œuvre :
1. Une session HTTP résiliente avec rate-limiting et exponential backoff
   respectueux des portails cibles (Rekrute.com, Emploi.ma, LinkedIn).
2. Un navigateur anti-détection Camoufox (Firefox) pour passer Cloudflare
   sur Emploi.ma (profil persistant) et naviguer LinkedIn avec cookies de session.
3. Une intelligence d'extraction sémantique (NLP / règles déterministes + option LLM)
   pour enrichir les compétences, l'expérience, la formation, le type de contrat et le mode de travail.
4. Une stratégie de cache en direct (data/cache_offres_live.json) et de fallback
   automatique sur le dataset étalon (data/offres_demo.json) garantissant zéro crash.

Classe principale : ``AgentCollecte``
Méthodes UML      : ``collecterOffres``, ``nettoyerOffres``, ``verifierDoublons``

Chaque offre retournée suit le schéma de l'entité Offre du diagramme UML :
  source, reference_externe, titre, entreprise, ville, description,
  competences_demandees, formation_demandee, experience_demandee,
  type_contrat, mode_travail, date_publication, date_limite, url, date_collecte.

Variables d'environnement (fichier .env à la racine, ou PowerShell) :
    LINKEDIN_LI_AT        : cookie d'authentification LinkedIn (li_at)  — compte jetable !
    LINKEDIN_JSESSION     : cookie JSESSIONID LinkedIn (optionnel)
    LINKEDIN_MAX_JOBS     : nb max d'offres LinkedIn gardées (défaut 25)
    LINKEDIN_MAX_DETAILS  : nb de pages de détail LinkedIn visitées (défaut 10, 0 = aucune)
    SCRAPER_PROXY         : proxy HTTP (ex: http://user:pass@host:port)
    SCRAPER_SOURCES       : rekrute,emploi,linkedin (défaut : les trois)
    CAMOUFOX_HEADLESS     : true (défaut) | false | virtual
    CAMOUFOX_PROFILE_DIR  : profil persistant Camoufox (garde le cookie Cloudflare)
    LLM_PROVIDER          : 'gemini' ou 'ollama' pour l'enrichissement LLM

Première utilisation Emploi.ma (une seule fois, fenêtre visible) :
    $env:PYTHONPATH="backend"
    .\\.venv\\Scripts\\python.exe -m app.services.camoufox_client --warmup

Usage direct :
    python -m app.services.collecteur_offres
    python backend/app/services/collecteur_offres.py --mot-cle Data --ville Casablanca
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import quote_plus, urlencode, urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from app.utils.api_cache import ApiCache, construire_cle_cache

# Répertoire racine du projet (entretien-garanti/)
_RACINE_PROJET = Path(__file__).resolve().parent.parent.parent.parent

# Chargement optionnel du fichier .env (pip install python-dotenv)
try:
    from dotenv import load_dotenv
    load_dotenv(_RACINE_PROJET / ".env")
except ImportError:
    pass

# Camoufox (optionnel) — navigateur anti-détection pour Emploi.ma, LinkedIn (et Rekrute si bloqué)
try:
    from app.services.camoufox_client import (
        detect_block, fetch_html, fetch_linkedin_session, is_available as _camoufox_ok,
    )
except ImportError:
    # exécution directe « python backend/app/services/collecteur_offres.py » sans PYTHONPATH
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # dossier backend/
        from app.services.camoufox_client import (
            detect_block, fetch_html, fetch_linkedin_session, is_available as _camoufox_ok,
        )
    except ImportError:
        detect_block = fetch_html = fetch_linkedin_session = None  # type: ignore[assignment]
        _camoufox_ok = lambda: False  # noqa: E731

CAMOUFOX_DISPONIBLE = bool(fetch_html) and _camoufox_ok()

# ──────────────────────────────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────────────────────────────

journal = logging.getLogger(__name__)

FICHIER_DEMO = _RACINE_PROJET / "data" / "offres_demo.json"
FICHIER_CACHE_LIVE = _RACINE_PROJET / "data" / "cache_offres_live.json"
FICHIER_COLLECTEES = _RACINE_PROJET / "data" / "offres_collectees.json"

# En-têtes HTTP standards complets simulant un navigateur récent
EN_TETES_NAVIGATEUR = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Ch-Ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
}

# (connexion, lecture) en secondes — 10 s était trop court (ConnectTimeout sur Rekrute)
TIMEOUT_HTTP_S = (15, 30)

# Villes reconnues pour la normalisation
VILLES_CONNUES = (
    "casablanca", "rabat", "tanger", "remote", "marrakech", "fes",
    "fès", "agadir", "meknes", "meknès", "oujda", "kenitra",
    "kénitra", "tétouan", "tetouan", "mohammedia",
    "nador", "dakhla", "laayoune", "laâyoune", "el jadida", "safi", "essaouira",
    "beni mellal", "khouribga", "settat", "berrechid", "nouaceur", "temara", "témara",
    "larache", "al hoceima", "ouarzazate", "errachidia", "taza", "bouskoura", "mediouna",
)

# Normalisation du mode de travail
MAP_MODE_TRAVAIL = {
    "hybride": "Hybride",
    "hybrid": "Hybride",
    "présentiel": "Présentiel",
    "presentiel": "Présentiel",
    "on-site": "Présentiel",
    "on site": "Présentiel",
    "remote": "Remote",
    "télétravail": "Remote",
    "teletravail": "Remote",
    "full remote": "Remote",
    "100% remote": "Remote",
}

# Normalisation du type de contrat
MAP_TYPE_CONTRAT = {
    "cdi": "CDI",
    "cdd": "CDD",
    "stage": "Stage PFE",
    "stage pfe": "Stage PFE",
    "pfe": "Stage PFE",
    "freelance": "Freelance",
    "independant": "Freelance",
    "indépendant": "Freelance",
    "alternance": "Alternance",
}

# Champs obligatoires pour qu'une offre soit valide
CHAMPS_OBLIGATOIRES = ("titre", "entreprise", "url")

# Tous les champs de l'entité Offre (UML)
CHAMPS_OFFRE = (
    "source", "reference_externe", "titre", "entreprise", "ville",
    "description", "competences_demandees", "formation_demandee",
    "experience_demandee", "type_contrat", "mode_travail",
    "date_publication", "date_limite", "url", "date_collecte",
)

# Taxonomie pour l'analyse sémantique locale des compétences (Hard & Soft Skills)
TAXONOMIE_COMPETENCES: dict[str, str] = {
    # Langages
    "python": "Python",
    "java": "Java",
    "c++": "C++",
    "c#": "C#",
    "c sharp": "C#",
    ".net": ".NET",
    "dotnet": ".NET",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "php": "PHP",
    "ruby": "Ruby",
    "scala": "Scala",
    "langage r": "R",
    "r studio": "R",
    "rstudio": "R",
    "sql": "SQL",
    "pl/sql": "PL/SQL",
    "t-sql": "T-SQL",
    "html": "HTML",
    "css": "CSS",
    "bash": "Bash",

    # Frameworks & Web
    "react": "React",
    "react.js": "React",
    "reactjs": "React",
    "angular": "Angular",
    "vue.js": "Vue.js",
    "vuejs": "Vue.js",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "django": "Django",
    "fastapi": "FastAPI",
    "flask": "Flask",
    "spring boot": "Spring Boot",
    "laravel": "Laravel",
    "symfony": "Symfony",

    # Data, IA, Analytics & Big Data
    "machine learning": "Machine Learning",
    "deep learning": "Deep Learning",
    "nlp": "NLP",
    "computer vision": "Computer Vision",
    "data science": "Data Science",
    "data engineering": "Data Engineering",
    "intelligence artificielle": "IA",
    "ia": "IA",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "scipy": "SciPy",
    "scikit-learn": "Scikit-learn",
    "sklearn": "Scikit-learn",
    "tensorflow": "TensorFlow",
    "pytorch": "PyTorch",
    "keras": "Keras",
    "hugging face": "Hugging Face",
    "transformers": "Transformers",
    "langchain": "LangChain",
    "llm": "LLM",
    "spark": "Apache Spark",
    "apache spark": "Apache Spark",
    "pyspark": "PySpark",
    "hadoop": "Hadoop",
    "kafka": "Kafka",
    "airflow": "Apache Airflow",
    "apache airflow": "Apache Airflow",
    "databricks": "Databricks",
    "snowflake": "Snowflake",
    "dbt": "dbt",
    "bigquery": "BigQuery",
    "power bi": "Power BI",
    "powerbi": "Power BI",
    "tableau": "Tableau",
    "looker": "Looker",
    "qlik": "Qlik",
    "excel": "Excel",
    "etl": "ETL",
    "data warehouse": "Data Warehouse",

    # Cloud, DevOps & Systèmes
    "aws": "AWS",
    "azure": "Azure",
    "gcp": "GCP",
    "google cloud": "GCP",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "terraform": "Terraform",
    "ansible": "Ansible",
    "jenkins": "Jenkins",
    "gitlab": "GitLab CI",
    "gitlab ci": "GitLab CI",
    "ci/cd": "CI/CD",
    "linux": "Linux",
    "git": "Git",

    # Bases de données
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "mysql": "MySQL",
    "mongodb": "MongoDB",
    "mongo": "MongoDB",
    "redis": "Redis",
    "elasticsearch": "Elasticsearch",
    "oracle": "Oracle",
    "sql server": "SQL Server",

    # Méthodes & Soft Skills
    "agile": "Agile",
    "scrum": "Scrum",
    "kanban": "Kanban",
    "jira": "JIRA",
    "communication": "Communication",
    "rigueur": "Rigueur",
    "autonomie": "Autonomie",
    "travail en équipe": "Travail en équipe",
    "leadership": "Leadership",
    "gestion de projet": "Gestion de projet",
}


# ──────────────────────────────────────────────────────────────────────
# Utilitaires de nettoyage et normalisation
# ──────────────────────────────────────────────────────────────────────

# ──────────────────────────────────────────────────────────────────────
# Extraction fine : compétences, contrat, mode de travail, formation
# ──────────────────────────────────────────────────────────────────────

# Taxonomie étendue. Les clés sont comparées SANS accents, en MOTS ENTIERS.
# (volontairement absents : « sas », « sage », « swift », « go » — trop de faux positifs en français)
TAXONOMIE_COMPETENCES.update({
    # Langages & scripts
    "golang": "Go", "kotlin": "Kotlin", "rust": "Rust", "perl": "Perl", "matlab": "MATLAB",
    "spss": "SPSS", "stata": "Stata", "vba": "VBA", "powershell": "PowerShell",
    "shell script": "Bash", "shell scripting": "Bash", "pl/pgsql": "PL/pgSQL",
    "nosql": "NoSQL", "graphql": "GraphQL",
    # Web, backend, mobile
    "next.js": "Next.js", "nextjs": "Next.js", "nuxt": "Nuxt.js", "svelte": "Svelte",
    "jquery": "jQuery", "bootstrap": "Bootstrap", "tailwind": "Tailwind CSS", "sass": "Sass",
    "asp.net": "ASP.NET", ".net core": ".NET", "hibernate": "Hibernate", "jpa": "JPA",
    "nestjs": "NestJS", "microservices": "Microservices", "microservice": "Microservices",
    "rest api": "REST API", "api rest": "REST API", "restful": "REST API",
    "flutter": "Flutter", "react native": "React Native", "android": "Android", "ios": "iOS",
    "wordpress": "WordPress", "prestashop": "PrestaShop", "drupal": "Drupal",
    "ui/ux": "UI/UX", "figma": "Figma",
    # Data & IA
    "big data": "Big Data", "data mining": "Data Mining",
    "data visualisation": "Data Visualization", "data visualization": "Data Visualization",
    "dataviz": "Data Visualization", "analyse de donnees": "Analyse de données",
    "data analysis": "Analyse de données", "statistiques": "Statistiques",
    "statistique": "Statistiques", "business intelligence": "Business Intelligence",
    "data governance": "Data Governance", "qualite des donnees": "Qualité des données",
    "data quality": "Qualité des données", "data lake": "Data Lake", "datalake": "Data Lake",
    "data lakehouse": "Data Lakehouse", "delta lake": "Delta Lake",
    "talend": "Talend", "ssis": "SSIS", "ssas": "SSAS", "ssrs": "SSRS", "informatica": "Informatica",
    "power query": "Power Query", "dax": "DAX", "looker studio": "Looker Studio",
    "metabase": "Metabase", "superset": "Apache Superset", "hive": "Hive",
    "flink": "Apache Flink", "nifi": "Apache NiFi", "dagster": "Dagster", "prefect": "Prefect",
    "mlflow": "MLflow", "mlops": "MLOps", "kubeflow": "Kubeflow", "xgboost": "XGBoost",
    "lightgbm": "LightGBM", "opencv": "OpenCV", "matplotlib": "Matplotlib", "seaborn": "Seaborn",
    "plotly": "Plotly", "streamlit": "Streamlit", "jupyter": "Jupyter",
    "reseaux de neurones": "Réseaux de neurones", "neural networks": "Réseaux de neurones",
    "traitement du langage naturel": "NLP", "ia generative": "IA générative",
    "genai": "IA générative", "generative ai": "IA générative", "openai": "OpenAI",
    "rag": "RAG", "prompt engineering": "Prompt Engineering", "faiss": "FAISS",
    "pinecone": "Pinecone", "chromadb": "ChromaDB", "llamaindex": "LlamaIndex",
    "spacy": "spaCy", "nltk": "NLTK", "bert": "BERT", "series temporelles": "Séries temporelles",
    "a/b testing": "A/B Testing", "tests a/b": "A/B Testing",
    # Bases de données
    "mariadb": "MariaDB", "sqlite": "SQLite", "cassandra": "Cassandra", "dynamodb": "DynamoDB",
    "neo4j": "Neo4j", "teradata": "Teradata", "redshift": "Redshift", "clickhouse": "ClickHouse",
    "db2": "DB2", "hbase": "HBase", "cosmos db": "Cosmos DB",
    # Cloud, DevOps, systèmes, sécurité
    "azure data factory": "Azure Data Factory", "synapse": "Azure Synapse",
    "microsoft fabric": "Microsoft Fabric", "sagemaker": "SageMaker", "vertex ai": "Vertex AI",
    "devops": "DevOps", "github actions": "GitHub Actions", "github": "GitHub",
    "bitbucket": "Bitbucket", "argocd": "ArgoCD", "helm": "Helm", "prometheus": "Prometheus",
    "grafana": "Grafana", "kibana": "Kibana", "logstash": "Logstash", "splunk": "Splunk",
    "datadog": "Datadog", "nginx": "Nginx", "rabbitmq": "RabbitMQ", "vmware": "VMware",
    "windows server": "Windows Server", "active directory": "Active Directory",
    "cybersecurite": "Cybersécurité", "siem": "SIEM", "pentest": "Pentest", "itil": "ITIL",
    "iso 27001": "ISO 27001",
    # ERP, outils métier, qualité logicielle
    "sap": "SAP", "sap hana": "SAP HANA", "salesforce": "Salesforce", "servicenow": "ServiceNow",
    "odoo": "Odoo", "power apps": "Power Apps", "power automate": "Power Automate",
    "sharepoint": "SharePoint", "uml": "UML", "merise": "Merise", "confluence": "Confluence",
    "postman": "Postman", "swagger": "Swagger", "selenium": "Selenium", "junit": "JUnit",
    "pytest": "Pytest", "sonarqube": "SonarQube", "tdd": "TDD",
    # Gestion & finance
    "comptabilite generale": "Comptabilité générale",
    "comptabilite analytique": "Comptabilité analytique",
    "controle de gestion": "Contrôle de gestion", "fiscalite": "Fiscalité", "ifrs": "IFRS",
    "paie": "Paie", "audit": "Audit", "reporting": "Reporting",
    # Compétences transversales
    "esprit d'analyse": "Esprit d'analyse", "capacite d'analyse": "Esprit d'analyse",
    "esprit de synthese": "Esprit de synthèse", "sens de l'organisation": "Sens de l'organisation",
    "adaptabilite": "Adaptabilité", "gestion du temps": "Gestion du temps",
    "creativite": "Créativité", "esprit d'initiative": "Esprit d'initiative",
    "esprit d'equipe": "Travail en équipe", "sens du service client": "Sens du service client",
    "negociation": "Négociation",
})

# Compétences transversales (listées APRÈS les compétences techniques dans le JSON)
COMPETENCES_TRANSVERSALES = {
    "Communication", "Rigueur", "Autonomie", "Travail en équipe", "Leadership",
    "Esprit d'analyse", "Esprit de synthèse", "Sens de l'organisation", "Adaptabilité",
    "Gestion du temps", "Créativité", "Esprit d'initiative", "Sens du service client",
    "Négociation",
}


def _extraire_competences(t: str) -> list[str]:
    """Compétences reconnues dans un texte SANS accents : techniques d'abord, puis transversales,
    chacune triée, sans doublon. Aucun mot du titre n'est inventé comme « compétence »."""
    tech: set[str] = set()
    soft: set[str] = set()
    for kw, nom in TAXONOMIE_COMPETENCES.items():
        motif = r"(?<![a-zA-Z0-9_])" + re.escape(_sans_accents(kw)) + r"(?![a-zA-Z0-9_])"
        if re.search(motif, t):
            (soft if nom in COMPETENCES_TRANSVERSALES else tech).add(nom)
    return sorted(tech) + sorted(soft)


def _typer_contrat(t: str) -> Optional[str]:
    """Type de contrat cité dans un texte court SANS accents (titre ou champ « Contrat »)."""
    if re.search(r"\b(?:alternance|apprentissage|apprenti)\b", t):
        return "Alternance"
    if re.search(r"\b(?:stage|stages|stagiaire|stagiaires|pfe|internship|intern)\b", t):
        return "Stage PFE"
    if re.search(r"\b(?:freelance|independant|auto[- ]?entrepreneur)\b", t):
        return "Freelance"
    if re.search(r"\bcdd\b|duree determinee|\binterim\b", t):
        return "CDD"
    if re.search(r"\bcdi\b|duree indeterminee", t):
        return "CDI"
    return None


def _classer_contrat(titre: str, texte: str, libelle: str = "") -> str:
    """CDI / CDD / Stage PFE / Alternance / Freelance, par ordre de fiabilité :

    1. champ explicite de l'annonce (« Contrat proposé : CDI »)
    2. titre (« Stage PFE Data Scientist »)
    3. mention explicite CDI / CDD dans le texte (un « stage » cité en passant ne suffit pas)
    4. formules de stage sans ambiguïté (« stage de fin d'études », « stage de 6 mois »…)
    5. alternance, freelance ; sinon CDI.
    """
    if libelle:
        r = _typer_contrat(_sans_accents(libelle))
        if r:
            return r
    r = _typer_contrat(_sans_accents(titre))
    if r:
        return r
    t = _sans_accents(texte)
    if re.search(r"\bcdi\b|duree indeterminee", t):
        return "CDI"
    if re.search(r"\bcdd\b|duree determinee|\binterim\b", t):
        return "CDD"
    if re.search(r"stage\s+(?:pfe|de fin d'etudes?|d'ete|d'initiation|academique)"
                 r"|stage\s+de\s+\d+\s*(?:a\s*\d+\s*)?mois|offre de stage|proposons un stage"
                 r"|\bstagiaires?\b|\binternship\b", t):
        return "Stage PFE"
    if re.search(r"\balternance\b|contrat d'apprentissage", t):
        return "Alternance"
    if re.search(r"\b(?:freelance|independant|auto[- ]?entrepreneur)\b", t):
        return "Freelance"
    return "CDI"


def _classer_mode(texte: str, libelle: str = "") -> str:
    """Présentiel / Hybride / Remote. Un simple mot « télétravail » ne suffit pas à dire Remote."""
    lib = _sans_accents(libelle).strip()
    if lib:
        if re.match(r"(?:non|aucun|sur site|presentiel)\b", lib):
            return "Présentiel"
        if re.match(r"(?:oui|possible|partiel|occasionnel)\b", lib):
            return "Hybride"
    t = _sans_accents(f"{lib} {texte}")
    if re.search(r"\bhybride\b|\bhybrid\b|teletravail partiel|remote partiel"
                 r"|\d\s*jours?\s*(?:de|en)\s*teletravail"
                 r"|teletravail\s*(?:possible|occasionnel|ponctuel)", t):
        return "Hybride"
    if re.search(r"full remote|100\s*%\s*(?:remote|teletravail|a distance)"
                 r"|teletravail\s*(?:complet|total|integral)|entierement a distance"
                 r"|travail a distance|\bremote\b", t):
        return "Remote"
    return "Présentiel"


def _classer_formation(t: str) -> Optional[str]:
    """Niveau d'études cité dans un texte SANS accents, ou None."""
    if re.search(r"\bbac\s*\+\s*5\b|\bmasters?\b|\bingenieurs?\b|\bdea\b|\bdess\b|\bmsc\b", t):
        return "Bac+5 (Master / Ingénieur)"
    if re.search(r"\bbac\s*\+\s*3\b|\blicence\b|\bbachelor\b|\bbsc\b", t):
        return "Bac+3 (Licence)"
    if re.search(r"\bbac\s*\+\s*2\b|\bdut\b|\bbts\b|\bdeug\b", t):
        return "Bac+2 (DUT / BTS)"
    if re.search(r"\bdoctorat\b|\bph\.?d\b", t):
        return "Doctorat / PhD"
    if re.search(r"\bbac\s*\+\s*4\b", t):
        return "Bac+4"
    return None


def _lire_libelles(texte: str) -> dict[str, str]:
    """Champs EXPLICITES d'une annonce (« Contrat proposé : CDI », « Niveau d'études : Bac +5 »,
    « Expérience requise : entre 3 et 5 ans », « Télétravail : oui »). Plus fiables que le texte libre.
    Chaque valeur est validée ; une valeur ambiguë (plusieurs contrats listés) est ignorée.
    """
    t = _sans_accents(texte)
    sortie: dict[str, str] = {}

    m = re.search(r"(?:contrat propose|type de contrat|nature du contrat)\s*[:：]?\s*([^|•\n]{2,40})"
                  r"|\bcontrat\s*[:：]\s*([^|•\n]{2,40})", t)
    if m:
        val = m.group(1) or m.group(2)
        types = {k for k, rx in {
            "cdi": r"\bcdi\b", "cdd": r"\bcdd\b", "stage": r"\b(?:stage|stagiaire|pfe)\b",
            "freelance": r"\b(?:freelance|independant)\b", "alternance": r"\balternance\b",
            "interim": r"\binterim\b"}.items() if re.search(rx, val)}
        if len(types) == 1:
            sortie["contrat"] = val

    m = re.search(r"(?:niveau d'?etudes?(?: demande)?|formation requise|diplome requis)"
                  r"\s*[:：]?\s*([^|•\n]{2,40})", t)
    if m and re.search(r"bac|master|licence|ingenieur|doctorat|\bdut\b|\bbts\b|deug|cycle", m.group(1)):
        sortie["etudes"] = m.group(1)

    m = re.search(r"(?:experience(?: requise| demandee| professionnelle)?|niveau d'?experience)"
                  r"\s*[:：]\s*([^|•\n]{2,40})", t)
    if m and re.search(r"\d|debutant|junior|senior|confirme|experimente", m.group(1)):
        sortie["experience"] = "experience : " + m.group(1)

    m = re.search(r"(?:teletravail|mode de travail)\s*[:：]\s*([^|•\n]{2,30})", t)
    if m:
        sortie["mode"] = m.group(1)
    return sortie


_RE_DEBUT_ENTREPRISE = re.compile(
    r"(?:description|pr[ée]sentation)\s+de\s+l['’]\s*(?:entreprise|soci[ée]t[ée])"
    r"|[àa]\s+propos\s+de\s+(?:l['’]\s*entreprise|la\s+soci[ée]t[ée]|nous)"
    r"|qui\s+sommes[- ]nous", re.I)
_RE_FIN_ENTREPRISE = re.compile(
    r"description\s+du\s+poste|\bposte\s*:|\bmissions?\s*:|vos\s+missions|"
    r"profil\s+recherch[ée]|votre\s+profil|responsabilit[ée]s\s*:|ce\s+que\s+vous\s+ferez", re.I)


def _retirer_presentation_entreprise(texte: str) -> str:
    """Retire le paragraphe « Description de l'entreprise » d'une annonce.

    Il est identique pour toutes les offres d'un même recruteur (ex. Société Générale GSC) et
    ajoute à chacune les mêmes fausses compétences (« Audit », « IA générative »…).
    Rien n'est retiré si la fin de la section n'est pas clairement identifiée.
    """
    m = _RE_DEBUT_ENTREPRISE.search(texte)
    if not m:
        return texte
    f = _RE_FIN_ENTREPRISE.search(texte, m.end())
    if not f or f.start() - m.start() < 40:
        return texte
    return (texte[:m.start()] + " " + texte[f.start():]).strip()


def _ngrammes(texte: str, n: int = 12) -> set:
    """Ensemble des suites de n mots consécutifs (normalisés) d'un texte."""
    mots = [_sans_accents(m) for m in texte.split()]
    return {tuple(mots[i:i + n]) for i in range(len(mots) - n + 1)}


def _retirer_passages_communs(texte: str, autres: set, n: int = 12) -> str:
    """Retire les passages (≥ n mots) qui figurent aussi dans les autres offres du lot.

    La présentation d'un recruteur, les bandeaux et menus du site sont identiques d'une offre à
    l'autre ; ils ajoutent les mêmes fausses compétences (« Audit », « IA générative »…) à chacune.
    Ne dépend d'aucune structure HTML. Si presque tout le texte est commun (offre en double),
    le texte est rendu inchangé.
    """
    mots = texte.split()
    if not autres or len(mots) < n:
        return texte
    norm = [_sans_accents(m) for m in mots]
    couverts = [False] * len(mots)
    for i in range(len(mots) - n + 1):
        if tuple(norm[i:i + n]) in autres:
            for k in range(i, i + n):
                couverts[k] = True
    reste = [m for m, c in zip(mots, couverts) if not c]
    if len(reste) < 0.15 * len(mots):
        return texte
    return " ".join(reste)


def _bloc_texte_offre(html: str) -> str:
    """Texte du bloc d'annonce : le plus petit ancêtre du <h1> qui contient au moins 800 caractères.

    Évite menus, filtres, pieds de page et « offres similaires », qui faussent contrat et compétences.
    """
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript", "nav", "footer", "aside"]):
        t.decompose()
    noeud = soup.select_one("h1")
    while noeud is not None and noeud.parent is not None \
            and getattr(noeud.parent, "name", None) not in (None, "[document]", "html", "body"):
        noeud = noeud.parent
        texte = _strip(noeud.get_text(" "))
        if len(texte) >= 800:
            return texte
    zone = (soup.select_one("div.job-description-wrapper") or soup.select_one("article")
            or soup.select_one("main") or soup.body or soup)
    texte = _strip(zone.get_text(" "))
    if len(texte) < 200 and soup.body:
        texte = _strip(soup.body.get_text(" "))
    return texte


def _strip(texte: Any) -> str:
    """Nettoie un texte : supprime les espaces superflus et les sauts de ligne."""
    if texte is None:
        return ""
    return re.sub(r"\s+", " ", str(texte)).strip()


def _sans_accents(texte: str) -> str:
    """Minuscule + suppression des accents."""
    nfkd = unicodedata.normalize("NFKD", (texte or "").lower().replace("’", "'"))
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _detecter_ville(texte: str) -> Optional[str]:
    """Première ville connue trouvée comme MOT ENTIER (pas « fes » dans « professionnel »)."""
    brut = _sans_accents(_strip(texte))
    for connue in VILLES_CONNUES:
        connue_sans = _sans_accents(connue)
        if re.search(r"(?<![a-z])" + re.escape(connue_sans) + r"(?![a-z])", brut):
            return connue.title()
    return None


def _normaliser_ville(ville: str) -> str:
    """Normalise le nom d'une ville vers le format Titlecase attendu.

    Frontières de mot + accents ignorés : 'professionnel' ne matche plus 'fes'.
    """
    brut = _strip(ville).lower()
    if "remote" in brut or "télétravail" in brut or "teletravail" in brut:
        return "Remote"
    trouvee = _detecter_ville(ville)
    if trouvee:
        return trouvee
    return ville.strip().title() if ville.strip() else "Casablanca"


def _normaliser_date(date_str: str | None) -> str | None:
    """Essaie de formater une date en ISO YYYY-MM-DD. Renvoie None si impossible."""
    if not date_str or not str(date_str).strip():
        return None
    brut = str(date_str).strip()

    # Déjà au format ISO YYYY-MM-DD
    if re.match(r"^\d{4}-\d{2}-\d{2}", brut):
        return brut[:10]

    # Format DD/MM/YYYY ou DD-MM-YYYY
    m = re.match(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", brut)
    if m:
        jour, mois, annee = m.group(1), m.group(2), m.group(3)
        return f"{annee}-{mois.zfill(2)}-{jour.zfill(2)}"

    # Format texte en français : « 15 novembre 2026 »
    mois_fr = {
        "janvier": "01", "février": "02", "fevrier": "02", "mars": "03",
        "avril": "04", "mai": "05", "juin": "06", "juillet": "07",
        "août": "08", "aout": "08", "septembre": "09", "octobre": "10",
        "novembre": "11", "décembre": "12", "decembre": "12",
    }
    m = re.match(r"(\d{1,2})\s+(\w+)\s+(\d{4})", brut, re.IGNORECASE)
    if m:
        mois_texte = m.group(2).lower()
        mois_num = mois_fr.get(mois_texte)
        if mois_num:
            return f"{m.group(3)}-{mois_num}-{m.group(1).zfill(2)}"

    return None


def _generer_reference(source: str, url: str) -> str:
    """Génère une référence externe basée sur le hash SHA-256 de l'URL."""
    prefixe = source[:3].upper() if source else "WEB"
    h = hashlib.sha256(url.encode("utf-8")).hexdigest()[:8]
    return f"{prefixe}-{h}"


def _offre_vide() -> dict:
    """Retourne un dictionnaire avec tous les champs de l'entité Offre initialisés."""
    return {
        "source": "",
        "reference_externe": "",
        "titre": "",
        "entreprise": "",
        "ville": "Casablanca",
        "description": "",
        "competences_demandees": [],
        "formation_demandee": "",
        "experience_demandee": "",
        "type_contrat": "CDI",
        "mode_travail": "Présentiel",
        "date_publication": None,
        "date_limite": None,
        "url": "",
        "date_collecte": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _profil_linkedin_pret() -> bool:
    """True si le profil Camoufox LinkedIn existe (connexion faite via --linkedin-login)."""
    base = os.environ.get("CAMOUFOX_PROFILE_DIR", "").strip()
    if base.lower() in ("none", "off", "0", "false"):
        return False
    dossier = (Path(base) if base else _RACINE_PROJET / "data" / "camoufox_profile") / "linkedin"
    return dossier.is_dir() and any(dossier.iterdir())


def _env_int(nom: str, defaut: int) -> int:
    try:
        return int(os.environ.get(nom, "").strip() or defaut)
    except ValueError:
        return defaut


# Modèle Pydantic optionnel pour l'enrichissement LLM
class ExtractionOffreLLM(BaseModel):
    competences_demandees: list[str] = Field(default_factory=list, description="Liste des compétences techniques et transversales")
    experience_demandee: str = Field(default="", description="Ex: '1 à 3 ans', 'Junior', '5 ans et plus'")
    formation_demandee: str = Field(default="", description="Ex: 'Bac+5 en Informatique', 'Ingénieur'")
    mode_travail: str = Field(default="Présentiel", description="'Présentiel', 'Hybride', ou 'Remote'")
    type_contrat: str = Field(default="CDI", description="'CDI', 'CDD', 'Stage PFE', ou 'Freelance'")


# ──────────────────────────────────────────────────────────────────────
# Classe principale : AgentCollecte
# ──────────────────────────────────────────────────────────────────────

class AgentCollecte:
    """Agent de collecte des offres d'emploi (rôle E5 – Ingestion).

    Responsabilités :
    - Sessions HTTP résilientes avec rate-limiting et backoff exponentiel.
    - Collecte et parsing HTML robuste (Rekrute.com, Emploi.ma, LinkedIn).
    - Camoufox anti-détection pour Emploi.ma (Cloudflare) et LinkedIn (cookies).
    - Analyse sémantique (compétences, diplômes, expérience, modalité de travail, dates).
    - Nettoyage et déduplication par empreinte SHA-256 (`titre + entreprise + ville`).
    - Mise en cache live et repli automatique garanti sur `data/offres_demo.json`.
    """

    def __init__(self):
        """Initialise l'agent de collecte avec une session HTTP configurée."""
        self.session = requests.Session()
        self.session.headers.update(EN_TETES_NAVIGATEUR)
        self.bilan_sources: dict[str, int] = {}
        self.api_cache = ApiCache()
        self._domaines_suspendus_429: dict[str, float] = {}

    @staticmethod
    def _domaine_url(url: str) -> str:
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return ""
        return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"

    @staticmethod
    def _url_http_valide(url: str) -> bool:
        parsed = urlparse(url)
        return parsed.scheme.lower() in ("http", "https") and bool(parsed.netloc)

    def _est_domaine_suspendu(self, url: str) -> bool:
        """Retourne True si le domaine est temporairement suspendu suite à un HTTP 429."""
        domaine = self._domaine_url(url)
        if not domaine:
            return False
        expire_a = self._domaines_suspendus_429.get(domaine)
        if expire_a is None:
            return False
        if time.monotonic() >= expire_a:
            del self._domaines_suspendus_429[domaine]
            return False
        journal.info("Requête ignorée (%s suspendu temporairement suite à HTTP 429).", domaine)
        return True

    def _suspendre_domaine_429(
        self,
        url: str,
        headers: Any = None,
        delai_defaut: float = 300.0,
    ) -> None:
        """Suspend temporairement les requêtes vers un domaine après HTTP 429 (respecte Retry-After)."""
        domaine = self._domaine_url(url)
        if not domaine:
            return
        delai = delai_defaut
        getter = getattr(headers, "get", None)
        if callable(getter):
            brut = getter("Retry-After") or getter("retry-after")
            if brut is not None:
                texte_brut = str(brut).strip()
                try:
                    delai = max(1.0, float(texte_brut))
                except ValueError:
                    try:
                        dt = parsedate_to_datetime(texte_brut)
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        diff = (dt - datetime.now(timezone.utc)).total_seconds()
                        delai = max(1.0, diff)
                    except (TypeError, ValueError, OverflowError):
                        pass
        self._domaines_suspendus_429[domaine] = time.monotonic() + delai
        journal.warning(
            "HTTP 429 reçu sur %s — suspension des requêtes pendant %ds.",
            domaine,
            int(delai),
        )

    def _fetch_pages_avec_cache(
        self,
        fetch_pages_fn: Callable[..., dict[str, dict]],
        urls: list[str],
        session_id: Optional[str] = None,
        **kwargs: Any,
    ) -> dict[str, dict]:
        """Réutilise le cache API avant d'appeler ``fetch_pages`` en respectant les suspensions HTTP 429."""
        resultats: dict[str, dict] = {}
        a_charger: list[str] = []
        for u in urls:
            if self._est_domaine_suspendu(u):
                continue
            cle = construire_cle_cache(u, session_id=session_id)
            en_cache = self.api_cache.get(cle)
            if en_cache is not None:
                resultats[u] = en_cache
            else:
                a_charger.append(u)

        if a_charger:
            recus = fetch_pages_fn(a_charger, **kwargs)
            for u, info in (recus or {}).items():
                resultats[u] = info
                if isinstance(info, dict) and info.get("status") == 429:
                    self._suspendre_domaine_429(u)
                    continue
                html_recu = info.get("html", "") if isinstance(info, dict) else ""
                if detect_block and isinstance(info, dict) and detect_block(info.get("status"), html_recu):
                    continue
                cle = construire_cle_cache(u, session_id=session_id)
                self.api_cache.set(cle, info)

        return resultats

    # ----------------------------------------------------------------
    # Client HTTP résilient : Rate-Limiting & Exponential Backoff
    # ----------------------------------------------------------------

    def _requete_securisee(
        self,
        url: str,
        params: Optional[dict] = None,
        max_tentatives: int = 2,
    ) -> Optional[requests.Response]:
        """Exécute une requête HTTP GET sécurisée et respectueuse des serveurs cibles.

        - Respecte les suspensions temporaires liées au statut HTTP 429.
        - Réutilise le cache API pour les requêtes identiques déjà réussies (hors pages bloquées).
        - Contrôle les redirections (allow_redirects=False) et bloque les schémas invalides ou domaines suspendus.
        - Applique un délai aléatoire préalable (2.0 à 4.5s) pour simuler un comportement humain.
        - Gère les erreurs temporaires par backoff exponentiel.
        """
        if self._est_domaine_suspendu(url):
            return None

        cle_cache = construire_cle_cache(url, params)
        en_cache = self.api_cache.get(cle_cache)
        if en_cache is not None:
            return en_cache

        pause = random.uniform(2.0, 4.5)
        journal.debug("Temporisation de courtoisie de %.2fs avant requête sur %s", pause, url)
        time.sleep(pause)

        for tentative in range(1, max_tentatives + 1):
            try:
                url_courante = url
                params_courants = params
                resp: Optional[requests.Response] = None
                for _ in range(5):
                    resp = self.session.get(
                        url_courante,
                        params=params_courants,
                        timeout=TIMEOUT_HTTP_S,
                        allow_redirects=False,
                    )
                    if resp.status_code in (301, 302, 303, 307, 308) and "location" in resp.headers:
                        url_suivante = urljoin(url_courante, resp.headers["location"])
                        if not self._url_http_valide(url_suivante) or self._est_domaine_suspendu(url_suivante):
                            journal.info(
                                "Redirection bloquée : %s -> %s",
                                url_courante,
                                url_suivante,
                            )
                            return None
                        url_courante = url_suivante
                        params_courants = None
                        continue
                    break

                if resp is None:
                    return None

                if resp.status_code == 200:
                    texte = getattr(resp, "text", "") or ""
                    bloque = bool(detect_block and detect_block(resp.status_code, texte))
                    if texte.strip() and not bloque:
                        self.api_cache.set(cle_cache, resp)
                    return resp

                if resp.status_code == 429:
                    self._suspendre_domaine_429(url_courante, getattr(resp, "headers", None))
                    return None

                if resp.status_code == 403:
                    journal.warning(
                        "Accès restreint HTTP %d pour '%s' (politique anti-bot/rate-limit respectée, abandon).",
                        resp.status_code, url
                    )
                    return None

                if resp.status_code in (500, 502, 503, 504):
                    journal.warning(
                        "Serveur distant en erreur HTTP %d (tentative %d/%d) pour %s",
                        resp.status_code, tentative, max_tentatives, url
                    )
                    if tentative < max_tentatives:
                        delai_backoff = (2 ** tentative) + random.uniform(0.5, 1.5)
                        time.sleep(delai_backoff)
                        continue
                    return None

                journal.debug("Code HTTP inattendu %d pour %s", resp.status_code, url)
                return None

            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as err:
                journal.warning(
                    "Incident réseau (%s) sur %s (tentative %d/%d)",
                    type(err).__name__, url, tentative, max_tentatives
                )
                if tentative < max_tentatives:
                    delai_backoff = (2 ** tentative) + random.uniform(0.5, 1.5)
                    time.sleep(delai_backoff)
                    continue
                return None
            except Exception as exc:
                journal.warning("Erreur imprévue lors de la requête %s : %s", url, exc)
                return None

        return None

    # ----------------------------------------------------------------
    # Analyse sémantique intelligente (NLP / LLM + Règles)
    # ----------------------------------------------------------------

    @staticmethod
    def _extraire_experience(t: str) -> Optional[str]:
        """Cherche une durée d'expérience dans un texte sans accents.

        - Fourchettes « 2 a 4 ans » / « 2-4 ans » et « minimum / au moins / + N ans » : acceptées.
        - Un simple « N ans » n'est retenu que si « exp(érience) » est à proximité
          (évite « société de 10 ans d'existence »).
        """
        m = re.search(r"(\d{1,2})\s*(?:a|-|to|et)\s*(\d{1,2})\s*ans?", t)
        if m:
            return f"{m.group(1)} à {m.group(2)} ans"
        m = re.search(r"(?:au moins|minimum|min\.?|plus de|\+)\s*(\d{1,2})\s*ans?", t)
        if m:
            return f"{m.group(1)} ans minimum"
        for m in re.finditer(r"(\d{1,2})\s*ans?", t):
            if "exp" in t[max(0, m.start() - 60): m.end() + 60]:
                return f"{m.group(1)} ans"
        return None

    def _analyser_offre_intelligente(self, titre: str, description_brute: str) -> dict:
        """Analyse le texte brut d'une offre pour en extraire les entités sémantiques.

        Déduit :
        - competences_demandees (hard skills et soft skills normalisés)
        - experience_demandee / experience_requise
        - formation_demandee / niveau_etudes
        - mode_travail (Hybride, Présentiel, Remote)
        - type_contrat (CDI, CDD, Stage PFE, Freelance)

        Si un client LLM est configuré et disponible, l'utilise pour enrichir l'extraction.
        Sinon, bascule instantanément sur l'extracteur sémantique local déterministe.
        """
        # Tentative d'enrichissement par LLM si configuré dans l'environnement
        provider = os.environ.get("LLM_PROVIDER", "").strip().lower()
        if provider in ("gemini", "ollama"):
            try:
                from app.services.llm_client import generer_json
                prompt_instructions = (
                    "Tu es un expert RH et analyseur d'offres d'emploi. Analyse le titre et la description "
                    "fournis et extrait les informations demandées sous forme de JSON strict selon le schéma fourni."
                )
                texte_entree = f"TITRE: {titre}\n\nDESCRIPTION:\n{description_brute}"
                resultat = generer_json(
                    instructions=prompt_instructions,
                    texte=texte_entree,
                    modele_pydantic=ExtractionOffreLLM,
                    controles=False,
                    tache="offre",
                )
                if resultat and resultat.objet:
                    obj = resultat.objet
                    return {
                        "competences_demandees": obj.competences_demandees,
                        "experience_demandee": obj.experience_demandee,
                        "formation_demandee": obj.formation_demandee,
                        "mode_travail": obj.mode_travail,
                        "type_contrat": obj.type_contrat,
                    }
            except Exception as err:
                journal.debug("Extraction LLM non aboutie (%s), repli sur l'analyseur sémantique local.", err)

        # Extracteur sémantique local (100% autonome, zéro latence)
        texte_sans_accents = _sans_accents(f"{titre} {description_brute}")
        libelles = _lire_libelles(description_brute)  # champs explicites de l'annonce

        # 1. Compétences : techniques d'abord, transversales ensuite, sans doublon, sans mots inventés
        competences = _extraire_competences(texte_sans_accents)

        # 2. Type de contrat : CDI / CDD / Stage PFE / Alternance / Freelance
        contrat = _classer_contrat(titre, description_brute, libelles.get("contrat", ""))

        # 3. Expérience demandée
        experience = None
        if "experience" in libelles:
            if re.search(r"debutant|junior", libelles["experience"]):
                experience = "0 à 2 ans (Junior)"
            else:
                experience = self._extraire_experience(libelles["experience"])
        experience = experience or self._extraire_experience(texte_sans_accents)
        if not experience:
            if contrat in ("Stage PFE", "Alternance"):
                experience = "Stage PFE (débutant)" if contrat == "Stage PFE" else "0 à 2 ans (Junior)"
            elif re.search(r"\b(?:debutant|junior|jeune diplome)\b", texte_sans_accents):
                experience = "0 à 2 ans (Junior)"
            elif re.search(r"\b(?:senior|expert|confirme|lead)\b", texte_sans_accents):
                experience = "5 ans et plus (Senior)"
            else:
                experience = "Non spécifiée"

        # 4. Formation demandée (champ explicite d'abord, puis texte)
        formation = None
        if "etudes" in libelles:
            formation = _classer_formation(libelles["etudes"])
        formation = formation or _classer_formation(texte_sans_accents) or "Non spécifiée"

        # 5. Mode de travail
        mode = _classer_mode(f"{titre} {description_brute}", libelles.get("mode", ""))

        return {
            "competences_demandees": competences,
            "experience_demandee": experience,
            "formation_demandee": formation,
            "mode_travail": mode,
            "type_contrat": contrat,
        }

    # ----------------------------------------------------------------
    # Extraction de dates depuis un bloc HTML
    # ----------------------------------------------------------------

    def _extraire_dates(self, bloc) -> dict:
        """Extrait date_publication et date_limite depuis un bloc BeautifulSoup."""
        dates: dict[str, Optional[str]] = {"date_publication": None, "date_limite": None}
        d = r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{4})"

        time_el = bloc.select_one("time")
        if time_el:
            dt = time_el.get("datetime", "") or _strip(time_el.get_text())
            dates["date_publication"] = _normaliser_date(dt)

        texte_bloc = _sans_accents(_strip(bloc.get_text(" ")))

        # « du 10/11/2026 au 15/12/2026 » (période de publication)
        m_per = re.search(rf"du\s+{d}\s+au\s+{d}", texte_bloc)
        if m_per:
            dates["date_publication"] = dates["date_publication"] or _normaliser_date(m_per.group(1))
            dates["date_limite"] = _normaliser_date(m_per.group(2))

        # « Publiée le DD/MM/YYYY » ou « Publié : DD/MM/YYYY »
        m_pub = re.search(rf"publi\w*[^0-9]{{0,30}}{d}", texte_bloc)
        if m_pub and not dates["date_publication"]:
            dates["date_publication"] = _normaliser_date(m_pub.group(1))

        # « Date limite : DD/MM/YYYY », « avant le … », « expire le … »
        m_lim = re.search(rf"(?:date\s*limite|avant le|expire\w*|deadline|jusqu'au)[^0-9]{{0,30}}{d}", texte_bloc)
        if m_lim and not dates["date_limite"]:
            dates["date_limite"] = _normaliser_date(m_lim.group(1))

        return dates

    # ----------------------------------------------------------------
    # Extraction ciblée : Rekrute.com
    # ----------------------------------------------------------------

    def _html_rekrute(self, mot_cle: str, ville: str) -> str:
        """HTML de la recherche Rekrute : requests d'abord, repli Camoufox si refusé / timeout."""
        # Étape 1 : cookies de session d'accueil
        self._requete_securisee("https://www.rekrute.com/")

        params = {"s": "1", "p": "1", "o": "1", "keyword": mot_cle}
        if ville and ville.lower() != "all":
            params["city"] = ville
        url = "https://www.rekrute.com/offres.html"

        resp = self._requete_securisee(url, params=params)
        if resp:
            return resp.text

        if CAMOUFOX_DISPONIBLE:
            url_complete = f"{url}?{urlencode(params)}"
            if self._est_domaine_suspendu(url_complete):
                return ""
            cle_cache = construire_cle_cache(url_complete)
            html_cache = self.api_cache.get(cle_cache)
            if isinstance(html_cache, str):
                return html_cache
            journal.info("Rekrute.com — requests refusé ou en timeout, repli sur Camoufox.")
            try:
                html = fetch_html(
                    url_complete,
                    proxy=os.environ.get("SCRAPER_PROXY", "").strip() or None,
                    profile=None,
                )
                if html and not detect_block(None, html):
                    self.api_cache.set(cle_cache, html)
                    return html
                journal.info("Rekrute.com — bloqué même via Camoufox.")
            except Exception as exc:
                journal.warning("Rekrute.com — erreur Camoufox : %s", exc)
        return ""

    def _appliquer_detail_offre(self, o: dict, texte: str, texte_competences: Optional[str] = None) -> None:
        """Applique le texte d'une page d'offre : description, compétences, expérience, formation.

        Contrat et mode de travail ne sont modifiés QUE par un champ explicite de la page
        (« Contrat proposé : … ») : le reste de la page (filtres, menus) contient CDI, CDD, stage…
        """
        texte_utile = _retirer_presentation_entreprise(texte)  # sans le texte commun du recruteur
        o["description"] = (texte_competences or texte_utile)[:4000]
        analyse = self._analyser_offre_intelligente(o["titre"], texte_utile)
        for cle in ("formation_demandee", "experience_demandee"):
            o[cle] = analyse[cle]
        if texte_competences is not None and not os.environ.get("LLM_PROVIDER", "").strip():
            # compétences : uniquement ce qui est PROPRE à cette offre
            o["competences_demandees"] = _extraire_competences(_sans_accents(f"{o['titre']} {texte_competences}"))
        else:
            o["competences_demandees"] = analyse["competences_demandees"]
        lib = _lire_libelles(texte)
        if "contrat" in lib:
            o["type_contrat"] = _classer_contrat(o["titre"], "", lib["contrat"])
        if "mode" in lib:
            o["mode_travail"] = _classer_mode("", lib["mode"])

    def _appliquer_details(self, paires: list) -> int:
        """paires = [(offre, texte_de_la_page)]. Applique chaque page en ignorant, pour les
        compétences, les passages communs aux autres offres du lot (présentation du recruteur, bandeaux)."""
        utiles = [_retirer_presentation_entreprise(t) for _, t in paires]
        ensembles = [_ngrammes(u) for u in utiles]
        for i, (o, texte) in enumerate(paires):
            autres = set().union(*(g for j, g in enumerate(ensembles) if j != i)) if len(paires) > 1 else set()
            self._appliquer_detail_offre(o, texte, texte_competences=_retirer_passages_communs(utiles[i], autres))
        return len(paires)

    def _enrichir_rekrute_details(self, offres: list[dict]) -> None:
        """Ouvre chaque offre Rekrute UNE PAR UNE (requests, pauses de courtoisie) et l'enrichit.

        REKRUTE_MAX_DETAILS : nombre d'offres ouvertes (défaut 10, 0 = désactivé).
        """
        max_details = _env_int("REKRUTE_MAX_DETAILS", 10)
        if max_details <= 0 or not offres:
            return
        cibles = [o for o in offres if o.get("url")][:max_details]
        journal.info("Rekrute.com — ouverture de %d offre(s) une par une...", len(cibles))
        paires: list = []
        for i, o in enumerate(cibles, 1):
            resp = self._requete_securisee(o["url"])
            if not resp:
                continue
            if i == 1 and journal.isEnabledFor(logging.DEBUG):
                dossier_debug = _RACINE_PROJET / "data" / "debug"
                dossier_debug.mkdir(parents=True, exist_ok=True)
                (dossier_debug / "rekrute_detail_1.html").write_text(resp.text, encoding="utf-8")
            texte = _bloc_texte_offre(resp.text)
            if len(texte) < 200:
                continue
            paires.append((o, texte))
        nb_ok = self._appliquer_details(paires)
        journal.info("Rekrute.com — %d/%d offre(s) enrichie(s) depuis leur page.", nb_ok, len(cibles))

    def _scraper_rekrute(self, mot_cle: str, ville: str) -> list[dict]:
        """Scrape les offres récentes depuis Rekrute.com avec initialisation de session."""
        journal.info("Connexion à Rekrute.com (initialisation de session)...")
        html = self._html_rekrute(mot_cle, ville)
        if not html:
            journal.warning("Impossible d'accéder aux offres de Rekrute.com.")
            return []

        soup = BeautifulSoup(html, "html.parser")
        blocs = soup.select("li.post-id")
        if not blocs:
            blocs = soup.select("div.post-id") or soup.select("div.section-content li")

        if not blocs:
            journal.info("Aucun bloc d'annonce identifiable trouvé sur Rekrute.com.")
            return []

        offres: list[dict] = []
        horodatage = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        for bloc in blocs:
            # Recherche du titre et du lien de l'annonce
            lien = bloc.select_one("a.titreJob") or bloc.select_one("a[href*='/offre']") or bloc.select_one("h2 a") or bloc.select_one("a")
            if not lien:
                continue

            titre = _strip(lien.get_text())
            href = lien.get("href", "")

            # Élimination stricte des annonces parasites / publicitaires
            titre_lower = titre.lower()
            if not titre or len(titre) < 4:
                continue
            if any(p in titre_lower for p in ("lancer 4k", "sponsor", "pub", "banniere", "formation")):
                continue
            if not href or ("offre" not in href and "emploi" not in href):
                continue

            # Entreprise
            img_el = bloc.select_one("img.photo")
            nom_entreprise = ""
            if img_el:
                nom_entreprise = _strip(img_el.get("title") or img_el.get("alt", ""))
            if not nom_entreprise:
                comp_el = bloc.select_one("span.company") or bloc.select_one(".info a")
                if comp_el:
                    nom_entreprise = _strip(comp_el.get_text())

            if not nom_entreprise or any(p in nom_entreprise.lower() for p in ("lancer 4k", "pub", "sponsor")):
                continue

            # Extraction de la ville depuis le titre (format "… | Ville (Maroc)")
            ville_trouvee = ville
            if "|" in titre:
                partie_droite = titre.split("|")[-1].strip()
                m_ville = re.match(r"([^(]+)", partie_droite)
                if m_ville:
                    ville_candidate = m_ville.group(1).strip()
                    if ville_candidate and len(ville_candidate) >= 3:
                        ville_trouvee = ville_candidate
                titre = titre.rsplit("|", 1)[0].strip()

            # Ville et description / résumé
            info_div = bloc.select_one("div.info")
            resume_texte = ""

            if info_div:
                resume_texte = _strip(info_div.get_text())
                if ville_trouvee == ville:
                    v_detectee = _detecter_ville(resume_texte)
                    if v_detectee:
                        ville_trouvee = v_detectee

            ville_el = bloc.select_one("span.city") or bloc.select_one(".location")
            if ville_el:
                ville_trouvee = _strip(ville_el.get_text())

            url_complete = href if href.startswith("http") else f"https://www.rekrute.com{href}"

            # Dates de publication / limite
            dates = self._extraire_dates(bloc)

            # Analyse sémantique intelligente pour extraire compétences, expérience, formation
            analyse = self._analyser_offre_intelligente(titre, resume_texte)

            offre = _offre_vide()
            offre.update({
                "source": "Rekrute",
                "reference_externe": _generer_reference("Rekrute", url_complete),
                "titre": titre,
                "entreprise": nom_entreprise,
                "ville": _normaliser_ville(ville_trouvee),
                "description": resume_texte if resume_texte else f"Offre d'emploi : {titre} chez {nom_entreprise}.",
                "competences_demandees": analyse["competences_demandees"],
                "formation_demandee": analyse["formation_demandee"],
                "experience_demandee": analyse["experience_demandee"],
                "type_contrat": analyse["type_contrat"],
                "mode_travail": analyse["mode_travail"],
                "date_publication": dates.get("date_publication"),
                "date_limite": dates.get("date_limite"),
                "url": url_complete,
                "date_collecte": horodatage,
            })
            offres.append(offre)

        self._enrichir_rekrute_details(offres)
        journal.info("Rekrute.com : %d offre(s) extraite(s) avec succès.", len(offres))
        return offres

    # ----------------------------------------------------------------
    # Extraction ciblée : Emploi.ma (Camoufox + profil persistant)
    # ----------------------------------------------------------------

    def _parser_emploi_html(self, html: str, ville: str) -> list[dict]:
        """Transforme le HTML d'une page de résultats Emploi.ma en offres structurées."""
        soup = BeautifulSoup(html, "html.parser")

        # Stratégie de détection des conteneurs d'offres (ordre de priorité)
        blocs = (
            soup.select("div.card-job")
            or soup.select("div.job-description-wrapper")
            or soup.select("div.views-row")
        )

        # Fallback structurel : remonter depuis les liens d'offres vers leur conteneur parent
        if not blocs:
            liens_offres = soup.select('a[href*="/offre-emploi-maroc/"]')
            if not liens_offres:
                liens_offres = soup.select('a[href*="/offre-emploi"]')
            parents_vus: set[int] = set()
            blocs_fallback = []
            for lien_a in liens_offres:
                parent = lien_a.find_parent(["div", "article", "li", "section"])
                if parent and id(parent) not in parents_vus:
                    parents_vus.add(id(parent))
                    blocs_fallback.append(parent)
            blocs = blocs_fallback
            if blocs:
                journal.debug(
                    "Emploi.ma — fallback structurel : %d conteneur(s) via liens d'offres.",
                    len(blocs),
                )

        # Diagnostic si toujours 0 bloc
        if not blocs:
            titre_page = soup.title.string if soup.title else "N/A"
            journal.debug("Emploi.ma — titre de la page : %s", titre_page)
            for idx, a in enumerate(soup.select("a[href]")[:5], 1):
                journal.debug(
                    "Emploi.ma — lien [%d] href=%s texte=%s",
                    idx, a.get("href", ""), _strip(a.get_text())[:60],
                )
            journal.info("Aucun bloc d'annonce identifiable trouvé sur Emploi.ma.")
            return []

        offres: list[dict] = []
        horodatage = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        for bloc in blocs:
            # ── Titre et lien ──
            lien = (
                bloc.select_one("h3 a")
                or bloc.select_one('a[href*="/offre-emploi-maroc/"]')
                or bloc.select_one('a[href*="/offre-emploi"]')
                or bloc.select_one("h2 a")
                or bloc.select_one("a.job-title")
                or bloc.select_one("a")
            )
            if not lien:
                continue

            titre = _strip(lien.get_text())
            href = lien.get("href", "")
            if not titre or len(titre) < 4:
                continue

            titre_lower = titre.lower()
            if any(p in titre_lower for p in ("sponsor", "pub", "banniere", "formation continue", "cookies")):
                continue

            # ── Entreprise ──
            comp_el = (
                bloc.select_one("a.card-job-company")
                or bloc.select_one("div.company-name")
                or bloc.select_one('a[href*="/recruteur/"]')
                or bloc.select_one("span.company-name")
                or bloc.select_one(".company")
            )
            entreprise = _strip(comp_el.get_text()) if comp_el else "Confidentiel"
            if not entreprise:
                entreprise = "Confidentiel"

            # ── Localisation ──
            ville_trouvee = ville
            loc_el = (
                bloc.select_one("span.location")
                or bloc.select_one(".city")
                or bloc.select_one(".job-location")
                or bloc.select_one("div.location")
            )
            if loc_el:
                ville_trouvee = _strip(loc_el.get_text())
            else:
                for el in bloc.select("li, span, div, small"):
                    texte_el = _strip(el.get_text())
                    bas = texte_el.lower()
                    m_region = re.search(r"r[ée]gion\s+de\s+(\w[\w\s-]*)", bas)
                    if m_region:
                        ville_trouvee = m_region.group(1).strip().title()
                        break
                    m_ville_label = re.search(r"ville\s*:\s*(\w[\w\s-]*)", bas)
                    if m_ville_label:
                        ville_trouvee = m_ville_label.group(1).strip().title()
                        break
                    if len(texte_el) < 80:
                        v_detectee = _detecter_ville(texte_el)
                        if v_detectee:
                            ville_trouvee = v_detectee
                            break

            # La ville est presque toujours en fin de titre : « Comptable - Nador »
            segments = [sg.strip() for sg in re.split(r"\s[-–—]\s", titre)[1:] if sg.strip()]
            for sg in segments:
                v_titre = _detecter_ville(sg)
                if v_titre:
                    ville_trouvee = v_titre
                    break
            else:
                if segments and len(segments[-1].split()) <= 3:
                    ville_trouvee = segments[-1]

            # ── Description ──
            desc_el = (
                bloc.select_one("div.card-job-description")
                or bloc.select_one("div.job-description")
                or bloc.select_one("div.field-content")
                or bloc.select_one("p")
                or bloc.select_one(".description")
            )
            description = _strip(desc_el.get_text()) if desc_el else ""
            if not description:
                texte_bloc = _strip(bloc.get_text())
                if titre in texte_bloc:
                    description = texte_bloc.replace(titre, "", 1).strip()
                else:
                    description = texte_bloc
                description = description[:500] if description else f"Poste de {titre} à {ville_trouvee}."

            url_complete = href if href.startswith("http") else f"https://www.emploi.ma{href}"

            # Dates
            dates = self._extraire_dates(bloc)

            # Analyse sémantique intelligente
            analyse = self._analyser_offre_intelligente(titre, description)

            offre = _offre_vide()
            offre.update({
                "source": "Emploi.ma",
                "reference_externe": _generer_reference("Emploi.ma", url_complete),
                "titre": titre,
                "entreprise": entreprise,
                "ville": _normaliser_ville(ville_trouvee),
                "description": description,
                "competences_demandees": analyse["competences_demandees"],
                "formation_demandee": analyse["formation_demandee"],
                "experience_demandee": analyse["experience_demandee"],
                "type_contrat": analyse["type_contrat"],
                "mode_travail": analyse["mode_travail"],
                "date_publication": dates.get("date_publication"),
                "date_limite": dates.get("date_limite"),
                "url": url_complete,
                "date_collecte": horodatage,
            })
            offres.append(offre)

        return offres

    @staticmethod
    def _texte_offre_emploi(html: str) -> str:
        """Texte utile d'une page d'offre Emploi.ma (bloc autour du titre, sans menus)."""
        return _bloc_texte_offre(html)

    def _enrichir_emploi_details(self, offres: list[dict]) -> None:
        """Ouvre chaque offre Emploi.ma UNE PAR UNE (même navigateur, même profil Cloudflare)
        puis enrichit description, compétences, expérience, formation, contrat et dates.

        EMPLOI_MAX_DETAILS : nombre d'offres ouvertes (défaut 10, 0 = désactivé).
        """
        max_details = _env_int("EMPLOI_MAX_DETAILS", 10)
        if max_details <= 0 or not offres:
            return
        try:
            from app.services.camoufox_client import fetch_pages
        except ImportError:
            return

        cibles = [o for o in offres if o.get("url")][:max_details]
        urls = [o["url"] for o in cibles]
        journal.info("Emploi.ma — ouverture de %d offre(s) une par une...", len(urls))
        try:
            pages = self._fetch_pages_avec_cache(
                fetch_pages,
                urls,
                proxy=os.environ.get("SCRAPER_PROXY", "").strip() or None,
                delai=(2.5, 5.0),
                profil="emploi",
                anti_bot=True,
            )
        except Exception as exc:
            journal.warning("Emploi.ma — pages de détail non récupérées : %s", exc)
            return

        paires: list = []
        for i, o in enumerate(cibles, 1):
            info = pages.get(o["url"], {})
            html = info.get("html", "")
            if not html or info.get("blocked"):
                continue
            if i == 1 and journal.isEnabledFor(logging.DEBUG):
                dossier_debug = _RACINE_PROJET / "data" / "debug"
                dossier_debug.mkdir(parents=True, exist_ok=True)
                (dossier_debug / "emploi_detail_1.html").write_text(html, encoding="utf-8")
            texte = self._texte_offre_emploi(html)
            if len(texte) < 200:
                continue
            paires.append((o, texte))
            dates = self._extraire_dates(BeautifulSoup(html, "html.parser"))
            o["date_publication"] = dates.get("date_publication") or o.get("date_publication")
            o["date_limite"] = dates.get("date_limite") or o.get("date_limite")
        nb_ok = self._appliquer_details(paires)
        journal.info("Emploi.ma — %d/%d offre(s) enrichie(s) depuis leur page.", nb_ok, len(cibles))

    def _rechercher_emploi_ma(self, mot_cle: str, cookies, proxy) -> str:
        """Saisit le mot-clé dans le champ de recherche d'Emploi.ma et retourne la page de résultats.

        Évite de connaître les paramètres d'URL du site : l'URL obtenue est journalisée
        (à reprendre dans EMPLOI_MA_URL avec {mot_cle}).
        """
        url_recherche = "https://www.emploi.ma/recherche-jobs-maroc"
        if self._est_domaine_suspendu(url_recherche):
            return ""
        session_id = str(cookies) if cookies else None
        cle_cache = construire_cle_cache(url_recherche, {"q": mot_cle}, session_id=session_id)
        html_cache = self.api_cache.get(cle_cache)
        if isinstance(html_cache, str):
            return html_cache
        try:
            from app.services.camoufox_client import fetch_recherche
        except ImportError:
            return ""
        try:
            html, url_finale, blocage = fetch_recherche(
                url_recherche, mot_cle, cookies=cookies, proxy=proxy)
        except Exception as exc:
            journal.warning("Emploi.ma — recherche par le champ du site impossible : %s", exc)
            return ""
        if blocage == "http_429":
            self._suspendre_domaine_429(url_recherche)
            return ""
        if blocage or not html or len(html) < 500:
            return ""
        self.api_cache.set(cle_cache, html)
        journal.info("Emploi.ma — recherche « %s » via le champ du site : %s", mot_cle, url_finale)
        journal.info("Astuce : EMPLOI_MA_URL=<cette URL, avec {mot_cle} à la place du mot> évite cette étape.")
        return html

    def _scraper_emploi_ma(self, mot_cle: str, ville: str) -> list[dict]:
        """Scrape Emploi.ma via Camoufox (Firefox anti-détection + profil Cloudflare persistant).

        Si Cloudflare bloque encore : lancez UNE FOIS le warmup en fenêtre visible
        (voir l'en-tête du fichier), puis relancez la collecte.
        """
        if not CAMOUFOX_DISPONIBLE:
            journal.warning(
                "Camoufox non installé — Emploi.ma ignoré. "
                "Installez-le avec : pip install 'camoufox[geoip]' && python -m camoufox fetch"
            )
            return []

        journal.info("Connexion à Emploi.ma via Camoufox (Firefox anti-détection)...")

        base = "https://www.emploi.ma/recherche-jobs-maroc"
        query_parts = []
        if mot_cle:
            query_parts.append(f"keyword={quote_plus(mot_cle)}")
        if ville and ville.lower() != "all":
            query_parts.append(f"city={quote_plus(ville)}")
        url_recherche = base + ("?" + "&".join(query_parts) if query_parts else "")
        # URL de recherche personnalisée (copiée depuis la barre d'adresse après une recherche
        # sur emploi.ma), avec les marqueurs {mot_cle} et {ville}
        modele = os.environ.get("EMPLOI_MA_URL", "").strip()
        if modele:
            url_recherche = (modele.replace("{mot_cle}", quote_plus(mot_cle or ""))
                                   .replace("{ville}", quote_plus(ville or "")))

        proxy = os.environ.get("SCRAPER_PROXY", "").strip() or None
        cookies = os.environ.get("EMPLOI_MA_COOKIES", "").strip() or None

        def charger(url: str) -> str:
            if self._est_domaine_suspendu(url):
                return ""
            session_id = str(cookies) if cookies else None
            cle_cache = construire_cle_cache(url, session_id=session_id)
            html_cache = self.api_cache.get(cle_cache)
            if isinstance(html_cache, str):
                return html_cache
            try:
                html = fetch_html(
                    url, cookies=cookies, challenge_timeout=90, timeout=60, proxy=proxy,
                )
            except Exception as exc:
                journal.warning("Emploi.ma — erreur Camoufox : %s", exc)
                return ""
            if not html or len(html) < 500:
                journal.warning("Emploi.ma — aucun contenu HTML récupéré.")
                return ""
            vendeur = detect_block(None, html)
            if vendeur == "http_429":
                self._suspendre_domaine_429(url)
                return ""
            if vendeur:
                journal.info(
                    "Emploi.ma — protection %s non résolue. Lancez une fois le warmup visible : "
                    "python -m app.services.camoufox_client --warmup",
                    vendeur,
                )
                return ""
            self.api_cache.set(cle_cache, html)
            return html

        # Recherche faite par le site lui-même (URL personnalisée ou champ de recherche) :
        # inutile de filtrer une seconde fois en local.
        filtrage_site = bool(modele)
        html = ""
        if mot_cle and not modele:
            html = self._rechercher_emploi_ma(mot_cle, cookies, proxy)
            filtrage_site = bool(html)
        if not html:
            html = charger(url_recherche)
        if not html:
            return []
        offres = self._parser_emploi_html(html, ville)

        # Paramètres de recherche non reconnus par le site : page de base + filtre local par mot-clé
        if not offres and query_parts and not filtrage_site:
            journal.info("Emploi.ma — 0 offre avec filtres, nouvelle tentative sans paramètres.")
            html = charger(base)
            if html:
                toutes = self._parser_emploi_html(html, ville)
                mot = _sans_accents(mot_cle or "")
                offres = [o for o in toutes
                          if mot in _sans_accents(f"{o['titre']} {o['description']}")] or toutes

        # Le site peut ignorer le mot-clé : filtre local (EMPLOI_MA_FILTRE=false pour le désactiver)
        if (mot_cle and not filtrage_site
                and os.environ.get("EMPLOI_MA_FILTRE", "true").strip().lower() not in ("0", "false", "non")):
            mot = _sans_accents(mot_cle)
            avant = len(offres)
            offres = [o for o in offres
                      if mot in _sans_accents(f"{o['titre']} {o['description']}")]
            journal.info("Emploi.ma — filtre local « %s » : %d/%d offre(s) conservée(s).",
                         mot_cle, len(offres), avant)
        self._enrichir_emploi_details(offres)
        journal.info("Emploi.ma : %d offre(s) extraite(s) avec succès via Camoufox.", len(offres))
        return offres

    # ----------------------------------------------------------------
    # Extraction ciblée : LinkedIn (Camoufox + cookies li_at)
    # ----------------------------------------------------------------

    @staticmethod
    def _extraire_urls_linkedin(html: str) -> list[str]:
        """URLs des offres (/jobs/view/<id>/) présentes dans une page de résultats."""
        soup = BeautifulSoup(html, "html.parser")
        vus: set[str] = set()
        urls: list[str] = []
        for a in soup.select('a[href*="/jobs/view/"]'):
            href = a.get("href", "").split("?")[0]
            if not href:
                continue
            if not href.startswith("http"):
                href = f"https://www.linkedin.com{href}"
            if href not in vus:
                vus.add(href)
                urls.append(href)
        # Mise en page connectée : l'identifiant est dans un attribut data-*
        for li in soup.select("[data-occludable-job-id], [data-job-id]"):
            jid = li.get("data-occludable-job-id") or li.get("data-job-id")
            if jid:
                href = f"https://www.linkedin.com/jobs/view/{jid}/"
                if href not in vus:
                    vus.add(href)
                    urls.append(href)
        return urls

    def _urls_linkedin(self, mot_cle: str, ville: str) -> list[str]:
        """Génère les URLs de recherche LinkedIn Jobs à scraper (paramètres encodés)."""
        base = "https://www.linkedin.com/jobs/search/"
        params = []
        if mot_cle:
            params.append(f"keywords={quote_plus(mot_cle)}")
        if ville and ville.lower() != "all":
            params.append(f"location={quote_plus(ville + ', Maroc')}")
        else:
            params.append(f"location={quote_plus('Maroc')}")
        params.append("f_TPR=r604800")  # dernière semaine (plus de filtre f_WT : il limitait au télétravail)
        params.append("sortBy=DD")      # plus récentes d'abord
        return [base + "?" + "&".join(params)]

    @staticmethod
    def _id_offre_linkedin(url: str, carte=None) -> str:
        """Identifiant numérique d'une offre LinkedIn (attribut data-entity-urn ou fin de l'URL)."""
        if carte is not None:
            m = re.search(r"(\d{6,})$", carte.get("data-entity-urn") or "")
            if m:
                return m.group(1)
        m = re.search(r"(\d{6,})/?$", url.split("?")[0])
        return m.group(1) if m else ""

    def _scraper_linkedin(self, mot_cle: str, ville: str) -> list[dict]:
        """Aiguillage LinkedIn : mode « guest » (défaut, sans connexion) ou « session » (cookies).

        LINKEDIN_MODE=guest   → points d'entrée publics jobs-guest (stables, sans compte)
        LINKEDIN_MODE=session → page connectée (dépend de la mise en page de LinkedIn)
        """
        mode = os.environ.get("LINKEDIN_MODE", "guest").strip().lower()
        if mode == "session":
            return self._scraper_linkedin_session(mot_cle, ville)
        return self._scraper_linkedin_guest(mot_cle, ville)

    def _scraper_linkedin_guest(self, mot_cle: str, ville: str) -> list[dict]:
        """Scrape LinkedIn Jobs via l'API publique « jobs-guest » (aucun cookie nécessaire).

        Variables : LINKEDIN_PAGES (défaut 3, 10 offres/page), LINKEDIN_MAX_JOBS (25),
        LINKEDIN_MAX_DETAILS (10 pages de description, 0 = aucune).
        """
        try:
            from app.services.camoufox_client import fetch_pages
        except ImportError:
            fetch_pages = None  # type: ignore[assignment]
        if not CAMOUFOX_DISPONIBLE or fetch_pages is None:
            journal.warning("Camoufox indisponible — LinkedIn ignoré.")
            return []

        proxy = os.environ.get("SCRAPER_PROXY", "").strip() or None
        nb_pages = max(1, _env_int("LINKEDIN_PAGES", 3))
        max_jobs = _env_int("LINKEDIN_MAX_JOBS", 25)
        max_details = _env_int("LINKEDIN_MAX_DETAILS", 10)
        lieu = "Morocco" if (not ville or ville.lower() == "all") else f"{ville}, Morocco"

        base = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
        urls = [
            f"{base}?keywords={quote_plus(mot_cle or '')}&location={quote_plus(lieu)}"
            f"&f_TPR=r604800&sortBy=DD&start={10 * i}"
            for i in range(nb_pages)
        ]

        journal.info("Connexion à LinkedIn (API publique jobs-guest, %d page(s))...", nb_pages)
        try:
            pages = self._fetch_pages_avec_cache(fetch_pages, urls, proxy=proxy, delai=(6.0, 12.0))
        except Exception as exc:
            journal.warning("LinkedIn — erreur Camoufox : %s", exc)
            return []
        if not pages:
            return []

        horodatage = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        offres: list[dict] = []
        ids: list[str] = []
        vus: set[str] = set()

        for i, u in enumerate(urls):
            info = pages.get(u, {})
            html = info.get("html", "")
            journal.debug("LinkedIn — page %d : HTTP %s, %d car., %d carte(s) base-card",
                          i + 1, info.get("status"), len(html), html.count("base-card"))
            if journal.isEnabledFor(logging.DEBUG) and html:
                dossier_debug = _RACINE_PROJET / "data" / "debug"
                dossier_debug.mkdir(parents=True, exist_ok=True)
                (dossier_debug / f"linkedin_guest_{i + 1}.html").write_text(html, encoding="utf-8")
            if info.get("status") in (401, 403, 429, 999):
                journal.warning("LinkedIn — accès refusé (HTTP %s). Réessayez plus tard ou "
                                "utilisez SCRAPER_PROXY.", info.get("status"))
                break

            soup = BeautifulSoup(html, "html.parser")
            for carte in soup.select("div.base-card") or soup.select("li"):
                a = carte.select_one("a.base-card__full-link") or carte.select_one('a[href*="/jobs/view/"]')
                t = carte.select_one("h3.base-search-card__title")
                if not (a and t):
                    continue
                url_offre = a.get("href", "").split("?")[0]
                if not url_offre or url_offre in vus:
                    continue
                vus.add(url_offre)
                if len(offres) >= max_jobs:
                    break

                titre = _strip(t.get_text())
                if not titre or len(titre) < 4:
                    continue
                c = carte.select_one("h4.base-search-card__subtitle")
                l = carte.select_one("span.job-search-card__location")
                d = carte.select_one("time")

                offre = _offre_vide()
                offre.update({
                    "source": "LinkedIn",
                    "reference_externe": _generer_reference("LinkedIn", url_offre),
                    "titre": titre,
                    "entreprise": _strip(c.get_text()) if c else "Confidentiel",
                    "ville": _normaliser_ville(_strip(l.get_text()) if l else ville),
                    "description": f"Offre LinkedIn : {titre}.",
                    "date_publication": _normaliser_date(d.get("datetime")) if d else None,
                    "url": url_offre,
                    "date_collecte": horodatage,
                })
                offres.append(offre)
                ids.append(self._id_offre_linkedin(url_offre, carte))

        if not offres:
            journal.info("LinkedIn (guest) : aucune offre trouvée.")
            return []

        # Descriptions complètes : une session Camoufox pour toutes les offres
        a_detailler = [(o, jid) for o, jid in zip(offres, ids) if jid][:max(0, max_details)]
        if a_detailler:
            urls_det = [f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{jid}"
                        for _, jid in a_detailler]
            journal.info("LinkedIn — récupération de %d description(s)...", len(urls_det))
            try:
                details = self._fetch_pages_avec_cache(fetch_pages, urls_det, proxy=proxy, delai=(6.0, 12.0))
            except Exception as exc:
                journal.warning("LinkedIn — descriptions non récupérées : %s", exc)
                details = {}
            lot_linkedin: list = []
            for (offre, jid), u_det in zip(a_detailler, urls_det):
                html_det = details.get(u_det, {}).get("html", "")
                if not html_det:
                    continue
                s = BeautifulSoup(html_det, "html.parser")
                bloc_desc = s.select_one("div.show-more-less-html__markup, div.description__text")
                description = _strip(bloc_desc.get_text(" ")) if bloc_desc else ""
                criteres = " ".join(_strip(x.get_text()) for x in
                                    s.select("span.description__job-criteria-text"))
                if description:
                    offre["description"] = description
                lot_linkedin.append((offre, description, criteres))

            # « À propos de … » et bandeaux communs à plusieurs offres : ignorés pour les compétences
            ensembles_li = [_ngrammes(d) for _, d, _ in lot_linkedin]
            for i, (offre, description, criteres) in enumerate(lot_linkedin):
                autres = set().union(*(g for j, g in enumerate(ensembles_li) if j != i)) if len(lot_linkedin) > 1 else set()
                texte_comp = _retirer_passages_communs(description, autres)
                texte_analyse = f"{description} {criteres}"
                analyse = self._analyser_offre_intelligente(offre["titre"], texte_analyse)
                if os.environ.get("LLM_PROVIDER", "").strip():
                    offre["competences_demandees"] = analyse["competences_demandees"]
                else:
                    offre["competences_demandees"] = _extraire_competences(
                        _sans_accents(f"{offre['titre']} {texte_comp} {criteres}"))
                offre["formation_demandee"] = analyse["formation_demandee"]
                offre["experience_demandee"] = analyse["experience_demandee"]
                offre["type_contrat"] = analyse["type_contrat"]
                offre["mode_travail"] = analyse["mode_travail"]
                # Type d'emploi indiqué par LinkedIn (en anglais) : prioritaire sur la détection
                crit = criteres.lower()
                if "internship" in crit:
                    offre["type_contrat"] = "Stage PFE"
                elif "contract" in crit or "temporary" in crit:
                    offre["type_contrat"] = "CDD"

        # Offres sans description détaillée : analyse du titre seul
        for offre in offres:
            if not offre["competences_demandees"]:
                analyse = self._analyser_offre_intelligente(offre["titre"], offre["description"])
                for cle in ("competences_demandees", "formation_demandee",
                            "experience_demandee", "type_contrat", "mode_travail"):
                    offre[cle] = analyse[cle]

        journal.info("LinkedIn : %d offre(s) extraite(s) (API publique).", len(offres))
        return offres

    def _scraper_linkedin_session(self, mot_cle: str, ville: str) -> list[dict]:
        """Scrape LinkedIn Jobs via Camoufox avec cookies de session.

        Nécessite LINKEDIN_LI_AT (DevTools > Application > Cookies > linkedin.com > li_at).
        """
        li_at = os.environ.get("LINKEDIN_LI_AT", "").strip()
        if not li_at and not _profil_linkedin_pret():
            journal.debug(
                "LinkedIn ignoré : ni LINKEDIN_LI_AT ni profil connecté "
                "(python -m app.services.camoufox_client --linkedin-login)."
            )
            return []

        if not CAMOUFOX_DISPONIBLE:
            journal.warning(
                "Camoufox non installé — LinkedIn ignoré. "
                "Installez-le avec : pip install 'camoufox[geoip]' && python -m camoufox fetch"
            )
            return []

        jsessionid = (os.environ.get("LINKEDIN_JSESSION", "") or os.environ.get("LINKEDIN_JSESSIONID", "")).strip()
        proxy = os.environ.get("SCRAPER_PROXY", "").strip() or None
        max_jobs = _env_int("LINKEDIN_MAX_JOBS", 25)
        max_details = _env_int("LINKEDIN_MAX_DETAILS", 10)

        journal.info("Connexion à LinkedIn via Camoufox (cookies de session)...")

        offres: list[dict] = []
        vus: set[str] = set()
        horodatage = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        session_id = f"{li_at}:{jsessionid}" if (li_at or jsessionid) else "linkedin_profile"
        for url_recherche in self._urls_linkedin(mot_cle, ville):
            if self._est_domaine_suspendu(url_recherche):
                continue
            cle_cache = construire_cle_cache(url_recherche, session_id=session_id)
            res = self.api_cache.get(cle_cache)
            if not isinstance(res, dict):
                try:
                    res = fetch_linkedin_session(
                        url_recherche,
                        li_at=li_at,
                        jsessionid=jsessionid,
                        timeout=45,
                        proxy=proxy,
                        max_details=max_details,
                        extract_urls=self._extraire_urls_linkedin,
                    )
                except Exception as exc:
                    journal.warning("LinkedIn — erreur Camoufox : %s", exc)
                    continue
                if res.get("html") and not res.get("walled") and len(res["html"]) >= 1000:
                    self.api_cache.set(cle_cache, res)

            html = res.get("html", "")
            if journal.isEnabledFor(logging.DEBUG):
                dossier_debug = _RACINE_PROJET / "data" / "debug"
                dossier_debug.mkdir(parents=True, exist_ok=True)
                (dossier_debug / "linkedin_liste.html").write_text(html or "", encoding="utf-8")
                journal.debug(
                    "LinkedIn — HTML sauvegardé dans data/debug/linkedin_liste.html "
                    "(%d car., %d lien(s) /jobs/view/, url finale=%s)",
                    len(html or ""), (html or "").count("/jobs/view/"), res.get("final_url", "?"),
                )
            if res.get("walled") and not html:
                journal.warning(
                    "LinkedIn — authwall/checkpoint : session expirée ou compte à vérifier. "
                    "Reconnectez-vous avec : python -m app.services.camoufox_client --linkedin-login"
                )
                continue
            if not html or len(html) < 1000:
                journal.warning("LinkedIn — contenu HTML trop court ou vide.")
                continue

            soup = BeautifulSoup(html, "html.parser")

            # Cartes d'offres (mise en page connectée puis invitée)
            blocs = (
                soup.select("li[data-occludable-job-id]")
                or soup.select("div.job-card-container")
                or soup.select("li.jobs-search-results__list-item")
                or soup.select("div.base-card")
                or soup.select("ul.jobs-search__results-list > li")
            )

            if not blocs:
                parents_vus: set[int] = set()
                for a in soup.select('a[href*="/jobs/view/"]'):
                    parent = a.find_parent(["div", "li", "article"])
                    if parent and id(parent) not in parents_vus:
                        parents_vus.add(id(parent))
                        blocs.append(parent)

            if not blocs:
                journal.info("LinkedIn — aucun bloc d'offre identifiable.")
                continue

            journal.debug("LinkedIn — %d bloc(s) d'offre candidat(s) à analyser.", len(blocs))
            for bloc in blocs:
                if len(offres) >= max_jobs:
                    break

                lien = (
                    bloc.select_one('a[href*="/jobs/view/"]')
                    or bloc.select_one("a.job-card-container__link")
                    or bloc.select_one("a.base-card__full-link")
                    or bloc.select_one("a")
                )
                jid = bloc.get("data-occludable-job-id") or bloc.get("data-job-id")
                href = lien.get("href", "") if lien else ""
                if href:
                    url_complete = (href if href.startswith("http") else f"https://www.linkedin.com{href}").split("?")[0]
                elif jid:
                    url_complete = f"https://www.linkedin.com/jobs/view/{jid}/"
                else:
                    continue
                if url_complete in vus:
                    continue

                # Titre : sélecteurs dédiés d'abord (le texte du lien est souvent dupliqué par LinkedIn)
                titre_el = (
                    bloc.select_one("h3.base-search-card__title")
                    or bloc.select_one("a.job-card-container__link strong")
                    or bloc.select_one("a.job-card-list__title")
                    or bloc.select_one(".job-card-list__title")
                    or bloc.select_one("strong")
                )
                titre = _strip(titre_el.get_text()) if titre_el else _strip(lien.get_text() if lien else "")
                if not titre or len(titre) < 4:
                    continue
                if any(p in titre.lower() for p in ("promoted", "sponsor")):
                    continue
                vus.add(url_complete)

                # Entreprise
                comp_el = (
                    bloc.select_one("h4.base-search-card__subtitle")
                    or bloc.select_one(".artdeco-entity-lockup__subtitle")
                    or bloc.select_one("span.job-card-container__primary-description")
                    or bloc.select_one("a.job-card-container__company-name")
                    or bloc.select_one(".company-name")
                )
                entreprise = _strip(comp_el.get_text()) if comp_el else "Confidentiel"

                # Localisation
                loc_el = (
                    bloc.select_one("span.job-search-card__location")
                    or bloc.select_one(".artdeco-entity-lockup__caption")
                    or bloc.select_one("span.job-card-container__metadata-item")
                    or bloc.select_one(".job-card-container__metadata-wrapper")
                )
                ville_trouvee = _strip(loc_el.get_text()) if loc_el else ville

                # Description : page de détail si visitée, sinon résumé de la carte
                description = ""
                detail_html = res.get("details", {}).get(url_complete)
                if detail_html:
                    ds = BeautifulSoup(detail_html, "html.parser").select_one(
                        "div.show-more-less-html__markup, div.jobs-description__content, "
                        "div.jobs-box__html-content, article.jobs-description__container"
                    )
                    description = _strip(ds.get_text(" ")) if ds else ""
                if not description:
                    desc_el = (
                        bloc.select_one("div.job-card-container__job-insight-text")
                        or bloc.select_one("p.job-result-card__snippet")
                        or bloc.select_one("div.base-search-card__metadata")
                    )
                    description = _strip(desc_el.get_text()) if desc_el else f"Offre LinkedIn : {titre}"

                # Date de publication
                date_el = bloc.select_one("time") or bloc.select_one("span.job-search-card__listdate")
                date_pub = None
                if date_el:
                    date_pub = _normaliser_date(date_el.get("datetime", "") or _strip(date_el.get_text()))

                analyse = self._analyser_offre_intelligente(titre, description)

                offre = _offre_vide()
                offre.update({
                    "source": "LinkedIn",
                    "reference_externe": _generer_reference("LinkedIn", url_complete),
                    "titre": titre,
                    "entreprise": entreprise,
                    "ville": _normaliser_ville(ville_trouvee),
                    "description": description,
                    "competences_demandees": analyse["competences_demandees"],
                    "formation_demandee": analyse["formation_demandee"],
                    "experience_demandee": analyse["experience_demandee"],
                    "type_contrat": analyse["type_contrat"],
                    "mode_travail": analyse["mode_travail"],
                    "date_publication": date_pub,
                    "url": url_complete,
                    "date_collecte": horodatage,
                })
                offres.append(offre)

            journal.info("LinkedIn : %d offre(s) extraite(s) depuis la recherche.", len(offres))

        return offres

    # ----------------------------------------------------------------
    # Fallback et Cache
    # ----------------------------------------------------------------

    def _charger_fallback(self, mot_cle: str, ville: str) -> list[dict]:
        """Charge les offres depuis le cache live récent ou la base de démonstration."""
        # 1. Vérifier le cache live
        if FICHIER_CACHE_LIVE.is_file():
            try:
                with open(FICHIER_CACHE_LIVE, "r", encoding="utf-8") as f:
                    cache_offres: list[dict] = json.load(f)
                if cache_offres:
                    journal.info("Chargement depuis le cache local live : %d offre(s) trouvée(s)", len(cache_offres))
                    filtrees = self._filtrer_liste(cache_offres, mot_cle, ville)
                    if filtrees:
                        return filtrees
            except Exception as err:
                journal.debug("Erreur lecture cache live : %s", err)

        # 2. Repli sur le dataset étalon `data/offres_demo.json`
        if not FICHIER_DEMO.is_file():
            journal.error("Dataset étalon introuvable : %s", FICHIER_DEMO)
            return []

        with open(FICHIER_DEMO, "r", encoding="utf-8") as f:
            toutes: list[dict] = json.load(f)

        journal.info(
            "Activation du fallback étalon : %d offre(s) disponible(s) dans %s",
            len(toutes), FICHIER_DEMO.name,
        )
        return self._filtrer_liste(toutes, mot_cle, ville)

    def _filtrer_liste(self, offres: list[dict], mot_cle: str, ville: str) -> list[dict]:
        """Filtre une liste d'offres selon le mot-clé et la ville demandés."""
        mot_cle_low = (mot_cle or "").lower()
        ville_low = (ville or "").lower()
        filtrees = []

        for offre in offres:
            titre = (offre.get("titre") or "").lower()
            comps = " ".join(offre.get("competences_demandees") or []).lower()
            desc = (offre.get("description") or "").lower()
            match_mc = (not mot_cle_low) or (mot_cle_low in titre or mot_cle_low in comps or mot_cle_low in desc)

            ville_offre = (offre.get("ville") or "").lower()
            match_ville = (
                not ville_low
                or ville_low == "all"
                or ville_low in ville_offre
                or ville_offre == "remote"
            )

            if match_mc and match_ville:
                filtrees.append(offre)

        return filtrees

    # ----------------------------------------------------------------
    # Méthodes UML publiques
    # ----------------------------------------------------------------

    def collecterOffres(
        self,
        mot_cle: str = "Data",
        ville: str = "Casablanca",
        sources: Optional[list[str]] = None,
    ) -> list[dict]:
        """Collecte les offres récentes correspondant au mot-clé et à la ville.

        Stratégie :
        1. Rekrute.com (requests + backoff, repli Camoufox).
        2. Emploi.ma (Camoufox + profil Cloudflare persistant).
        3. LinkedIn (Camoufox + cookies li_at).
        4. Nettoyage, déduplication inter-sources et mise en cache live.
        5. Si aucune source ne répond, bascule transparente sur le fallback local.

        `sources` : sous-ensemble de ["rekrute", "emploi", "linkedin"]
        (défaut : variable SCRAPER_SOURCES, sinon les trois).
        """
        if sources is None:
            sources = [s.strip().lower() for s in
                       os.environ.get("SCRAPER_SOURCES", "rekrute,emploi,linkedin").split(",")
                       if s.strip()]

        scrapers: dict[str, Callable[[str, str], list[dict]]] = {
            "rekrute": self._scraper_rekrute,
            "emploi": self._scraper_emploi_ma,
            "linkedin": self._scraper_linkedin,
        }

        offres_brutes: list[dict] = []
        self.bilan_sources = {}
        for nom in sources:
            fonction = scrapers.get(nom)
            if not fonction:
                journal.warning("Source inconnue ignorée : %s", nom)
                continue
            try:
                resultat = fonction(mot_cle, ville)
            except Exception as exc:
                journal.warning("Erreur imprévue lors du scraping %s : %s", nom, exc)
                resultat = []
            self.bilan_sources[nom] = len(resultat)
            offres_brutes.extend(resultat)

        journal.info("Bilan par source : %s", self.bilan_sources)

        # Vérification des résultats web
        if offres_brutes:
            journal.info("Agrégation web réussie : %d offre(s) brute(s) recueillie(s).", len(offres_brutes))
            offres_propres = self.nettoyerOffres(offres_brutes)
            offres_uniques = self.verifierDoublons(offres_propres)

            # Sauvegarde dans le cache live (fusion avec l'ancien cache : on ne perd pas les autres sources)
            try:
                a_cacher = list(offres_uniques)
                if FICHIER_CACHE_LIVE.is_file():
                    try:
                        with open(FICHIER_CACHE_LIVE, "r", encoding="utf-8") as f_old:
                            ancien = json.load(f_old)
                        if isinstance(ancien, list):
                            a_cacher = self.verifierDoublons(a_cacher + ancien)[:500]
                    except Exception as e_old:
                        journal.debug("Ancien cache illisible, il sera remplacé : %s", e_old)
                FICHIER_CACHE_LIVE.parent.mkdir(parents=True, exist_ok=True)
                with open(FICHIER_CACHE_LIVE, "w", encoding="utf-8") as f:
                    json.dump(a_cacher, f, ensure_ascii=False, indent=2)
                journal.info("Cache live mis à jour (%s) : %d offres conservées.", FICHIER_CACHE_LIVE.name, len(a_cacher))
            except Exception as e_cache:
                journal.warning("Impossible d'enregistrer le cache live : %s", e_cache)

            return offres_uniques

        # Fallback automatique
        journal.info("Portails distants indisponibles ou 0 offre web → Activation du mécanisme de secours.")
        offres_fallback = self._charger_fallback(mot_cle, ville)
        offres_propres = self.nettoyerOffres(offres_fallback)
        return self.verifierDoublons(offres_propres)

    def nettoyerOffres(self, offres: list[dict]) -> list[dict]:
        """Nettoie et normalise une liste d'offres brutes.

        Traitements appliqués :
        - Espaces superflus supprimés.
        - Ville normalisée (format Titlecase ou Remote).
        - Dates au format ISO YYYY-MM-DD.
        - Type de contrat et mode de travail normalisés.
        - Validation d'intégrité sur les champs indispensables.
        """
        propres: list[dict] = []

        for offre in offres:
            nettoyee = _offre_vide()

            nettoyee["source"] = _strip(offre.get("source", "Inconnue"))
            nettoyee["reference_externe"] = _strip(offre.get("reference_externe", ""))
            nettoyee["titre"] = _strip(offre.get("titre", ""))
            nettoyee["entreprise"] = _strip(offre.get("entreprise", ""))
            nettoyee["description"] = _strip(offre.get("description", ""))
            nettoyee["formation_demandee"] = _strip(offre.get("formation_demandee", "Non spécifiée"))
            nettoyee["experience_demandee"] = _strip(offre.get("experience_demandee", "Non spécifiée"))
            nettoyee["url"] = _strip(offre.get("url", ""))
            nettoyee["date_collecte"] = (
                _strip(offre.get("date_collecte", ""))
                or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            )

            # Normalisation géographique
            nettoyee["ville"] = _normaliser_ville(offre.get("ville", "Casablanca"))

            # Dates ISO
            nettoyee["date_publication"] = _normaliser_date(offre.get("date_publication"))
            nettoyee["date_limite"] = _normaliser_date(offre.get("date_limite"))

            # Type de contrat
            type_brut = _strip(offre.get("type_contrat", "")).lower()
            nettoyee["type_contrat"] = MAP_TYPE_CONTRAT.get(type_brut, offre.get("type_contrat", "CDI"))

            # Mode de travail
            mode_brut = _strip(offre.get("mode_travail", "")).lower()
            nettoyee["mode_travail"] = MAP_MODE_TRAVAIL.get(mode_brut, offre.get("mode_travail", "Présentiel"))

            # Compétences
            comps = offre.get("competences_demandees", [])
            if isinstance(comps, str):
                comps = [c.strip() for c in comps.split(",") if c.strip()]
            elif isinstance(comps, list):
                comps = [_strip(c) for c in comps if _strip(c)]
            else:
                comps = []
            nettoyee["competences_demandees"] = comps

            # Référence externe générée si absente
            if not nettoyee["reference_externe"] and nettoyee["url"]:
                nettoyee["reference_externe"] = _generer_reference(
                    nettoyee["source"], nettoyee["url"]
                )

            # Validation des champs obligatoires
            if all(nettoyee.get(c) for c in CHAMPS_OBLIGATOIRES):
                propres.append(nettoyee)
            else:
                manquants = [c for c in CHAMPS_OBLIGATOIRES if not nettoyee.get(c)]
                journal.debug(
                    "Offre écartée lors du nettoyage (manque %s) : %s",
                    ", ".join(manquants),
                    nettoyee.get("titre", "???")[:50]
                )

        return propres

    def verifierDoublons(self, offres: list[dict]) -> list[dict]:
        """Élimine les doublons via une empreinte SHA-256 sur `titre + entreprise + ville`.

        Conserve la première occurrence (y compris entre sources différentes).
        """
        vus: set[str] = set()
        uniques: list[dict] = []

        for offre in offres:
            titre = (offre.get("titre") or "").strip().lower()
            entreprise = (offre.get("entreprise") or "").strip().lower()
            ville = (offre.get("ville") or "").strip().lower()

            # Empreinte SHA-256 standardisée
            empreinte = f"{titre}|{entreprise}|{ville}"
            hash_dedup = hashlib.sha256(empreinte.encode("utf-8")).hexdigest()

            ref = (offre.get("reference_externe") or "").strip()
            url = (offre.get("url") or "").strip()

            # Vérification de l'unicité
            if hash_dedup in vus:
                journal.debug("Doublon éliminé par empreinte SHA-256 : %s", titre)
                continue
            if ref and ref in vus:
                journal.debug("Doublon éliminé par référence : %s", ref)
                continue
            if url and url in vus:
                journal.debug("Doublon éliminé par URL : %s", url)
                continue

            vus.add(hash_dedup)
            if ref:
                vus.add(ref)
            if url:
                vus.add(url)

            # Enrichissement avec l'empreinte pour le moteur de matching
            offre["hash_dedup"] = f"sha256:{hash_dedup}"
            uniques.append(offre)

        nb_doublons = len(offres) - len(uniques)
        if nb_doublons > 0:
            journal.info("%d doublon(s) éliminé(s) lors de la déduplication.", nb_doublons)

        return uniques


# ──────────────────────────────────────────────────────────────────────
# Point d'entrée : exécution directe
# ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse
    from collections import Counter

    parseur = argparse.ArgumentParser(description="Agent de collecte — Entretien Garanti (E5)")
    parseur.add_argument("--mot-cle", default="Data")
    parseur.add_argument("--ville", default="Casablanca")
    parseur.add_argument("--sources", default=None,
                         help="rekrute,emploi,linkedin (défaut : SCRAPER_SOURCES ou les trois)")
    parseur.add_argument("--debug", action="store_true")
    args = parseur.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s │ %(levelname)-7s │ %(name)s │ %(message)s",
        datefmt="%H:%M:%S",
    )

    agent = AgentCollecte()

    print("\n" + "═" * 70)
    print("  🔍  AGENT DE COLLECTE — Entretien Garanti (E5 Ingestion)")
    print("═" * 70)

    # Étape 1 : Collecte (scraping résilient + fallback automatique)
    print("\n📡  Étape 1 — Collecte des offres (Rekrute + Emploi.ma + LinkedIn)…")
    sources_cli = [s.strip().lower() for s in args.sources.split(",")] if args.sources else None
    offres_finales = agent.collecterOffres(mot_cle=args.mot_cle, ville=args.ville, sources=sources_cli)
    print(f"   → {len(offres_finales)} offre(s) qualifiée(s) obtenue(s)")
    print(f"   → bruts par source : {agent.bilan_sources}")
    print(f"   → après nettoyage  : {dict(Counter(o.get('source', '?') for o in offres_finales))}")

    # Résumé
    print("\n" + "─" * 70)
    print("  📊  RÉSUMÉ DES OFFRES COLLECTÉES")
    print("─" * 70)

    for i, offre in enumerate(offres_finales, 1):
        source_icon = {"Rekrute": "🟠", "Emploi.ma": "🔵", "LinkedIn": "🟦"}.get(offre.get("source", ""), "⚪")
        print(f"\n  [{i:02d}] {source_icon} {offre['titre']}")
        print(f"       🏢 {offre['entreprise']}  │  📍 {offre['ville']}  │  📋 {offre['type_contrat']}  │  💼 {offre['mode_travail']}")
        print(f"       🎓 {offre['formation_demandee']}  │  ⏳ {offre['experience_demandee']}")
        print(f"       📅 publiée : {offre.get('date_publication') or 'N/A'}  │  limite : {offre.get('date_limite') or 'N/A'}")
        print(f"       🔗 {offre['url'][:70]}…" if len(offre.get('url', '')) > 70 else f"       🔗 {offre.get('url', 'N/A')}")
        comps = offre.get("competences_demandees", [])
        if comps:
            print(f"       🛠️  {', '.join(comps[:8])}{'…' if len(comps) > 8 else ''}")

    # Sauvegarde dans data/offres_collectees.json (préserve la base complète data/offres_demo.json)
    print("\n" + "─" * 70)
    fichier_sortie = FICHIER_COLLECTEES
    fichier_sortie.parent.mkdir(parents=True, exist_ok=True)
    with open(fichier_sortie, "w", encoding="utf-8") as f:
        json.dump(offres_finales, f, ensure_ascii=False, indent=2)
    print(f"  💾  Résultat de collecte sauvegardé dans : {fichier_sortie.name}")
    print(f"  🔒  Dataset de référence intact : {FICHIER_DEMO.name}")

    print("\n" + "═" * 70)
    print(f"  ✅  Collecte terminée avec succès : {len(offres_finales)} offre(s) prête(s) pour le pipeline")
    print("═" * 70 + "\n")