# Client LLM : l'interrupteur `LLM_PROVIDER`

Sert à : expliquer comment appeler le LLM et choisir le mode (Ollama, Gemini, test). Pour : tous les membres, E1, E2, E6. Version 0.6 (pseudonymisation avant l'envoi), 2026-11-22. Code : [`backend/app/services/llm_client.py`](../../backend/app/services/llm_client.py). C'est une proposition d'E4, hors du plan officiel, **à valider par l'équipe**. Les autres rôles appellent toujours la même fonction et reçoivent toujours un objet Pydantic validé.

## 1. Les trois modes

| `LLM_PROVIDER` | Ce qui se passe | Données autorisées |
|---|---|---|
| `ollama` (par défaut) | Modèle local `qwen3.5:4b`. Privé, mais lent (plusieurs minutes par CV). | toutes |
| `gemini` | API Gemini, niveau gratuit. Rapide (quelques secondes). | **CV fictifs uniquement** ([pourquoi](choix-llm.md)) |
| `test` | Aucun modèle : une réponse fixe et fictive, tout de suite, sans réseau. | aucune |

## 2. Changer de mode

1. Ouvrir **son propre** `.env` (il reste sur son PC, il n'est jamais partagé ni poussé).
2. Écrire `LLM_PROVIDER=ollama`, `test` ou `gemini`. Pour Gemini, ajouter aussi `APP_ENV=dev` (ou `demo`) et `GEMINI_API_KEY=votre_cle_ici`.
3. Relancer l'application.

> **Piège : le fichier `.env` doit être chargé.** Le client lit seulement `os.environ`, jamais le fichier `.env`. Si rien ne charge ce fichier au démarrage, aucune variable n'existe, et le mode devient **`ollama`, en silence** (constaté pendant les tests). C'est pourquoi le client écrit, au premier appel, « LLM : mode actif : ollama (valeur par défaut) ». Qui charge `.env` : question posée à E1.

| Variable | Défaut | Rôle |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | l'interrupteur |
| `APP_ENV` | `prod` | `dev` ou `demo` obligatoire pour `gemini` |
| `GEMINI_API_KEY` | aucune | clé personnelle, mode `gemini` seulement |
| `GEMINI_MODELE` | `gemini-3.5-flash-lite` | modèle Gemini |
| `LLM_MODELE` | `qwen3.5:4b` | modèle Ollama |
| `OLLAMA_HOST_URL` | `http://localhost:11434` | adresse d'Ollama (depuis Docker : `http://host.docker.internal:11434`) |
| `LLM_TEMPERATURE` | `0` | réponses stables |
| `LLM_NUM_CTX` | `8192` | contexte Ollama (prompt + CV + réponse : au plus 3 243 tokens mesurés) |
| `LLM_TIMEOUT_S` | `600` | délai maximal par appel |
| `LLM_MODELE_EXTRACTION_CV`, `LLM_MODELE_OFFRE`, `LLM_MODELE_DOCUMENT` | modèle Ollama global | modèle facultatif par tâche |
| `GEMINI_MODELE_EXTRACTION_CV`, `GEMINI_MODELE_OFFRE`, `GEMINI_MODELE_DOCUMENT` | modèle Gemini global | équivalents pour Gemini |
| `LLM_MAX_OUTPUT_TOKENS` | `2048` | plafond de génération (Ollama `num_predict` / Gemini `maxOutputTokens`) |
| `LLM_CACHE_ENABLED` | `true` | active le cache exact en mémoire |
| `LLM_CACHE_TTL_S`, `LLM_CACHE_MAX_SIZE` | `3600`, `256` | durée de vie et nombre maximal de résultats |
| `LLM_MAX_CONCURRENCY` | `2` | nombre maximal d'appels fournisseur simultanés par processus |
| `LLM_COST_INPUT_USD_PER_1M`, `LLM_COST_OUTPUT_USD_PER_1M` | non définis | tarifs facultatifs pour estimer les coûts Gemini par million de tokens |

Les modèles par tâche retombent sur `LLM_MODELE` ou `GEMINI_MODELE` s'ils ne sont pas définis. Aucun nouveau modèle léger n'est imposé par défaut : il doit être installé et validé sur le benchmark avant d'être configuré. Le plafond de sortie est partagé entre les tâches pour préserver une seule option compatible avec le `.env` existant.

## 3. Exemple d'appel

```python
from app.schemas.cv import ProfilCV
from app.services.llm_client import charger_prompt, fournisseur_actif, generer_json

resultat = generer_json(None, texte_du_cv, ProfilCV)          # défaut : cv_extraction_v2 + contrôles
resultat = generer_json(None, texte_du_cv, ProfilCV, nom_prompt="cv_extraction_v1", controles=False)
profil = resultat.objet   # ProfilCV validé (et corrigé par les contrôles, sauf controles=False)
# aussi : .fournisseur, .modele, .duree_s, .duree_ms, .tentatives, .tokens_prompt, .tokens_generes,
# .corrections, .cache_hit, .cout_estime_usd
fournisseur_actif()       # "ollama", "gemini" ou "test" (sans secret) : utile pour un bandeau « mode démo »
```

- Si le premier argument n'est pas `None`, c'est le texte du prompt lui-même (ex. `charger_prompt(...)`). Le texte du CV remplace `{{TEXTE_CV}}`.
- `nom_prompt` (défaut `cv_extraction_v2`, mesurée sur 6 CV fictifs : [strategie-prompts.md](strategie-prompts.md)) ; `cv_extraction_v1` reste disponible.
- `pseudonymiser` (défaut `True`) : avant l'envoi, pour Ollama comme pour Gemini, [`pseudonymisation.py`](../../backend/app/services/pseudonymisation.py) remplace le nom, les e-mails, les téléphones (9 chiffres ou plus) et les liens personnels par `[NOM]`, `[EMAIL]`, `[TELEPHONE]`, `[LIEN]` (puis `[EMAIL_2]`… pour une autre valeur). La réponse est restaurée sur notre machine, **avant** les contrôles, qui lisent le texte d'origine. La table des marques reste en mémoire : jamais envoyée, jamais journalisée. `noms_connus=[...]` ajoute un nom sûr (ex. celui du compte, fourni par E1) ; sinon, le nom est cherché en tête du CV (2 à 4 mots sans chiffre ni mot de métier, confirmé par l'e-mail s'il y en a un). Limites : un nom écrit seulement plus loin, un prénom seul et l'adresse postale ne sont pas masqués ; la ville reste visible. `pseudonymiser=False` envoie le texte tel quel.
- `controles` (défaut `True`) : applique [`controles_profil.py`](../../backend/app/services/controles_profil.py) à un `ProfilCV` seulement (valeurs vides, pays, titre, mention, contrat, niveaux, compétences ; [table des diplômes](schemas-json.md)) ; `controles=False` les désactive. Les autres sorties ne sont pas touchées. `resultat.corrections` liste chaque correction : `{"champ": "...", "correction": "..."}`, **sans valeur du CV**. Jamais appliqué en mode `test`.
- `tache` : `extraction_cv` (défaut), `offre` ou `document`; sélectionne le modèle optionnel correspondant sans modifier les appels existants.
- Cache exact : clé SHA-256 des entrées, du schéma, de la tâche, du modèle, des contrôles et du prompt effectif ; ni le texte ni les données personnelles ne sont journalisés comme clé. Seuls les résultats réussis sont gardés en mémoire, avec TTL et taille bornés ; redémarrer l'application ou appeler `vider_cache_llm()` vide le cache. Les résultats cachés contiennent le résultat validé en mémoire : mettre `LLM_CACHE_ENABLED=false` si cette rétention temporaire n'est pas souhaitée.
- Les données JSON des profils/offres sont sérialisées sans espaces inutiles. Le contenu métier n'est pas tronqué automatiquement : une coupure de CV ou d'offre pourrait faire perdre un fait nécessaire à la validation anti-hallucination.

## 4. Protections et erreurs

| Protection | Comportement |
|---|---|
| Garde-fou Gemini | `gemini` est refusé si `APP_ENV` n'est pas `dev` ou `demo` (`ErreurModeInterdit`). |
| Clé | Elle est envoyée dans l'en-tête `x-goog-api-key`, jamais dans l'URL. Si elle manque : `ErreurConfiguration`. |
| Journaux | Mode, modèle, durée, tentatives, tokens, nombre de corrections et nombre de valeurs masquées. Jamais le CV, jamais la clé. |
| Cache LLM | Hit/miss journalisé sans contenu utilisateur ; taille et TTL bornés en mémoire. |
| Concurrence | Les appels fournisseur synchrones sont limités par `LLM_MAX_CONCURRENCY` (2 par défaut), dans chaque processus backend. |
| Coût estimé | `ResultatLLM.cout_estime_usd` vaut 0 pour Ollama/test ; pour Gemini, il reste `null` tant que les deux tarifs ne sont pas configurés. Ce calcul est une estimation, pas une facture. |
| Pseudonymisation | Nom, e-mail, téléphone et liens masqués avant l'envoi, restaurés après la réponse (voir section 3). |
| JSON invalide | Une seule nouvelle tentative, avec l'erreur renvoyée au modèle. Ensuite : `ErreurSortieInvalide`. |
| Délai | Chaque appel est limité par `LLM_TIMEOUT_S`. Au-delà : `ErreurDelai`. |
| Erreur 503 de Gemini | 2 réessais au plus, après 2 s puis 5 s ; jamais pour une autre erreur. Ensuite : `ErreurFournisseur` (code dans `code_http`). |
| Mémoire (Ollama) | Le modèle reste chargé **10 minutes** après un appel (environ 3 Go de RAM). Pour libérer la mémoire tout de suite : `ollama stop qwen3.5:4b`. |
| Erreurs | Toutes héritent de `ErreurLLM` ; message en français, sans secret. |

## 5. Détails techniques

- **Ollama** : `POST /api/chat`, `stream: false`, `format` = schéma Pydantic, `num_predict` borné par `LLM_MAX_OUTPUT_TOKENS`, `think: false` si le modèle a un mode réflexion, `keep_alive: 10m`.
- **Gemini** : API REST `generateContent`, `generationConfig.maxOutputTokens` et `responseFormat.text` en JSON, `thinkingLevel: "minimal"`. Documentation : <https://aistudio.google.com/docs/structured-output>.
- **Schéma envoyé à Gemini** : les `$ref` sont remplacés par leur contenu ; `anyOf` + `null` devient `type: [T, "null"]` ; `pattern`, `default`, `examples` et `title` sont retirés ; **toutes les propriétés deviennent obligatoires, mais acceptent `null`**. Sans cette dernière règle, Gemini omettait presque tous les champs. Pydantic contrôle quand même tout après la réponse.
- **Test** : réponse fixe [`llm_fixtures/profil_cv_test.json`](../../backend/app/services/llm_fixtures/profil_cv_test.json) (profil fictif).

## 6. Testé et non testé

Mesures : [benchmark/resultats.md](benchmark/resultats.md) (CV fictifs, une mesure par cas).

| Testé | Pas encore testé |
|---|---|
| Cache LLM, routage, plafonds de sortie et estimation de coût | Mesures de latence et de coût sur de vrais appels Gemini après configuration des tarifs |
| Mode `gemini` sur 5 CV, puis sur 3 CV français et 3 CV anglais | Délai maximal en conditions réelles |
| Mode `ollama` par défaut (sans `LLM_PROVIDER`), sur cv4 | Mode `ollama` sur un CV long |
| Hors ligne, avec de fausses réponses : garde-fou, réessai 503, message du mode, `nom_prompt`, contrôles par défaut et `controles=False` (`verifier_v2.py`) ; pseudonymisation sur 6 CV, Ollama et Gemini, contrôles inchangés (`verifier_pseudonymisation.py`, 31 vérifications) | Réessai 503 avec la vraie API ; erreur 429 réelle ; limites du niveau gratuit (non publiées) |
| Mode `ollama` avec v1 et v2 (`controles=False`) sur 6 CV, contrôles appliqués ensuite hors ligne | **Les nouveaux défauts (v2 + contrôles dans le même appel) avec un vrai modèle** |
