# Entretien Garanti - Agent IA de Candidature Automatique

Prototype d'agent IA conçu pour automatiser et optimiser la recherche d'emploi : analyse et parsing de CV, collecte et matching d'offres d'emploi, génération de lettres de motivation personnalisées et suivi intelligent jusqu'au premier entretien.

---

## 📁 Architecture du Projet

```text
entretien-garanti/
│
├── backend/
│   ├── app/
│   │   ├── main.py              # Point d'entrée de l'API FastAPI
│   │   ├── core/                 # Configuration, sécurité, constantes
│   │   ├── database/             # Connexion DB (SQLAlchemy) et sessions
│   │   ├── models/               # Modèles de données ORM
│   │   ├── schemas/              # Schémas Pydantic (validation entrée/sortie)
│   │   ├── routers/              # Endpoints API (auth, cv, offres, candidatures)
│   │   ├── services/             # Logique métier (IA, parsing, matching, scraper)
│   │   └── utils/                # Fonctions utilitaires partagées
│   │
│   ├── tests/                    # Tests unitaires et d'intégration
│   ├── Dockerfile                # Image Docker pour le backend
│   ├── .dockerignore             # Fichiers exclus du build Docker
│   └── requirements.txt          # Dépendances Python
│
├── frontend/                     # Interface utilisateur (React / Vue / Streamlit)
│
├── docker-compose.yml            # Orchestration des conteneurs (Backend, DB, etc.)
├── .env                          # Variables d'environnement locales (ignoré par Git)
├── .env.example                  # Modèle de configuration des variables
├── .gitignore                    # Fichiers exclus du contrôle de version
└── README.md                     # Documentation du projet
```

---

## 🚀 Démarrage Rapide

### Option 1 : Avec Docker Compose (Recommandé)
```bash
# Lancer les conteneurs backend et base de données
docker compose up --build
```
L'API sera accessible sur [http://localhost:8000](http://localhost:8000) et la documentation interactive sur [http://localhost:8000/docs](http://localhost:8000/docs).

### Option 2 : En Local avec Python
1. **Créer un environnement virtuel** :
   ```bash
   python -m venv venv
   # Windows :
   venv\Scripts\activate
   # Linux/macOS :
   source venv/bin/activate
   ```
2. **Installer les dépendances** :
   ```bash
   pip install -r backend/requirements.txt
   ```
3. **Configurer les variables d'environnement** :
   Copiez `.env.example` en `.env` et ajustez vos clés API.
4. **Lancer le serveur FastAPI** :
   ```bash
   cd backend
   uvicorn app.main:app --reload
   ```
