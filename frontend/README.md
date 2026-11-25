# 🚀 Entretien Garanti — Frontend React

Ce document présente l'architecture du frontend, les technologies utilisées, les 9 interfaces React et l'intégration complète du module d'authentification avec l'API FastAPI et PostgreSQL.

---

## 🛠️ Technologies utilisées

- **Framework :** React 18
- **Bundler :** Vite 6
- **Styles :** Tailwind CSS v3
- **Icônes :** Lucide React
- **Client HTTP :** Fetch API natif standardisé
- **Gestionnaire de paquets :** `npm`
- **Gestion d'état global :** React Context (`AppContext.jsx`)

---

## 📁 Structure des dossiers

```text
frontend/
├── index.html                   # Point d'entrée HTML
├── package.json                 # Dépendances et scripts npm
├── vite.config.js               # Configuration Vite (Port 3000 + Proxy API)
├── tailwind.config.js           # Configuration Tailwind CSS
├── postcss.config.js            # Configuration PostCSS
├── .env.example                 # Variables d'environnement exemple
├── README.md                    # Documentation complète du frontend
│
├── public/                      # Fichiers statiques
│   └── assets/                  # Logos, illustrations et maquettes
│
└── src/
    ├── main.jsx                 # Point d'entrée React
    ├── App.jsx                  # Composant racine et routage par vue
    ├── index.css                # Styles globaux Tailwind
    │
    ├── components/              # Composants réutilisables
    │   ├── Navbar.jsx           # Barre de navigation publique
    │   ├── Sidebar.jsx          # Menu latéral fixe de l'espace candidat
    │   └── TopHeader.jsx        # En-tête avec profil utilisateur connecté
    │
    ├── context/                 # Gestion de l'état global et session
    │   └── AppContext.jsx       # Auth JWT, session, profil, langue et navigation
    │
    ├── services/                # Services de communication API
    │   └── apiService.js        # Client HTTP centralisé (FastAPI v1)
    │
    ├── data/                    # Données initiales et mocks transitoires
    │   └── initialData.js       # Données vierges et de démonstration
    │
    └── pages/                   # Les 9 pages de l'application
        ├── HomePage.jsx         # 1. Page d'accueil publique
        ├── SignUpPage.jsx       # 2. Inscription candidat (FastAPI connectée)
        ├── SignInPage.jsx       # 3. Connexion candidat (FastAPI connectée)
        ├── DashboardPage.jsx    # 4. Tableau de bord candidat (Vue d'ensemble)
        ├── UploadCvPage.jsx     # 5. Import et analyse du CV
        ├── OffersPage.jsx       # 6. Offres d'emploi et matching IA
        ├── HistoryPage.jsx      # 7. Historique des candidatures
        ├── DocumentsPage.jsx    # 8. Documents générés par l'IA
        └── ProfilePage.jsx      # 9. Profil candidat (Synchronisé avec l'utilisateur connecté)
```

---

## 🖥️ Les 9 Vues / Interfaces React

L'application comprend **9 interfaces réactives**, conçues selon une charte graphique claire (light theme) épurée :

### 1. Zone publique (Accessible hors connexion)

1. **`HomePage.jsx` :** Présentation du projet « Entretien Garanti », proposition de valeur, fonctionnalités clés et liens vers le code source.
2. **`SignUpPage.jsx` :** Formulaire d'inscription avec validation dynamique des conditions du mot de passe (8 caractères, majuscule, minuscule, chiffre, limite de 72 octets UTF-8). Redirige automatiquement vers la page de connexion avec message de confirmation.
3. **`SignInPage.jsx` :** Formulaire de connexion OAuth2 Password (FastAPI), support de « Se souvenir de moi », préremplissage automatique de l'email suite à une inscription et bannières d'erreurs explicites.

### 2. Espace Candidat Authentifié (Protégé par session JWT)

4. **`DashboardPage.jsx` :** Vue d'ensemble avec KPIs, indicateurs de recherche et candidatures récentes. Salutation personnalisée basée sur l'utilisateur connecté via `/me`.
5. **`UploadCvPage.jsx` :** Zone d'import de CV (PDF/DOCX) et visualisation des données extraites.
6. **`OffersPage.jsx` :** Consultation des offres d'emploi avec scores de matching IA explicables.
7. **`HistoryPage.jsx` :** Tableau de suivi des candidatures (en attente, entretien, refusée, relance).
8. **`DocumentsPage.jsx` :** Consultation et édition des CV et lettres de motivation personnalisés générés par l'IA.
9. **`ProfilePage.jsx` :** Informations personnelles synchronisées avec l'utilisateur authentifié (`full_name`, `email`), gestion des compétences et préférences professionnelles.

---

## 🔄 Parcours Utilisateur d'Authentification

### 1. Parcours Inscription (`SignUpPage`)
```text
HomePage  ──>  SignUpPage  ──>  Validation locale  ──>  POST /api/v1/auth/register (201)
                    │
                    └──>  Message de confirmation + Email prérempli  ──>  SignInPage
```
- **Pas de connexion automatique :** L'utilisateur est invité à se connecter manuellement avec ses identifiants.
- **Pas de redirection forcée vers le CV :** Le flux respecte le cycle classique du web.
- **Protection du mot de passe :** Le mot de passe n'est jamais prérempli ni mémorisé lors de la redirection vers la page de connexion.

### 2. Parcours Connexion (`SignInPage`)
```text
SignInPage  ──>  POST /api/v1/auth/login (200 + JWT)  ──>  GET /api/v1/auth/me (200 + Identité)
                    │
                    └──>  Initialisation de la session  ──>  DashboardPage (Vue d'ensemble)
```
- Dès la connexion validée, l'utilisateur atterrit sur la **Vue d'ensemble (Dashboard)**.
- Il est ensuite libre de naviguer via le menu latéral vers toutes les autres rubriques sans contrainte.

---

## 🔐 Spécification des Endpoints d'Authentification

Le frontend communique directement avec le module d'authentification du backend FastAPI (`/api/v1/auth/`).

| Action | Méthode & Endpoint | Format Requête | Réponse succès | Description |
|---|---|---|---|---|
| **Inscription** | `POST /api/v1/auth/register` | JSON (`{ email, password, full_name }`) | `201 Created` (`UserResponse`) | Crée le compte dans PostgreSQL |
| **Connexion** | `POST /api/v1/auth/login` | `application/x-www-form-urlencoded` (`username`, `password`) | `200 OK` (`Token`) | Génère le token Bearer JWT |
| **Profil session** | `GET /api/v1/auth/me` | En-tête `Authorization: Bearer <token>` | `200 OK` (`UserResponse`) | Récupère l'identité réelle de l'utilisateur |

### Format des payloads :
- **Register Request :**
  ```json
  {
    "email": "candidat@exemple.com",
    "password": "Password123",
    "full_name": "Salma El Mansouri"
  }
  ```
- **Login Request (OAuth2 form-urlencoded) :**
  ```text
  username=candidat%40exemple.com&password=Password123
  ```
- **Login Response :**
  ```json
  {
    "access_token": "eyJhbGciOi...",
    "token_type": "bearer"
  }
  ```
- **Me Response :**
  ```json
  {
    "id": 1,
    "email": "candidat@exemple.com",
    "full_name": "Salma El Mansouri",
    "created_at": "2026-11-24T20:00:00Z"
  }
  ```

---

## 🛡️ Règles de Validation et Gestion des Erreurs HTTP

### Tableau des correspondances de messages (Bilingue FR / EN)

| Situation | Message FR | Message EN |
|---|---|---|
| Champ obligatoire vide | Ce champ est obligatoire. | This field is required. |
| Email invalide | Veuillez saisir une adresse email valide. | Please enter a valid email address. |
| Mots de passe différents | Les mots de passe ne correspondent pas. | Passwords do not match. |
| Mot de passe trop court | Le mot de passe doit contenir au moins 8 caractères. | Password must contain at least 8 characters. |
| Majuscule manquante | Le mot de passe doit contenir au moins une majuscule. | Password must contain at least one uppercase letter. |
| Minuscule manquante | Le mot de passe doit contenir au moins une minuscule. | Password must contain at least one lowercase letter. |
| Chiffre manquant | Le mot de passe doit contenir au moins un chiffre. | Password must contain at least one number. |
| Mot de passe supérieur à 72 octets UTF-8 | Le mot de passe est trop long. | Password is too long. |
| Email déjà utilisé — HTTP 409 | Cette adresse email est déjà utilisée. | This email address is already registered. |
| Identifiants incorrects — HTTP 401 | Email ou mot de passe incorrect. | Incorrect email or password. |
| Backend inaccessible / Réseau | Impossible de contacter le serveur. Veuillez réessayer. | Unable to connect to the server. Please try again. |
| Erreur serveur — HTTP 500 | Une erreur interne du serveur est survenue. | An internal server error occurred. |
| Erreur HTTP 422 | Afficher une explication précise du champ invalide. | Display a clear explanation of the invalid field. |

### Règle technique Bcrypt (72 octets)
L'algorithme de hachage Bcrypt limite les mots de passe à 72 octets. Le frontend calcule la taille réelle en octets UTF-8 via l'API native `TextEncoder` avant toute soumission, évitant les erreurs de validation serveur.

---

## 🔒 Gestion de la Session JWT & Considérations de Sécurité

- **« Se souvenir de moi » coché :** Le token est sauvegardé dans `localStorage` pour persister après fermeture du navigateur.
- **« Se souvenir de moi » décoché :** Le token est stocké dans `sessionStorage` (détruit dès la fermeture de l'onglet).
- **Vérification au montage :** L'application appelle systématiquement `GET /api/v1/auth/me`. Si le token est expiré ou invalide (`401`), le stockage est nettoyé et l'utilisateur est redirigé vers la page de connexion.
- **Erreurs réseau transitoires :** En cas d'indisponibilité temporaire du serveur, le token n'est pas détruit immédiatement, mais l'accès aux pages privées reste bloqué jusqu'à ce que la session puisse être validée.
- **Déconnexion propre :** L'action `logout()` supprime les tokens des deux rangements (`localStorage` et `sessionStorage`) et réinitialise les données privées en mémoire.
- **Sécurité & Risque XSS :** Le stockage d'un jeton JWT dans le Web Storage (`localStorage` / `sessionStorage`) est sensible aux attaques par injection de scripts (XSS). L'application n'utilise pas `dangerouslySetInnerHTML`, échappe systématiquement les données affichées et utilise React Context pour isoler l'état. Pour une sécurité renforcée en production, l'usage de cookies HTTP-Only est recommandé.

---

## 🌐 Configuration Réseau, Port et Proxy Vite

Le backend FastAPI autorise explicitement les origines `http://localhost:3000` et `http://localhost:8501` dans sa configuration CORS (`CORSMiddleware`).

Le frontend est configuré dans `vite.config.js` :
- **Port d'écoute :** `3000` (`server.port: 3000`, `server.strictPort: true`).
- **Proxy de développement :** Les requêtes débutant par `/api` sont redirigées vers `http://localhost:8000` sans duplication de préfixe.

```javascript
// vite.config.js
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        secure: false,
      },
    },
  },
});
```

> **Note de déploiement :** Le proxy inverse Vite est un outil réservé au développement local. En production, un reverse-proxy dédié (Nginx, Caddy ou Traefik) ou une configuration CORS adaptée sur le domaine de production sera requis.

---

## 📊 État d'Intégration des Fonctionnalités

| Fonctionnalité | Écran React | Statut actuel | Remarques |
|---|---|---|---|
| Inscription candidat | `SignUpPage.jsx` | ✅ **Connectée à PostgreSQL** | Appelle `POST /api/v1/auth/register` |
| Connexion & JWT | `SignInPage.jsx` | ✅ **Connectée à PostgreSQL** | Appelle `POST /api/v1/auth/login` |
| Profil connecté | `ProfilePage.jsx` / `TopHeader.jsx` | ✅ **Connectée à PostgreSQL** | Synchronisé avec `GET /api/v1/auth/me` |
| Analyse du CV | `UploadCvPage.jsx` | ⏳ Simulation / En attente | En attente de l'endpoint `POST /api/v1/cv/upload` |
| Offres & Matching IA | `OffersPage.jsx` | ⏳ Données locales / En attente | En attente de l'endpoint `GET /api/v1/offers/` |
| Suivi candidatures | `HistoryPage.jsx` | ⏳ Données locales / En attente | En attente de l'endpoint `GET /api/v1/applications/` |
| Génération documents | `DocumentsPage.jsx` | ⏳ Données locales / En attente | En attente de l'endpoint `POST /api/v1/documents/` |
| Statistiques & KPIs | `DashboardPage.jsx` | ⏳ États par défaut / En attente | En attente des calculs agrégés multi-tables |

---

## 💻 Instructions de Lancement

### 1. Prérequis Backend (FastAPI & PostgreSQL)

Pour démarrer le backend depuis PowerShell dans un environnement Python configuré :

```powershell
# 1. Démarrer PostgreSQL via Docker Compose
docker compose up -d db

# 2. Se positionner dans le dossier backend
cd backend

# 3. Lancer FastAPI avec Uvicorn
python -m uvicorn app.main:app --reload --port 8000
```

Swagger sera accessible sur : **`http://localhost:8000/docs`**.

### 2. Démarrage du Frontend React

Dans un nouveau terminal PowerShell :

```powershell
cd frontend
npm install
npm run dev
```

L'application sera accessible sur : **`http://localhost:3000`**.

### 3. Compilation pour la production

```powershell
cd frontend
npm run build
```

---

## 👥 Équipe et Attribution

*Développé dans le cadre du projet collaboratif universitaire **Entretien Garanti — Agent IA de Candidature Automatique** (M2 Data Science).*

- **Responsable Frontend React :** Aimane Achibane
- **Branche de travail :** `feature/frontend-react`
- **Dépôt distant :** `https://github.com/AsmaeAalikane/entretien-garanti`
