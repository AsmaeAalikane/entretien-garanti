
# 🚀 Entretien Garanti — Frontend React

Ce document présente l'architecture du frontend, les technologies utilisées, les interfaces React et la préparation de l'intégration avec l'API FastAPI et la base PostgreSQL.

---

## 🛠️ Technologies utilisées

- **Framework :** React 18
- **Bundler :** Vite 6
- **Styles :** Tailwind CSS v3
- **Icônes :** Lucide React
- **Gestionnaire de paquets :** `npm`

---

## 📁 Structure des dossiers

```text
frontend/
├── index.html                   # Point d'entrée HTML
├── package.json                 # Dépendances et scripts npm
├── vite.config.js               # Configuration Vite
├── tailwind.config.js           # Configuration Tailwind CSS
├── postcss.config.js            # Configuration PostCSS
├── README.md                    # Documentation du frontend
│
├── public/                      # Fichiers statiques
│   └── assets/                  # Logos, illustrations et maquettes
│
└── src/
    ├── main.jsx                 # Point d'entrée React
    ├── App.jsx                  # Composant principal
    ├── index.css                # Styles globaux
    │
    ├── components/              # Composants réutilisables
    │   ├── Navbar.jsx           # Barre de navigation publique
    │   └── Sidebar.jsx          # Menu latéral de l'espace candidat
    │
    ├── context/                 # Gestion de l'état global
    │   └── AppContext.jsx       # Authentification, navigation et langue
    │
    ├── data/                    # Données initiales
    │   └── initialData.js       # Données vierges et de démonstration
    │
    └── pages/                   # Les 9 pages de l'application
        ├── HomePage.jsx         # Page d'accueil
        ├── SignUpPage.jsx       # Inscription candidat
        ├── SignInPage.jsx       # Connexion candidat
        ├── DashboardPage.jsx    # Tableau de bord
        ├── UploadCvPage.jsx     # Import et analyse du CV
        ├── OffersPage.jsx       # Offres d'emploi et matching IA
        ├── HistoryPage.jsx      # Historique des candidatures
        ├── DocumentsPage.jsx    # Documents générés par l'IA
        └── ProfilePage.jsx      # Profil candidat
```

---

## 🖥️ Les 9 Vues / Interfaces React

L'application comprend **9 interfaces**, réparties en deux espaces :

### 1. Zone publique (Sans authentification)

1. **`HomePage.jsx` :** Page d'accueil présentant le projet, ses fonctionnalités et son fonctionnement.
2. **`SignUpPage.jsx` :** Formulaire d'inscription (nom, email, mot de passe).
3. **`SignInPage.jsx` :** Formulaire de connexion avec option « Se souvenir de moi ».

### 2. Espace Candidat Authentifié

4. **`DashboardPage.jsx` :** Tableau de bord avec KPIs, graphiques et candidatures récentes.
5. **`UploadCvPage.jsx` :** Import de CV (PDF/DOCX) et affichage des résultats de l'analyse IA.
6. **`OffersPage.jsx` :** Consultation des offres d'emploi, filtrage et scores de matching IA.
7. **`HistoryPage.jsx` :** Suivi des candidatures et de leurs statuts (en attente, entretien, refusée, relance).
8. **`DocumentsPage.jsx` :** Consultation et modification des CV et lettres de motivation générés par l'IA.
9. **`ProfilePage.jsx` :** Gestion des informations personnelles, compétences et préférences professionnelles.

---

## 🌐 Internationalisation (Bilingue EN / FR)

L'application permet de basculer entre deux langues :

- **Anglais (`en`) :** langue par défaut.
- **Français (`fr`) :** accessible via le bouton de changement de langue.

---

## 🔌 Feuille de route pour l'intégration Backend (FastAPI / PostgreSQL)

Le frontend est préparé pour communiquer avec le backend FastAPI via des requêtes HTTP (`fetch` ou `axios`).

Les correspondances suivantes représentent les endpoints cibles prévus pour l'intégration :

| Fonctionnalité Frontend | Fichier source | Endpoint Backend cible (FastAPI) | Table PostgreSQL associée |
|---|---|---|---|
| **Inscription candidat** | `SignUpPage.jsx` | `POST /auth/register` | `utilisateurs` |
| **Connexion & JWT** | `SignInPage.jsx` | `POST /auth/login` | `utilisateurs` |
| **Lecture profil candidat** | `ProfilePage.jsx` | `GET /candidats/me` | `candidats`, `profils_candidat` |
| **Import & Parsing CV** | `UploadCvPage.jsx` | `POST /cv/upload` | `cvs`, `competences` |
| **Liste des offres & Matching** | `OffersPage.jsx` | `GET /offres/recommandees` | `offres_emploi`, `matchings` |
| **Suivi des candidatures** | `HistoryPage.jsx` | `GET /candidatures/` | `candidatures` |
| **Génération de documents IA** | `DocumentsPage.jsx` | `POST /documents/generate` | `documents_generes` |
| **Indicateurs Dashboard** | `DashboardPage.jsx` | `GET /candidats/kpis` | Calculs agrégés multi-tables |

---

## 💻 Installation et exécution locale

### Prérequis

- [Node.js](https://nodejs.org/) (version compatible avec Vite 6, Node.js 18+)
- `npm`

### 1. Installation des dépendances

Dans le terminal, naviguez vers le dossier `frontend` :

```bash
cd frontend
npm install
```

### 2. Démarrage du serveur de développement

```bash
npm run dev
```

L'application sera accessible par défaut sur **http://localhost:5173** (ou sur un autre port selon la configuration Vite).

### 3. Compilation pour la production

```bash
npm run build
```

Les fichiers compilés seront générés dans le dossier `dist/`.

---

*Développé dans le cadre du projet collaboratif **Entretien Garanti** — M2 Data Science.*

**Frontend développé par : Aimane Achibane**
