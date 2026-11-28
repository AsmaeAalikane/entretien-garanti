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
├
├── .env.example                  # Modèle de configuration des variables
├── .gitignore                    # Fichiers exclus du contrôle de version
└── README.md                     # Documentation du projet
```

---

## 🚀 Installation locale (Backend & Collecteur Camoufox)

1. **Créer et activer l'environnement virtuel Python :**
   ```bash
   python -m venv .venv
   # Windows (PowerShell)
   .\.venv\Scripts\Activate.ps1
   # Linux / macOS
   source .venv/bin/activate
   ```

2. **Installer les dépendances Python :**
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

3. **Télécharger le binaire navigateur Camoufox en local :**
   ```bash
   python -m camoufox fetch
   ```

4. **Lancer la base de données et le backend (build local Docker) :**
   ```bash
   docker compose up -d --build
   ```

5. **Exécuter le collecteur d'offres ou les tests :**
   ```bash
   python -m pytest backend/tests/test_collecteur_offres.py -v
   ```

