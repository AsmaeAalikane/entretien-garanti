# Client LLM : l'interrupteur `LLM_PROVIDER`

Sert à : expliquer comment appeler le LLM et choisir le mode (Ollama, Gemini, test). Pour : tous les membres, E1, E2, E6. Version 0.3, 2026-11-19. Code : [`backend/app/services/llm_client.py`](../../backend/app/services/llm_client.py). C'est une proposition d'E4, hors du plan officiel, **à valider par l'équipe**.

## 1. Les trois modes

| `LLM_PROVIDER` | Ce qui se passe | Données autorisées |
|---|---|---|
| `ollama` (par défaut) | Modèle local `qwen3.5:4b`. Privé, mais lent (plusieurs minutes par CV). | toutes |
| `gemini` | API Gemini, niveau gratuit. Rapide (quelques secondes). | **CV fictifs uniquement** ([pourquoi](choix-llm.md)) |
| `test` | Aucun modèle : une réponse fixe et fictive, tout de suite, sans réseau. | aucune |

Pour les autres rôles, rien ne change : on appelle toujours la même fonction, et on reçoit toujours un objet Pydantic validé.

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

## 3. Exemple d'appel

```python
from app.schemas.cv import ProfilCV
from app.services.llm_client import charger_prompt, fournisseur_actif, generer_json

resultat = generer_json(charger_prompt("cv_extraction_v1"), texte_du_cv, ProfilCV)
profil = resultat.objet   # ProfilCV validé
# aussi : resultat.fournisseur, .modele, .duree_s, .tentatives, .tokens_prompt, .tokens_generes
fournisseur_actif()       # "ollama", "gemini" ou "test" (sans secret) : utile pour un bandeau « mode démo »
```

Le texte remplace `{{TEXTE_CV}}` (ou `{{TEXTE}}`) dans le prompt.

## 4. Protections et erreurs

| Protection | Comportement |
|---|---|
| Garde-fou Gemini | `gemini` est refusé si `APP_ENV` n'est pas `dev` ou `demo` (`ErreurModeInterdit`). |
| Clé | Elle est envoyée dans l'en-tête `x-goog-api-key`, jamais dans l'URL. Si elle manque : `ErreurConfiguration`. |
| Journaux | Ils contiennent seulement le mode, le modèle, la durée, les tentatives et les tokens. Jamais le CV, jamais la clé. |
| JSON invalide | Une seule nouvelle tentative, avec l'erreur renvoyée au modèle. Ensuite : `ErreurSortieInvalide`. |
| Délai | Chaque appel est limité par `LLM_TIMEOUT_S`. Au-delà : `ErreurDelai`. |
| Erreur 503 de Gemini | 2 réessais au plus, après 2 s puis 5 s ; jamais pour une autre erreur. Ensuite : `ErreurFournisseur` (code dans `code_http`). |
| Mémoire (Ollama) | Le modèle reste chargé **10 minutes** après un appel (environ 3 Go de RAM). Pour libérer la mémoire tout de suite : `ollama stop qwen3.5:4b`. |

Toutes les erreurs héritent de `ErreurLLM` et ont un message en français, sans secret.

## 5. Détails techniques

- **Ollama** : `POST /api/chat`, `stream: false`, `format` = schéma Pydantic, `think: false` si le modèle a un mode réflexion, `keep_alive: 10m`.
- **Gemini** : API REST `generateContent` (dite « legacy », mais toujours prise en charge), `generationConfig.responseFormat.text` en JSON, `thinkingLevel: "minimal"`. Documentation : <https://aistudio.google.com/docs/structured-output>.
- **Schéma envoyé à Gemini** : les `$ref` sont remplacés par leur contenu ; `anyOf` + `null` devient `type: [T, "null"]` ; `pattern`, `default`, `examples` et `title` sont retirés ; **toutes les propriétés deviennent obligatoires, mais acceptent `null`**. Sans cette dernière règle, Gemini omettait presque tous les champs. Pydantic contrôle quand même tout après la réponse.
- **Test** : la réponse fixe est [`llm_fixtures/profil_cv_test.json`](../../backend/app/services/llm_fixtures/profil_cv_test.json) (profil fictif).

## 6. Testé et non testé

Mesures : voir [benchmark/resultats.md](benchmark/resultats.md). CV fictifs uniquement, une mesure par cas.

| Testé | Pas encore testé |
|---|---|
| Mode `test` | Nouvelle tentative après un JSON invalide (aucun cas rencontré) |
| Mode `gemini` sur 5 CV, puis sur 3 CV français et 3 CV anglais | Délai maximal en conditions réelles |
| Mode `ollama` par défaut (sans `LLM_PROVIDER`), sur cv4 | Mode `ollama` sur un CV long |
| Garde-fou, réessai 503 et message du mode actif : hors ligne, avec de fausses réponses | Réessai 503 avec la vraie API ; erreur 429 réelle |
| | Limites du niveau gratuit de Gemini : non publiées |
