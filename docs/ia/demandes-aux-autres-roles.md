# Questions d'E4 aux autres rôles

Sert à : poser les questions dont la partie IA a besoin ; E4 ne modifie jamais les fichiers des autres rôles. Pour : E1, E2, E3, E5, E6 et toute l'équipe. Version 1.4, 2026-11-19. Réponse : un message dans le canal de l'équipe, ou cocher la case.

## E1 : Backend & API

- [ ] Peut-on ajouter dans `.env.example` le bloc ci-dessous (avec `GEMINI_API_KEY` laissée vide) ?
- [ ] Faut-il garder `APP_ENV` (`dev`, `demo`, `prod`) et `ENVIRONMENT=development`, ou une seule variable ?
- [ ] `OPENAI_API_KEY` est-elle utilisée ? Sinon, peut-on la retirer ?
- [ ] Qui charge `.env` au démarrage (`python-dotenv` ou `pydantic-settings`) ? Sans cela, le mode devient `ollama` en silence.
- [ ] L'analyse du CV peut-elle tourner en tâche de fond, avec un endpoint de statut ? Elle prend de 108 à 517 s en local.
- [ ] Peut-on ajouter les variables IA dans `docker-compose.yml`, avec `OLLAMA_HOST_URL=http://host.docker.internal:11434` ?

```
# IA - voir docs/ia/llm-client.md
LLM_PROVIDER=ollama
APP_ENV=prod
OLLAMA_HOST_URL=http://localhost:11434
LLM_MODELE=qwen3.5:4b
LLM_TEMPERATURE=0
LLM_NUM_CTX=8192
LLM_TIMEOUT_S=600
GEMINI_MODELE=gemini-3.5-flash-lite
GEMINI_API_KEY=
```

## E2 : Frontend

- [ ] Un bandeau « Mode démo : données fictives » est-il possible quand `fournisseur_actif()` renvoie `gemini` ?

## E3 : Base de données

- [ ] `ProfilCV` ([schemas-json.md](schemas-json.md)) est-il compatible avec vos tables ?
- [ ] Ce stockage vous convient-il : identité séparée, reste du profil en JSON avec `schema_version`, dates en texte (`AAAA-MM` ou `AAAA`), aucune colonne pour les données sensibles ?

## E5 : Ingestion

- [ ] L'offre normalisée aura-t-elle : titre, entreprise, ville, type de contrat (même liste que le profil si possible), description, compétences demandées ?
- [ ] Peut-on garder un seul schéma de profil, `ProfilCV`, rempli via `llm_client` ? `cv_analyzer.py` remplit des valeurs fixes (langues « Français, Anglais », formation, nom « Candidat ») et déduit `domain`.
- [ ] Le parseur peut-il lire séparément les colonnes d'un CV à deux colonnes ? Dans un test, 7 technologies ont été attribuées au mauvais poste.

## E6 : Qualité & Sécurité

- [ ] Le dossier `docs/ia/` vous convient-il ?
- [ ] Faut-il fusionner la branche `section1-prompts-llm` vers `main` ou vers `dev` ?
- [ ] `google-generativeai` et `openai` (dans `requirements.txt`) sont-ils utilisés ? Faut-il regrouper les doublons (`fastapi`, `pydantic`, `pytest`) ?
- [ ] Voulez-vous reprendre dans `backend/tests/` les 24 vérifications de `verifier_schema_cv.py` ?
- [ ] Peut-on ajouter dans la matrice RGPD la règle « Gemini : CV fictifs uniquement », et citer la minimisation des données dans le rapport ?
- [ ] Pouvez-vous vérifier régulièrement que `.env` reste ignoré par Git ? (Il l'était le 2026-11-19.)

## Toute l'équipe

- [ ] Valide-t-on `llm_client` et ses 3 modes (proposition hors du plan officiel) ?
- [ ] Confirme-t-on `qwen3.5:4b` et les seuils ([choix-llm.md](choix-llm.md)) ?
- [ ] Le réessai automatique après une erreur 503 de Gemini (2 réessais, après 2 s puis 5 s) vous convient-il ?
- [ ] Garde-t-on le schéma complet, ou la variante compacte (plus rapide sur un CV long, mais sans certifications, réalisations ni centres d'intérêt) ?
