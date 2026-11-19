# Stratégie des prompts

Sert à : fixer les règles communes de nos prompts et décrire les 4 prompts du projet. Pour : E4, E1, E6. Version 1.2, 2026-11-19. Fichiers : [`backend/app/services/prompts/`](../../backend/app/services/prompts/).

## 1. Principes

| # | Principe | Application |
|---|---|---|
| 1 | Rôle clair, une seule tâche | « Tu es un extracteur de données de CV… » |
| 2 | Règles anti-invention | Règles courtes et numérotées : `null` si absent ; ne jamais déduire, reformuler ni calculer. |
| 3 | 1 ou 2 exemples fictifs | Ils montrent les pièges : compétence seulement souhaitée → non extraite ; « courant » → niveau `null`. |
| 4 | Température basse | `0` pour l'extraction ; au plus `0,3` pour la lettre. |
| 5 | Sortie JSON uniquement | « Réponds uniquement par le JSON », au début et à la fin du prompt. |
| 6 | Schéma donné deux fois | Le schéma complet est imposé au modèle (`format` pour Ollama, schéma adapté pour Gemini). Un **gabarit compact** est rappelé dans le prompt : environ 1 600 caractères, au lieu de 8 400 pour le schéma complet, trop long à relire sur CPU. |
| 7 | Une seule nouvelle tentative | Si Pydantic refuse le JSON, l'erreur est renvoyée au modèle, une fois. |
| 8 | Prompts versionnés | `_v1`, `_v2`… On ne modifie jamais un prompt déjà mesuré. |
| 9 | Contexte suffisant | `num_ctx: 8192` : le défaut d'Ollama (4096) est trop petit. |
| 10 | Réflexion au plus bas | `think: false` pour Ollama ; `minimal` pour Gemini. |
| 11 | Le LLM ne calcule jamais | Scores, durées et années d'expérience sont calculés par le code. |
| 12 | Même ordre de champs partout | Le gabarit suit l'ordre exact du schéma. Sinon, un champ placé trop tôt n'est jamais produit (constaté au benchmark). |

## 2. Les 4 prompts

| Prompt | Fichier | État | Sortie (détail : [schemas-json.md](schemas-json.md)) |
|---|---|---|---|
| Extraction du CV | `cv_extraction_v1.txt` | prêt | `ProfilCV` |
| Explication du score (S3) | `explication_score_v1.txt` | brouillon | `resume`, points forts, points à améliorer |
| Lettre de motivation (S4) | `lettre_v1.txt` | brouillon | lettre et `faits_utilises` (avec leur source) |
| Adaptation des mots-clés (S4) | `adaptation_cv_v1.txt` | brouillon | mots-clés avec leur source |

Tous passent par **une seule fonction**, `generer_json()`, dans `llm_client` (voir [llm-client.md](llm-client.md)). Les brouillons S3 et S4 utilisent des marques (`{{PROFIL_JSON}}`, `{{OFFRE_JSON}}`…) que `generer_json` ne remplit pas encore.

## 3. Contrôles par le code

Le prompt ne suffit pas : le code vérifie aussi.

| Contrôle | Où | État |
|---|---|---|
| Structure et listes fermées | Pydantic (`ProfilCV`, champs inconnus refusés) | en place |
| Entreprise, diplôme ou compétence absents du texte | `controle_invention()` (benchmark) | en place (à reprendre dans `llm_client`) |
| `type_contrat` et niveaux non écrits dans le CV | — | à écrire (inventions vues à la relecture) |
| Source de chaque fait d'une lettre | — | à écrire en S4 (E4 + E6) |

Vérifications sans modèle :
- `python docs/ia/benchmark/verifier_schema_cv.py` : 24/24. Ce script contrôle aussi que le gabarit du prompt a les mêmes champs que le schéma, dans le même ordre.
- `python docs/ia/benchmark/benchmark_cv.py --auto-test` : 7/7.

## 4. Prochaine version : `cv_extraction_v2.txt`

Ce que montrent les mesures (détail : [benchmark/resultats.md](benchmark/resultats.md)) :

1. **Un prompt plus court.** Il compte environ 1 850 tokens, et leur lecture a pris 82,95 s sur cv4, soit la moitié du temps total. Pistes : un exemple plus court, des règles regroupées, un gabarit plus compact. Il faut garder les règles anti-invention et mesurer la qualité sur les mêmes CV.
2. **Interdire de déduire** `type_contrat`, le niveau de langue (« bon niveau », « bilingue » → `null`) et le niveau de diplôme quand il n'est pas écrit.
3. **Mieux repérer** `titre_profil` et les technologies de chaque poste. Pour les CV à deux colonnes, une question est posée à E5.
