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
│   ├── Dockerfile             ─── Image Docker conteneurisée pour Python 3.12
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
└── 💻 FRONTEND (INTERFACE UTILISATEUR)
    └── frontend/              ─── Interface graphique interactive
```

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

Si le fichier `.env` n'existe pas, créez-le à partir de `.env.example`, puis remplacez `SECRET_KEY` et les identifiants PostgreSQL par des valeurs locales. Ne partagez pas et ne versionnez pas `.env`.

### Option A — Avec Docker Compose (Recommandé)
```bash
docker compose up --build
```
- Vérification de l'API : [http://localhost:8000/health](http://localhost:8000/health) — réponse attendue : `{"status":"ok"}`
- Documentation Swagger : [http://localhost:8000/docs](http://localhost:8000/docs)
- Documentation Redoc : [http://localhost:8000/redoc](http://localhost:8000/redoc)

L'URL `DATABASE_URL` du fichier `.env` doit utiliser le nom de service `db` et le port `5432` dans Docker.

### Vérifier l'authentification

Dans Swagger :

1. Appelez `POST /api/v1/auth/register` avec un e-mail et un mot de passe d'au moins 8 caractères :
   ```json
   {
     "email": "test@example.com",
     "password": "motdepasse123",
     "full_name": "Test"
   }
   ```
   La réponse attendue est `201 Created`.
2. Appelez `POST /api/v1/auth/login` avec le formulaire `username` et `password`. Utilisez l'e-mail comme `username`; la réponse contient `access_token`.
3. Cliquez sur **Authorize**, renseignez les identifiants OAuth2 ou le jeton reçu, puis appelez `GET /api/v1/auth/me`. La réponse doit contenir l'e-mail inscrit.

### Option B — En Local
```bash
# 1. Démarrer PostgreSQL avec Docker
docker compose up -d db

# 2. Environnement virtuel
python -m venv venv
venv\Scripts\activate      # Windows

# 3. Dépendances
pip install -r backend/requirements.txt

# 4. Configurer DATABASE_URL pour l'accès depuis Windows, avec localhost:5433
#    et les mêmes identifiants que POSTGRES_USER / POSTGRES_PASSWORD.
$env:DATABASE_URL = "postgresql+psycopg2://admin:ChangeMoi_12345@localhost:5433/entretien_garanti"

# 5. Lancer l'API depuis la racine du projet
cd backend
uvicorn app.main:app --reload
```
