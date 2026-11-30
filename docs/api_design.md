# Conception de l'API REST : Entretien Garanti

Section 1, tâche E1 (Backend) : structure globale des routes et diagramme de séquence du flux complet.

## 1. Conventions

- Préfixe de toutes les routes : `/api/v1`
- Format d'échange : JSON (sauf upload de CV : `multipart/form-data`, et téléchargement : fichier binaire)
- Authentification : JWT dans l'en-tête `Authorization: Bearer <token>` (sauf routes publiques)
- Validation des entrées et sorties : schémas Pydantic (`app/schemas/`)
- Un routeur FastAPI par ressource (`app/routers/`)

## 2. Routes par ressource

### Authentification (`routers/auth.py`)

| Méthode | Route | Description | Auth |
|---|---|---|---|
| POST | `/auth/register` | Inscription (mot de passe haché avec bcrypt) | Non |
| POST | `/auth/login` | Connexion, retourne le JWT | Non |
| GET | `/auth/me` | Informations de l'utilisateur connecté | Oui |

### Profil candidat (`routers/profil.py`)

| Méthode | Route | Description | Auth |
|---|---|---|---|
| GET | `/profil` | Consulter son profil (compétences, expériences, formations) | Oui |
| PUT | `/profil` | Corriger / compléter le profil extrait du CV | Oui |
| GET | `/profil/export` | Exporter ses données (portabilité, RGPD / Loi 09-08) | Oui |
| DELETE | `/profil` | Supprimer son compte et ses données (droit à l'effacement) | Oui |

### CV (`routers/cv.py`)

| Méthode | Route | Description | Auth |
|---|---|---|---|
| POST | `/cv` | Uploader un CV (PDF/DOCX), déclenche le parsing | Oui |
| GET | `/cv` | Lister ses CV | Oui |
| GET | `/cv/{cv_id}` | Détail d'un CV et des données extraites | Oui |
| DELETE | `/cv/{cv_id}` | Supprimer un CV | Oui |

### Offres (`routers/offres.py`)

| Méthode | Route | Description | Auth |
|---|---|---|---|
| POST | `/offres/collecte` | Recevoir un lot normalisé du collecteur et sauvegarder/dédupliquer les offres | Oui |
| GET | `/offres` | Lister les offres (filtres : `ville`, `poste`, pagination) | Oui |
| GET | `/offres/{offre_id}` | Détail d'une offre | Oui |

### Matching (`routers/matching.py`)

| Méthode | Route | Description | Auth |
|---|---|---|---|
| POST | `/matching/lancer` | Calculer et enregistrer les scores du profil connecté pour les offres sauvegardées | Oui |
| GET | `/matching/recommandations` | Offres recommandées triées par score (filtres `ville`, `poste`) | Oui |
| GET | `/matching/{offre_id}/explication` | Explication du score pour une offre | Oui |

#### Persistance E3

- `POST /api/v1/offres/collecte` reçoit un tableau JSON d'offres au format `NormalizedOffer`
  envoyé par le collecteur. Les alias du format SQL sont également acceptés, par exemple
  `reference_externe`, `titre`, `entreprise`, `description` et `url`. L'API valide les données
  obligatoires et insère ou met à jour les lignes `offres` à partir de `(source, id_offre)`.
- `POST /api/v1/matching/lancer` ne nécessite pas de corps JSON. Il calcule les scores des
  offres enregistrées pour le profil de l'utilisateur connecté, puis insère ou actualise
  les lignes `matching_resultats`.
- Une candidature n'est pas créée automatiquement pour chaque recommandation. Lorsqu'une
  candidature existe, elle référence le score via `candidatures.id_matching`.

### Candidatures (`routers/candidatures.py`)

| Méthode | Route | Description | Auth |
|---|---|---|---|
| POST | `/candidatures` | Postuler à une offre (vérifie quota et règle d'arrêt) | Oui |
| GET | `/candidatures` | Lister ses candidatures (filtre `statut`) | Oui |
| GET | `/candidatures/{id}` | Détail d'une candidature | Oui |
| PATCH | `/candidatures/{id}/statut` | Changer le statut : envoyée, réponse, entretien, refus | Oui |

### Documents générés (`routers/documents.py`)

| Méthode | Route | Description | Auth |
|---|---|---|---|
| POST | `/candidatures/{id}/documents` | Générer la lettre et le CV adapté (LLM) | Oui |
| GET | `/candidatures/{id}/documents` | Lister les documents d'une candidature | Oui |
| PUT | `/documents/{doc_id}` | Éditer le contenu avant envoi (transparence) | Oui |
| GET | `/documents/{doc_id}/telecharger?format=pdf` | Télécharger en PDF ou Word (`pdf` / `docx`) | Oui |

### Formule, journal et tableau de bord

| Méthode | Route | Description | Auth |
|---|---|---|---|
| GET | `/formules` | Lister les 3 formules et leurs limites | Oui |
| GET | `/abonnement` | Formule actuelle et quota restant | Oui |
| PUT | `/abonnement` | Changer de formule | Oui |
| GET | `/journal` | Historique des actions de l'agent | Oui |
| GET | `/dashboard/stats` | Statistiques de suivi (par statut, scores, quota) | Oui |

## 3. Codes de réponse utilisés

| Code | Cas |
|---|---|
| 200 / 201 / 202 | Succès / ressource créée / traitement accepté (collecte asynchrone) |
| 400 / 422 | Requête invalide / validation Pydantic échouée |
| 401 | Token absent ou invalide |
| 403 | Quota de la formule atteint |
| 404 | Ressource introuvable |
| 409 | Règle d'arrêt : un entretien est déjà obtenu, plus de postulation possible |
| 413 / 415 | Fichier CV trop volumineux / format non supporté |

## 4. Règles métier portées par l'API

- **Quota** : avant chaque `POST /candidatures`, vérification du nombre de candidatures autorisées par la formule.
- **Règle d'arrêt** : dès qu'une candidature passe au statut `entretien`, toute nouvelle postulation est refusée (409).
- **Traçabilité** : chaque action importante (parsing, matching, génération, envoi, changement de statut) écrit une ligne dans le journal.
- **Transparence** : les documents générés sont toujours modifiables par le candidat avant téléchargement ou envoi.
- **Isolation** : un utilisateur n'accède qu'à ses propres données (filtrage par `user_id` du JWT).

## 5. Diagramme de séquence : flux complet

À coller dans https://mermaid.live pour l'exporter en PNG ou SVG (GitHub l'affiche aussi directement).

```mermaid
sequenceDiagram
    autonumber
    actor C as Candidat
    participant F as Frontend
    participant A as API FastAPI
    participant DB as PostgreSQL
    participant P as Parseur CV
    participant S as Collecteur offres
    participant M as Moteur de matching
    participant L as LLM

    Note over C,L: 1. Inscription et connexion
    C->>F: Remplit le formulaire
    F->>A: POST /auth/register
    A->>DB: Crée l'utilisateur (mot de passe haché)
    A-->>F: 201 Created
    F->>A: POST /auth/login
    A->>DB: Vérifie les identifiants
    A-->>F: 200 JWT access token

    Note over C,L: 2. Import du CV et profil
    C->>F: Dépose son CV (PDF ou DOCX)
    F->>A: POST /cv (fichier + JWT)
    A->>P: Extraire le texte et les entités
    P-->>A: Compétences, expériences, formations (JSON)
    A->>DB: Enregistre le CV et le profil
    A-->>F: 201 profil extrait
    C->>F: Vérifie et corrige son profil
    F->>A: PUT /profil
    A->>DB: Met à jour le profil
    A-->>F: 200 OK

    Note over C,L: 3. Collecte des offres
    F->>A: POST /offres/collecte
    A->>S: Récupérer les offres (scraping ou API)
    S-->>A: Offres normalisées
    A->>DB: Enregistre les offres
    A-->>F: 202 Accepted

    Note over C,L: 4. Matching profil / offres
    C->>F: Lance la recherche
    F->>A: POST /matching/lancer
    A->>DB: Lit le profil et les offres
    A->>M: Calculer la similarité cosinus
    M-->>A: Scores et explications
    A->>DB: Enregistre les scores
    A-->>F: 200 offres recommandées
    F-->>C: Affiche offres, scores et filtres

    Note over C,L: 5. Candidature et génération des documents
    C->>F: Choisit une offre
    F->>A: POST /candidatures
    A->>DB: Vérifie le quota de la formule et la règle d'arrêt
    alt Quota atteint ou entretien déjà obtenu
        A-->>F: 403 ou 409
        F-->>C: Message d'erreur explicite
    else Candidature autorisée
        A->>L: Générer la lettre et adapter le CV (sans invention)
        L-->>A: Documents générés
        A->>DB: Enregistre les documents et le journal
        A-->>F: 201 aperçu des documents
        C->>F: Relit et modifie les documents
        F->>A: PUT /documents/{doc_id}
        A->>DB: Enregistre la version modifiée
        F->>A: GET /documents/{doc_id}/telecharger?format=pdf
        A-->>F: Fichier PDF
    end

    Note over C,L: 6. Suivi et règle d'arrêt
    C->>F: Met à jour le statut d'une candidature
    F->>A: PATCH /candidatures/{id}/statut
    A->>DB: Enregistre le statut et le journal
    opt Statut = entretien
        A->>DB: Bloque les nouvelles postulations (règle d'arrêt)
    end
    A-->>F: 200 OK
    F->>A: GET /dashboard/stats
    A->>DB: Agrège les candidatures par statut
    A-->>F: Statistiques
    F-->>C: Tableau de bord
```
