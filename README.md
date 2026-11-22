# 🎯 Entretien Garanti — Agent IA de Candidature Automatique

> **Prototype d'agent IA** : Analyse intelligente de CV, scraping & matching d'offres d'emploi, génération de lettres de motivation personnalisées par LLM et suivi automatisé jusqu'au premier entretien.

---

## 🏛️ Architecture Globale du Projet

```text
entretien-garanti/
│
├── ⚙️ CONFIGURATION & DÉPLOIEMENT
│   ├── .git/                  ─── Historique et synchronisation avec GitHub
│   ├── .gitignore             ─── Fichiers exclus du versionnement (secrets, venv, caches)
│   ├── .env                   ─── Clés privées locales (API LLM, Database — JAMAIS pushé)
│   ├── .env.example           ─── Modèle public des variables d'environnement à remplir
│   ├── docker-compose.yml     ─── Déploiement 1-clic : Backend FastAPI + Base PostgreSQL
│   └── README.md              ─── Documentation officielle et guide de prise en main
│
├── 🧠 BACKEND (API & INTELLIGENCE ARTIFICIELLE)
│   ├── Dockerfile             ─── Image Docker conteneurisée pour Python 3.11
│   ├── requirements.txt       ─── Dépendances (FastAPI, SQLAlchemy, spaCy, scikit-learn...)
│   │
│   ├── 📁 app/                ─── Code source de l'application FastAPI
│   │   ├── main.py            ─── Point d'entrée de l'API (initialisation, CORS, routes)
│   │   │
│   │   ├── 🔐 core/           ─── Configuration globale, tokens JWT & hachage bcrypt
│   │   ├── 🗄️ database/       ─── Connexion SQLAlchemy, sessions & transactions
│   │   ├── 📊 models/         ─── Tables ORM en base de données (User, CV, Offre, Candidature)
│   │   ├── 🛡️ schemas/        ─── Validation stricte des données entrantes/sortantes (Pydantic)
│   │   ├── 🌐 routers/        ─── Endpoints de l'API (/auth, /cv, /jobs, /applications)
│   │   │
│   │   ├── ⚡ services/       ─── Cœur métier : matching candidat/offre & appels aux LLMs
│   │   │
│   │   ├── 📄 nlp/            ─── Traitement du Langage Naturel & Extraction de CV
│   │   │   ├── parser/        ─── Extraction PDF/DOCX, nettoyage & structuration du profil
│   │   │   └── schemas/       ─── Schémas de données dédiés aux CVs parsés
│   │   │
│   │   └── 🛠️ utils/          ─── Fonctions utilitaires transversales (fichiers, dates...)
│   │
│   └── 🧪 tests/              ─── Tests automatisés unitaires et d'intégration (Pytest)
│
<<<<<<< HEAD
├── frontend/                     # Interface utilisateur (React / Vue / Streamlit)
│
├── docker-compose.yml            # Orchestration des conteneurs (Backend, DB, etc.)
├
├── .env.example                  # Modèle de configuration des variables
├── .gitignore                    # Fichiers exclus du contrôle de version
└── README.md                     # Documentation du projet
=======
└── 💻 FRONTEND (INTERFACE UTILISATEUR)
    └── 🎨 frontend/           ─── Interface graphique interactive (React / Vue / Streamlit)
```
>>>>>>> bdfdfe3 (Tester connexion fastapi et postgresql)


<<<<<<< HEAD
=======
## 🧭 Rôles par Pôle de Compétences

| Pôle | Dossiers concernés | Missions principales |
| :--- | :--- | :--- |
| **🔐 Auth & Sécurité** | `core/`, `routers/auth.py` | Inscription, connexion, gestion des tokens JWT et hachage. |
| **🗄️ Base de Données** | `models/`, `database/` | Conception des tables, relations, requêtes et migrations. |
| **📄 Analyse NLP / CV** | `nlp/parser/`, `nlp/schemas/` | Extraction automatique des compétences, expériences et formations. |
| **🤖 IA, Matching & LLM**| `services/` | Calcul du score de pertinence et génération de la lettre de motivation. |
| **🌐 API & Orchestration** | `routers/`, `main.py` | Exposition des routes pour le frontend et logique de la règle d'arrêt. |
| **🎨 Frontend** | `frontend/` | Écrans d'upload, dashboard de suivi des candidatures et statuts. |

---

## 🚀 Démarrage Rapide

### Option A — Avec Docker Compose (Recommandé)
```bash
docker compose up --build
```
* **API Swagger** : [http://localhost:8000/docs](http://localhost:8000/docs)  
* **API Redoc** : [http://localhost:8000/redoc](http://localhost:8000/redoc)

### Option B — En Local
```bash
# 1. Environnement virtuel
python -m venv venv
venv\Scripts\activate      # Windows

# 2. Dépendances
pip install -r backend/requirements.txt

# 3. Lancer l'API
cd backend
uvicorn app.main:app --reload
```
>>>>>>> bdfdfe3 (Tester connexion fastapi et postgresql)
