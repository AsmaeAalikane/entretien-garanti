# Tableau de bord : suivi des candidatures

Sert à : expliquer la page « Suivi des candidatures » et ses endpoints. Pour : E1, E2, E3, E6. Version 1.0, 2026-12-08. Code : `frontend/src/pages/SuiviCandidaturesPage.jsx`, `backend/app/routers/candidatures.py`.

## Statuts : interface et base

| Interface | Base (`candidatures.statut`) | Badge |
|---|---|---|
| Envoyée | `POSTULEE` | bleu marine `#0E1E38`, texte blanc |
| Réponse | `ACCEPTE` | violet clair `#EAF0FF`, texte `#142F59` |
| Entretien | `ENTRETIEN` | violet `#6655F5`, texte blanc |
| Refus | `REFUS` | `red-100`, texte `red-700` |

Une seule table de correspondance : `frontend/src/services/statutsCandidature.js`. La base n'a pas de valeur « réponse » : « Réponse » utilise `ACCEPTE` (décision d'équipe, aucune colonne ajoutée).

## Endpoints utilisés (préfixe `/api/v1`, jeton obligatoire)

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/candidatures?statut=&recherche=&ordre=recent\|ancien&limit=10&offset=0` | Page de candidatures (offre, entreprise, ville, date d'envoi, score) + `resume` (nombre par statut, sans filtre) |
| PATCH | `/candidatures/{id}/statut` | Corps `{"statut": "ENTRETIEN"}` ; 404 si la candidature n'est pas à l'utilisateur ; passe par `application_manager.mettre_a_jour_statut` |
| GET | `/abonnement` | Bloc « Mon abonnement » (quotas du mois) |

Nouveaux fichiers backend : `routers/candidatures.py`, `schemas/candidature.py`, `tests/test_candidatures.py` (10 tests PostgreSQL). `main.py` : import et `include_router`.

## Composants créés (frontend)

- `services/candidaturesService.js` : seule couche d'accès aux données (liste, changement de statut, abonnement), erreurs avec leur code HTTP.
- `services/statutsCandidature.js` : statuts, badges, entonnoir, règle d'arrêt.
- `components/BadgeStatut.jsx` : badge de statut, même forme que les badges de la page Historique.
- `pages/SuiviCandidaturesPage.jsx` : 4 cartes de comptage, entonnoir en CSS (envoyées, réponses reçues, entretiens), liste avec tri par date, filtre par statut, recherche, pagination de 10, changement de statut par menu déroulant, bloc abonnement.
- Branchement : `App.jsx` (route `suivi`) et `Sidebar.jsx` (entrée « Suivi des candidatures »).

Thème : celui de `tailwind.config.js` et de la page Offres recommandées (en-tête blanc, surtitre violet, cartes `rounded-2xl` bordées `#D8E2F0`, carte bleu marine). Aucune police, couleur globale ni bibliothèque ajoutée.

## Règle d'arrêt

Dès qu'au moins une candidature est au statut Entretien, un bandeau l'indique. La page **affiche seulement l'état** : elle n'arrête rien. L'arrêt réel des candidatures automatiques (erreur 409 prévue dans `api_design.md`) n'est pas encore codé côté serveur.

## États gérés

Chargement ; aucune candidature (lien vers les offres) ; aucun résultat pour les filtres ; erreur réseau (bouton Réessayer) ; session expirée (déconnexion, page de connexion, même message que l'existant). Changement de statut : mise à jour immédiate, retour à l'ancien statut et message en cas d'erreur.

## Tests

- Frontend : `node --test tests/*.test.js` dans `frontend/` (13 tests, sans dépendance ajoutée).
- Backend : `pytest backend/tests/test_candidatures.py` (PostgreSQL).

## Limites (honnêtes)

- « Réponse » = `ACCEPTE`, qui **désactive les notifications** de l'utilisateur (règle d'`application_manager`). La page le signale. Proposition à E3 : ajouter `REPONSE` aux statuts permis.
- Aucun endpoint ne crée encore de candidature : la liste reste vide tant que la postulation n'est pas branchée.
- Sur téléphone, le menu latéral existant garde 256 px de large et laisse très peu de place à toutes les pages, celle-ci comprise. À corriger dans `Sidebar.jsx` (masquer le menu sous 768 px, par exemple).
- Le bloc abonnement disparaît en message neutre si `/abonnement` ne répond pas.
