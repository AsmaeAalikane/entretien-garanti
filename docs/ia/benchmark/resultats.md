# Résultats des mesures

Sert à : donner les mesures réelles de l'extraction de CV et justifier le choix du modèle. Pour : toute l'équipe, E6. Version 2.0 (synthèse), 2026-11-19.

**Portée : 5 CV fictifs, une mesure par cas.** Un test Gemini a aussi porté sur 3 CV français et 3 CV anglais. Ce sont des tendances, pas des moyennes. Tous les chiffres ont été mesurés (métadonnées d'Ollama ou de Gemini, et chronomètre).

## 1. Synthèse

| Test | Modèle | CV | JSON valides | Inventions / écarts (contrôle automatique) | Durée par CV |
|---|---|---|---|---|---|
| Benchmark, délai 300 s | `llama3.2:3b` | 5 | 3/5 | 0 entreprise ou diplôme inventé ; 1/5 CV sans écart | médiane 203,8 s |
| Benchmark, délai 300 s | `qwen3.5:4b` | 5 | 2/5 (3 délais dépassés) | 0 ; 2/2 réponses sans écart | médiane 302,1 s |
| Délai 600 s | `qwen3.5:4b` | cv1, cv2, cv4 | 3/3 | 0 ; aucun écart | cv1 517,2 s ; cv2 406,5 s ; cv4 126,2 s |
| `llm_client`, mode par défaut | `qwen3.5:4b` | cv4 | 1/1, 1 tentative | 0 ; aucun écart | 165,61 s |
| `llm_client`, mode `gemini` | `gemini-3.5-flash-lite` | 5 | 5/5 au 1er essai | 0 ; aucun écart | 6,90 à 10,19 s (médiane 9,65 s) |
| `llm_client`, mode `gemini` | `gemini-3.5-flash-lite` | 3 FR + 3 EN | 5/6 (cv3 : trois erreurs 503) | 0 ; aucun écart | 2,87 à 8,63 s |

En local, la vitesse de génération est d'environ 3 à 4 tokens/s. Sur cv4 via `llm_client` : 7,96 s de chargement du modèle, 82,95 s de lecture du prompt (1 854 tokens), 70,54 s de génération (292 tokens). Sur un CV long, la génération représente environ deux tiers du temps.

## 2. Ce que la relecture manuelle a trouvé

Le contrôle automatique ne voit pas ces erreurs.

| Modèle | Erreurs relevées |
|---|---|
| `llama3.2:3b` | Sur le CV piégé : compétences seulement évoquées extraites (Spark, Kubernetes, Deep Learning, Python), mois inventés, « Data Scientist » dans le champ e-mail. |
| `qwen3.5:4b` | `type_contrat` « cdi » inventé ; niveaux de langue inventés (« bon niveau » → `B1`, « bilingue » → `B2`) ; sur un CV à deux colonnes, 7 technologies attribuées au mauvais poste. |
| Gemini | Aucun type de contrat ni niveau de langue inventé. Niveaux de diplôme déduits (MSc ou ingénieur → `Bac+5`, BSc → `Bac+3`) ; quelques technologies et un `titre_profil` oubliés. |

## 3. Conclusions

- **Aucun modèle local ne passe tous les seuils** de [choix-llm.md](../choix-llm.md). En local, le problème est la **vitesse**, pas la qualité.
- **Recommandé : `qwen3.5:4b`** (à confirmer par l'équipe). C'est le seul modèle local sans compétence ni e-mail inventé, et toutes ses réponses sont sans écart. Conditions : délai de 600 s, extraction en tâche de fond, prompt v2.
- **`llama3.2:3b` est écarté** à cause de ses inventions sur le CV piégé.
- **Gemini** est de 12 à 59 fois plus rapide et a fait moins d'inventions sur ces CV. Mais 4 appels sur 10, puis 7 sur 12, ont reçu une erreur 503 (service surchargé). Et il reste **réservé aux CV fictifs**.
- **Variante compacte du schéma** : sur cv1, 398,7 s au lieu de 517,2 s. Ce gain n'est pas attribuable au seul schéma, car la vitesse a aussi varié entre les deux appels. Rien ne change sur cv4. Décision d'équipe en attente.

## 4. Historique utile

- **Premier passage invalidé** : aucune date n'était extraite. Le schéma plaçait les dates avant `poste`, et avec `format`, un champ placé trop tôt n'est jamais produit. Nous avons corrigé l'ordre et ajouté 2 vérifications.
- **Seuils revus après les mesures** : « médiane ≤ 90 s » était impossible sur ce CPU (108 s même pour le CV presque vide). Il est remplacé par 600 s par appel et une médiane ≤ 420 s. Un 4e seuil (CV sans écart) a été ajouté : sans lui, un JSON presque vide passait les autres seuils.
- **Gemini** : au premier appel, la réponse était presque vide, car aucun champ n'était obligatoire dans le schéma. Corrigé dans `llm_client`.
- **Mesure faussée** : au début du passage 2, deux modèles étaient en mémoire en même temps (0,5 Go de RAM libre). Le script décharge désormais chaque modèle après usage.
- **Un CV anglais a été retiré du dépôt** après le test français / anglais, parce qu'il correspondait à des informations d'une personne réelle. Seules ses mesures neutres sont comptées ci-dessus.

## 5. Refaire les mesures

```
python docs/ia/benchmark/benchmark_cv.py --modeles qwen3.5:4b --timeout 600 --sortie autre_rapport.md --cvs cv1_etudiant_fr.txt cv2_experimente_desordonne.txt cv3_anglais.txt cv4_presque_vide.txt cv5_piege.txt
```

Attention : sans `--sortie`, le script **remplace ce fichier**. Sans `--cvs`, il passe tous les `cv*.txt` (6), alors que ses seuils sont écrits pour 5. Les réponses brutes sont écrites hors du dépôt (`--dossier-sorties`).
