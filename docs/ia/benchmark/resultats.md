# Résultats des mesures

Sert à : donner les mesures réelles de l'extraction de CV et justifier le choix du modèle. Pour : toute l'équipe, E6. Version 2.2 (mesures v2), 2026-11-20.

**Portée : 5 CV fictifs, une mesure par cas.** Un test Gemini a aussi porté sur 3 CV français et 3 CV anglais ; le prompt v2, sur 6 CV (section 5). Ce sont des tendances, pas des moyennes. Tous les chiffres ont été mesurés (métadonnées d'Ollama ou de Gemini, et chronomètre).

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
- **Recommandé : `qwen3.5:4b`** (à confirmer par l'équipe). C'est le seul modèle local sans compétence ni e-mail inventé, et toutes ses réponses sont sans écart. Conditions : délai de 600 s, extraction en tâche de fond, prompt v2 avec contrôles.
- **`llama3.2:3b` est écarté** à cause de ses inventions sur le CV piégé.
- **Gemini** est de 12 à 59 fois plus rapide et a fait moins d'inventions sur ces CV. Mais 4 appels sur 10, puis 7 sur 12, ont reçu une erreur 503 (service surchargé). Et il reste **réservé aux CV fictifs**.
- **Variante compacte du schéma** : sur cv1, 398,7 s au lieu de 517,2 s. Ce gain n'est pas attribuable au seul schéma, car la vitesse a aussi varié entre les deux appels. Rien ne change sur cv4. Décision d'équipe en attente.

## 4. Historique utile

- **Premier passage invalidé** : aucune date n'était extraite. Le schéma plaçait les dates avant `poste`, et avec `format`, un champ placé trop tôt n'est jamais produit. Nous avons corrigé l'ordre et ajouté 2 vérifications.
- **Seuils revus après les mesures** : « médiane ≤ 90 s » était impossible sur ce CPU (108 s même pour le CV presque vide). Il est remplacé par 600 s par appel et une médiane ≤ 420 s. Un 4e seuil (CV sans écart) a été ajouté : sans lui, un JSON presque vide passait les autres seuils.
- **Gemini** : au premier appel, la réponse était presque vide, car aucun champ n'était obligatoire dans le schéma. Corrigé dans `llm_client`.
- **Mesure faussée** : au début du passage 2, deux modèles étaient en mémoire en même temps (0,5 Go de RAM libre). Le script décharge désormais chaque modèle après usage.
- **Un CV anglais a été retiré du dépôt** après le test français / anglais, parce qu'il correspondait à des informations d'une personne réelle. Seules ses mesures neutres sont comptées ci-dessus.

## 5. Prompt v2 : mesures et réglage

**6 CV fictifs distincts : 3 de réglage (cv4, cv5, cv2), 3 de vérification (cv1, cv3, cv6). Une mesure par cas.** `qwen3.5:4b` via `llm_client`, temperature 0, délai 600 s, sans contrôles ; contrôles appliqués ensuite hors ligne.

| Version | Tokens du prompt (cv4 / cv5 / cv2) | Durée (cv4 / cv5 / cv2) | Erreurs relues à la main |
|---|---|---|---|
| v1 | 1 854 / 1 980 / 2 176 | 179,6 / 218,5 / 320,9 s | « B2 » inventé (cv2), corrigé par les contrôles |
| v2 initiale | 1 037 / 1 163 / 1 359 | 153,7 / 190,4 / 267,3 s | `""` au lieu de `null`, pays inventé, titre manquant, « Bac+2 » non recopié, « natif » inventé, 2e essai sur cv4 |
| Essai 1 (gabarit `null`) | 1 056 / 1 182 / 1 378 | 153,5 / 234,3 / 335,3 s | phrase de recherche prise comme titre, nom manquant, une date et 2 technologies perdues |
| Essai 2 (retenu, −40 % de caractères) | 1 090 / 1 216 / 1 412 | 143,7 / 215,6 / 321,0 s | phrase de recherche en titre et « terminé » en mention : corrigés par 2 contrôles ajoutés |

**Vérification (v1 → v2)** : tokens du prompt 2 216 → 1 452 (cv1), 2 084 → 1 320 (cv3), 2 157 → 1 393 (cv6) ; durée 355,3 → 276,7 s, 294,8 → 215,8 s, 317,3 → **334,5 s**. JSON valide au 1er essai partout, aucun écart avec `attendus.json`. La v2 laissait le pays à `null` alors qu'il était écrit (3/3) : un contrôle le recopie maintenant depuis la ligne de la ville (validé hors ligne). **Ce contrôle a été écrit après avoir vu cv1, cv3 et cv6 : ce n'est pas une validation indépendante.**

**Bilan après contrôles, sur les 6 CV** : la v2 est au moins aussi précise que la v1 (titre, pays, niveaux, contrats, aucun `""`, rien d'inventé) et meilleure pour les technologies et les réalisations par poste (cv3, cv6). Manques connus de la v2 : permis B (cv1), Tableau et Excel chez Zelvoria (cv2), Python et SQL rangés dans « outils » (cv3), titre de cv1 (manqué aussi par la v1), technologies de deux colonnes mélangées (cv2, v1 et v2 : problème de lecture du CV, pas du prompt). La durée varie d'un appel à l'autre. **Décision : v2 et contrôles par défaut.** Non testé : ces nouveaux défauts dans un même appel avec un vrai modèle.

## 6. Refaire les mesures

```
python docs/ia/benchmark/benchmark_cv.py --modeles qwen3.5:4b --timeout 600 --sortie autre_rapport.md --cvs cv1_etudiant_fr.txt cv2_experimente_desordonne.txt cv3_anglais.txt cv4_presque_vide.txt cv5_piege.txt
```

Attention : sans `--sortie`, le script **remplace ce fichier**. Sans `--cvs`, il passe tous les `cv*.txt` (6), alors que ses seuils sont écrits pour 5. Les réponses brutes sont écrites hors du dépôt (`--dossier-sorties`).
