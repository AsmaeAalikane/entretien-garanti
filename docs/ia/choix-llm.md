# Choix du LLM

Sert à : expliquer quel modèle nous utilisons, pourquoi, avec quels seuils, et comment l'installer. Pour : toute l'équipe, E1, E6. Version 1.4, 2026-11-19.

## 1. La décision

- **Par défaut : Ollama en local**, modèle `qwen3.5:4b` (recommandé par le benchmark, **à confirmer par l'équipe**). Aucun CV ne quitte le PC.
- **En option : Gemini (niveau gratuit), modèle `gemini-3.5-flash-lite`, pour développer et faire des démos.** Il est rapide, mais **réservé aux CV fictifs**.
- Le choix se fait avec la variable `LLM_PROVIDER` : voir [llm-client.md](llm-client.md). Les mesures sont dans [benchmark/resultats.md](benchmark/resultats.md).
- Nous n'entraînons aucun modèle : ils sont téléchargés tout prêts (`ollama pull`).

| Pourquoi Ollama par défaut | Explication |
|---|---|
| Gratuit, sans quota | Le projet n'a aucun budget. |
| Données protégées | Les CV restent sur le PC (Loi 09-08, RGPD). |
| JSON forcé | Ollama accepte le schéma de `ProfilCV` dans `format`. |
| Hors ligne, reproductible | Même modèle et même tag pour toute l'équipe. |

## 2. Gemini : CV fictifs uniquement

D'après les conditions « Unpaid Services » de Google, le contenu envoyé au niveau gratuit et les réponses produites servent à fournir, améliorer et développer ses produits (notre traduction). En EEE, en Suisse et au Royaume-Uni, ce sont les conditions des services payants qui s'appliquent. Sources : <https://aistudio.google.com/docs/terms> (en vigueur au 23 mars 2026), <https://aistudio.google.com/docs/pricing>.

**Règle : jamais de vraies données avec Gemini.** Le code refuse Gemini si `APP_ENV` n'est pas `dev` ou `demo`, mais il ne sait pas si un CV est réel.

| Autre service | Pourquoi il est écarté (pages officielles, 2026-11-19) |
|---|---|
| Ollama Cloud | Les données sortent du PC, et il n'y a pas de sortie JSON forcée (« Cloud models currently do not support structured outputs », <https://docs.ollama.com/cloud>). |
| Mistral, plan gratuit | « we may use your data (input and output) to train our artificial intelligence models », avec un opt-out (<https://help.mistral.ai/en/articles/347617-do-you-use-my-user-data-to-train-your-artificial-intelligence-models>). Le nom « Experiment » n'apparaît sur aucune page consultée. |

## 3. Configuration de référence et modèles testés

Configuration : Windows, 16 Go de RAM, Intel Core i5 8e génération, **sans GPU dédié**. La limite est donc la vitesse de génération sur CPU.

| Rôle | Tag Ollama | Taille | Mode réflexion |
|---|---|---|---|
| Référence basse (~3B), écarté | `llama3.2:3b` | 2,0 Go | non |
| **Retenu (~4B)** | `qwen3.5:4b` | 3,3 à 4,0 Go | oui → désactivé |
| Plafond (~7B), non testé | `qwen2.5:7b` | 4,7 Go | non |
| Remplaçants (~4B) | `qwen3:4b`, `gemma3:4b` | 2,5 / 3,4 Go | oui → désactivé / non |

Tags vérifiés sur <https://ollama.com/library> le 2026-11-19.

## 4. Seuils de décision (à confirmer par l'équipe)

| Critère | Seuil |
|---|---|
| JSON valide au 1er essai | au moins 4 CV sur 5 |
| JSON valide après une nouvelle tentative | 5 sur 5 |
| Entreprise ou diplôme inventé | zéro |
| CV sans écart avec `attendus.json` | au moins 4 sur 5 |
| Temps | **600 s maximum par appel, médiane ≤ 420 s, extraction en tâche de fond** (remplace « médiane ≤ 90 s », impossible sur ce CPU) |

Règle : on retient **le plus petit modèle qui passe tous les seuils**. Aucun modèle ne les passe tous aujourd'hui (voir [benchmark/resultats.md](benchmark/resultats.md)).

## 5. Plan de repli

1. Améliorer d'abord le prompt (v2), et vérifier que le mode réflexion est bien désactivé.
2. Si la vitesse bloque : un modèle plus petit (`llama3.2:3b`, `qwen3.5:2b`).
3. Si la qualité bloque : un remplaçant de même taille (`qwen3:4b`, `gemma3:4b`).
4. Pour le développement et les démos seulement : le mode `gemini`, **avec des CV fictifs**.

## 6. Installation pour chaque membre

1. Installer Ollama depuis <https://ollama.com/download>. Vérifier avec `ollama --version`. Ollama écoute sur `http://localhost:11434`.
2. Optionnel : pour ranger les modèles ailleurs que dans le dossier `.ollama` de l'utilisateur, créer la variable `OLLAMA_MODELS`, puis relancer Ollama (<https://docs.ollama.com/faq>).
3. Télécharger le **même** modèle que l'équipe : `ollama pull qwen3.5:4b`.
4. Configurer son `.env` : voir [llm-client.md](llm-client.md).

À ne jamais faire : pousser un modèle ou le fichier `.env` sur GitHub ; mettre un vrai CV dans le dépôt.
