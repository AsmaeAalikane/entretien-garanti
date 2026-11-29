# Questions d'E4 aux autres rôles

Sert à : poser les questions dont la partie IA a besoin ; E4 ne modifie jamais les fichiers des autres rôles. Pour : E1, E2, E3, E5, E6, architecture et toute l'équipe. Version 1.7 (pseudonymisation : nom du compte ; matching : seuil, colonne details, noms des champs d'offre), 2026-11-22. Réponse : un message dans le canal de l'équipe, ou cocher la case.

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

- [ ] Matching ([matching.md](matching.md)) : pouvez-vous appeler `calculer_matching` en tâche de fond (le premier appel charge le modèle, environ 4 s), ajouter vous-mêmes `cv_id` au résultat, et ajouter à `requirements.txt` PyTorch CPU (`--extra-index-url https://download.pytorch.org/whl/cpu`, `torch`) à côté de `sentence-transformers`, déjà présent ?
- [ ] Pseudonymisation ([llm-client.md](llm-client.md)) : en appelant `generer_json`, pouvez-vous passer le nom du compte (`noms_connus=[nom]`) ? C'est la source la plus sûre ; sans elle, le nom n'est cherché qu'en tête du CV.

## E2 : Frontend

- [ ] Un bandeau « Mode démo : données fictives » est-il possible quand `fournisseur_actif()` renvoie `gemini` ?
- [ ] Matching : pouvez-vous afficher le score (entier de 0 à 100), l'explication, et les compétences communes et manquantes à côté du score ? Le score seul peut tromper (75/100 avec 2 compétences sur 5).

## E3 : Base de données

- [ ] `ProfilCV` ([schemas-json.md](schemas-json.md)) est-il compatible avec vos tables ?
- [ ] Ce stockage vous convient-il : identité séparée, reste du profil en JSON avec `schema_version`, dates en texte (`AAAA-MM` ou `AAAA`), aucune colonne pour les données sensibles ?
- [ ] Matching : pouvez-vous stocker, pour chaque couple (CV, offre), `score`, `cosinus`, `explication` et les listes de compétences, et calculer le vecteur de chaque offre une seule fois, à son ajout en base ?
- [ ] Matching (branche `feature/database`) : `SEUIL_MATCHING = 50` (`core/config.py`) est trop haut pour un CV en texte brut : le CV 2 plafonne à 42/100 et ne recevrait aucune offre, alors qu'un `ProfilCV` propre donne de 60 à 94 aux bonnes offres ([matching.md](matching.md)). Peut-on afficher les N meilleures offres, ou baisser le seuil à 40 ?
- [ ] Matching : peut-on ajouter à `matching_resultats` une colonne JSONB `details` (`competences_communes`, `competences_manquantes`, `competences_souhaitees_communes`, `ville_correspond`, `cosinus`) ? Aujourd'hui, seuls `score_matching` et `explication_score` sont gardés, et l'interface a besoin des compétences manquantes.
- [ ] Matching : la table `offres` nomme les champs `titre`, `description`, `competences_demandees`, et `NormalizedOffer` les nomme `titre_poste`, `description_texte`, `competences_exigees`. Le matching lit les deux, mais peut-on choisir un seul jeu de noms avec E5 ? `competences_demandees` sera-t-elle une liste de textes, ou un objet qui sépare exigées et souhaitées ?

## E5 : Ingestion

- [ ] L'offre normalisée aura-t-elle : titre, entreprise, ville, type de contrat (même liste que le profil si possible), description, compétences demandées ?
- [ ] Peut-on garder un seul schéma de profil, `ProfilCV`, rempli via `llm_client` ? `cv_analyzer.py` remplit des valeurs fixes (langues « Français, Anglais », formation, nom « Candidat ») et déduit `domain`.
- [ ] Le parseur peut-il lire séparément les colonnes d'un CV à deux colonnes ? Dans un test, 7 technologies ont été attribuées au mauvais poste.
- [x] Matching (Charaf) : un seul schéma de CV ? **Décidé (2026-11-28, avec Charaf et Asmaé)** : `ParsedCVSchema` est l'enveloppe et contient `profil: ProfilCV` ; la table `profils` a une colonne `profil` (branche `schema-enveloppe`).
- [ ] Matching (Charaf) : les compétences des offres peuvent-elles être normalisées à la collecte (« Apache Spark » / « Spark »), et la ville laissée vide au lieu de « Casablanca » quand elle est inconnue ?

## E6 : Qualité & Sécurité

- [ ] Le dossier `docs/ia/` vous convient-il ?
- [ ] Faut-il fusionner la branche `section1-prompts-llm` vers `main` ou vers `dev` ?
- [ ] `google-generativeai` et `openai` (dans `requirements.txt`) sont-ils utilisés ? Faut-il regrouper les doublons (`fastapi`, `pydantic`, `pytest`) ?
- [ ] Voulez-vous reprendre dans `backend/tests/` les 24 vérifications de `verifier_schema_cv.py` ?
- [ ] Peut-on ajouter dans la matrice RGPD la règle « Gemini : CV fictifs uniquement », et citer la minimisation des données dans le rapport ?
- [ ] Pouvez-vous vérifier régulièrement que `.env` reste ignoré par Git ? (Il l'était le 2026-11-19.)
- [ ] Matching : le cache des vecteurs (en mémoire, 5 000 au plus, perdu au redémarrage) et la dépendance lourde (PyTorch : 930 Mo installés, plus 458 Mo de modèle) vous conviennent-ils ? Voulez-vous reprendre `verifier_matching.py` dans `backend/tests/` ?

## Architecture & Docker (Rabiaa)

- [ ] Matching : l'image Docker grossit d'environ 1,4 Go (mesuré sous Windows) avec PyTorch CPU et le modèle. Peut-on installer PyTorch en version CPU seulement dans le `Dockerfile`, et mettre le cache du modèle (`HF_HOME`) dans un volume pour ne pas le retélécharger à chaque construction ?

## Toute l'équipe

- [ ] Valide-t-on `llm_client` et ses 3 modes (proposition hors du plan officiel) ?
- [ ] Confirme-t-on `qwen3.5:4b` et les seuils ([choix-llm.md](choix-llm.md)) ?
- [ ] Le réessai automatique après une erreur 503 de Gemini (2 réessais, après 2 s puis 5 s) vous convient-il ?
- [ ] Garde-t-on le schéma complet, ou la variante compacte (plus rapide sur un CV long, mais sans certifications, réalisations ni centres d'intérêt) ?
