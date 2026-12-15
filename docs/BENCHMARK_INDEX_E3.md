# Benchmarks d'indexation PostgreSQL — Tâche E3 (Résultats définitifs)

> **Comparaison définitive mesurée** : révision historique `718b4bfd4fcb` (**24 index**) vs révision finale optimisée `c4e9b2a7d103` (**25 index**, après retrait de l'index composite `ix_journal_activite_user_cree_le_id`).

---

## 1. Environnement expérimental

- **SGBD** : PostgreSQL `17.12 (Debian 17.12-1.pgdg13+1)` (conteneur isolé `entretien_pg_e3_test`, hôte `127.0.0.1`, port exposé `5544`).
- **Bases comparées** : `entretien_e3_bench_before` (`718b4bfd4fcb`) et `entretien_e3_bench_after` (`c4e9b2a7d103`), clonées depuis le dataset `LARGE` avec contenu logique strictement identique vérifié par empreinte SHA-256 commune (`03f433aa5da9565417bf73bdb78da761d381c918e926f02a33751b3b8f32171d`).
- **Extension activée sur AFTER** : `pg_trgm`.

### Cardinalités du dataset `LARGE` (`seed = 20261215`, `date_reference = 2026-12-15T12:00:00+00:00`)

| Table | Nombre de lignes |
|---|---:|
| `formules` | 3 |
| `utilisateurs` | 500 |
| `profils` | 500 |
| `offres` | 10 000 |
| `matching_resultats` | 100 000 |
| `candidatures` | 25 000 |
| `journal_activite` | 100 000 |
| `utilisation_formules` | 1 500 |
| **Total** | **237 503** |

---

## 2. Méthodologie reproductible

- **Lectures (Q1–Q4)** : `VACUUM (ANALYZE)` initial sur les deux bases, vérification d'équivalence stricte des résultats et comptages avant mesure, **3 exécutions de chauffe** suivies de **10 exécutions mesurées** par scénario en alternant `BEFORE`/`AFTER`, avec `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` et lecture des buffers uniquement sur le nœud racine (sans double comptage).
- **Écritures (Q5–Q6)** : campagne séparée (`--mode write`), **mesure exploratoire unique** (`repetitions = 1`, non une médiane de 10 répétitions) en transaction annulée (`ROLLBACK`), avec vérification post-rollback de restauration des lignes/relations et recontrôle de l'empreinte logique complète après campagne.

---

## 3. Coût de stockage et comparaison des index

| Configuration | Révision | Nombre d'index | Taille totale mesurée | Différence vs `BEFORE` |
|---|---|---:|---:|---|
| Historique (`BEFORE`) | `718b4bfd4fcb` | 24 | **19 259 392 octets** (~18,37 Mio) | — |
| Intermédiaire *(campagne précédente)* | `a8f3c2d1e904` | 26 | 33 267 712 octets (~31,73 Mio) | +14 196 736 octets (+74,44 %) |
| **Finale retenue (`AFTER`)** | `c4e9b2a7d103` | **25** | **26 804 224 octets** (~25,56 Mio) | **+7 544 832 octets (+39,17 %)** |

### Justification des choix finaux
- **Retrait de `ix_journal_activite_user_cree_le_id`** (~6,36 Mio en `a8f3c2d1e904`) : dans tous les scénarios Q1, PostgreSQL 17 a systématiquement préféré l'index simple `ix_journal_activite_utilisateur_id` suivi d'un tri en mémoire (`top-N heapsort`). Le retrait réduit le surcoût d'espace de `+74,44 %` à `+39,17 %`.
- **Conservation de `ix_matching_resultats_id_offre`** : réduit le temps de `DELETE CASCADE` (Q5) de `3,406 ms` à `1,038 ms` (`-69,52 %`).
- **Conservation de `ix_offres_titre_trgm` et `ix_offres_entreprise_trgm`** : accélère les recherches `ILIKE` sélectives (rares/absentes) de `×8,30` à `×9,77` dans Q2 (et `×234` à `×244` dans Q3 exploratoire).

---

## 4. Résultats détaillés des 15 scénarios de lecture (Q1–Q4)

| Scénario | Résultats | Médiane B (ms) | Médiane A (ms) | IQR B / A (ms) | Accélération | Gain (%) | Concluant | Buffers Hit (B / A) | Index utilisés (`AFTER`) |
|---|---:|---:|---:|---:|---:|---:|---|---|---|
| `Q1_actif_offset_0` | 50 | 0,1950 | 0,2005 | 0,0722 / 0,0897 | 0,97× | -2,82 % | Non | 19 / 19 | `ix_journal_activite_utilisateur_id` |
| `Q1_actif_offset_100` | 50 | 0,2185 | 0,2065 | 0,0263 / 0,0300 | 1,06× | +5,49 % | Non | 19 / 19 | `ix_journal_activite_utilisateur_id` |
| `Q1_peu_actif_offset_0` | 50 | 0,0675 | 0,0700 | 0,0425 / 0,0110 | 0,96× | -3,70 % | Non | 8 / 8 | `ix_journal_activite_utilisateur_id` |
| `Q1_actif_filtre_module` | 50 | 0,1610 | 0,1665 | 0,1233 / 0,0545 | 0,97× | -3,42 % | Non | 19 / 19 | `ix_journal_activite_utilisateur_id` |
| `Q2_actif_ilike_frequent` | 10 | 0,7195 | 0,7695 | 0,1512 / 0,1133 | 0,94× | -6,95 % | Non | 863 / 863 | `offres_pkey` (+ jointures) |
| `Q2_actif_ilike_rare` | 1 | 0,6975 | 0,0840 | 0,0872 / 0,0107 | **8,30×** | **+87,96 %** | Oui | 789 / 45 | `ix_offres_titre_trgm`, `ix_offres_entreprise_trgm` |
| `Q2_actif_ilike_absent` | 0 | 0,7520 | 0,0770 | 0,3867 / 0,0320 | **9,77×** | **+89,76 %** | Oui | 786 / 62 | `ix_offres_titre_trgm`, `ix_offres_entreprise_trgm` |
| `Q2_peu_actif_ilike_frequent` | 6 | 0,8955 | 0,8425 | 0,3265 / 0,2053 | 1,06× | +5,92 % | Oui | 846 / 846 | `offres_pkey` (+ jointures) |
| `Q2_actif_filtre_statut` | 10 | 0,5310 | 0,5100 | 0,0955 / 0,0827 | 1,04× | +3,95 % | Non | 971 / 971 | `offres_pkey` (+ jointures) |
| `Q3_explo_pagine_frequent` *(expl.)* | 20 | 0,1815 | 0,2465 | 0,0640 / 0,1065 | 0,74× | **-35,81 %** | Oui | 10 / 10 | `offres_pkey` |
| `Q3_explo_pagine_rare` *(expl.)* | 13 | 13,9485 | 0,0595 | 1,0358 / 0,0252 | **234,43×** | **+99,57 %** | Oui | 625 / 12 | `ix_offres_titre_trgm`, `ix_offres_entreprise_trgm` |
| `Q3_explo_pagine_absent` *(expl.)* | 0 | 16,8615 | 0,0710 | 5,8732 / 0,0265 | **237,49×** | **+99,58 %** | Oui | 625 / 62 | `ix_offres_titre_trgm`, `ix_offres_entreprise_trgm` |
| `Q3_explo_complet_frequent` *(expl.)* | 1 474 | 17,0150 | 3,2640 | 5,0103 / 0,6008 | **5,21×** | **+80,82 %** | Oui | 625 / 647 | `ix_offres_titre_trgm`, `ix_offres_entreprise_trgm` |
| `Q3_explo_complet_rare` *(expl.)* | 13 | 15,8540 | 0,0650 | 2,1415 / 0,0300 | **243,91×** | **+99,59 %** | Oui | 625 / 12 | `ix_offres_titre_trgm`, `ix_offres_entreprise_trgm` |
| `Q4_recommandations_non_regression` | 20 | 0,1930 | 0,2205 | 0,0920 / 0,0575 | 0,88× | -14,25 % | Non | 223 / 223 | `ix_matching_resultats_profil_score` |

### Requêtes `COUNT(*)` de pagination (Q2)

| Scénario Q2 | Total | Médiane B (ms) | Médiane A (ms) | Accélération | Gain (%) | Concluant | Buffers Hit (B / A) |
|---|---:|---:|---:|---:|---:|---|---|
| `Q2_actif_ilike_frequent` | 17 | 0,7710 | 0,8345 | 0,92× | **-8,24 %** | Oui | 847 / 847 |
| `Q2_actif_ilike_rare` | 1 | 0,8590 | 0,0900 | **9,54×** | **+89,52 %** | Oui | 789 / 45 |
| `Q2_actif_ilike_absent` | 0 | 0,6985 | 0,0720 | **9,70×** | **+89,69 %** | Oui | 786 / 62 |
| `Q2_peu_actif_ilike_frequent` | 6 | 0,7000 | 0,7695 | 0,91× | **-9,93 %** | Oui | 841 / 841 |
| `Q2_actif_filtre_statut` | 89 | 0,4950 | 0,4860 | 1,02× | +1,82 % | Non | 883 / 883 |

---

## 5. Analyse des plans `EXPLAIN ANALYZE` et des buffers

- **Q1** : écarts absolus inférieurs à `0,013 ms` sur les quatre scénarios ; même plan `Index Scan (ix_journal_activite_utilisateur_id)` + `Sort (top-N heapsort)`, mêmes buffers (`19` ou `8` `shared hit`).
- **Q2 & Q3** : sur termes rares/absents, le plan bascule vers `Bitmap Index Scan` + `Bitmap Heap Scan` sur `ix_offres_titre_trgm` et `ix_offres_entreprise_trgm`, réduisant les blocs lus en Q2 de `786–789` à `45–62` blocs. Sur termes fréquents (`Q2_actif_ilike_frequent COUNT`, `Q2_peu_actif_ilike_frequent COUNT`, `Q3_explo_pagine_frequent`), des régressions de `-8,24 %` à `-35,81 %` sont observées sur des durées inférieures à `1 ms` (même plan, variance d'exécution à ~0,2–0,8 ms).
- **Q4** : `0,193 ms -> 0,2205 ms` (écart `0,0275 ms`, `concluant = False`, `223` blocs identiques).

---

## 6. Résultats Q5 et Q6 *(mesures exploratoires uniques)*

- **Q5 (`DELETE FROM offres WHERE id_offre = 5384`)** : `3,406 ms` (`BEFORE`) → `1,038 ms` (`AFTER`), réduction de **69,52 %** (`×3,28`), `20` appels de triggers FK (`0,367 ms` sur `matching_resultats_id_offre_fkey` et `0,493 ms` sur `candidatures_id_matching_fkey` en `AFTER`).
- **Q6 (`INSERT` 1 000 offres + 1 000 matchings, côté client Python)** :
  - `BEFORE` : offres `448,1822 ms` + matchings `120,2418 ms` = **`568,4240 ms`**.
  - `AFTER` : offres `359,8983 ms` + matchings `118,6802 ms` = **`478,5785 ms`** (réduction observée de **15,81 %**, `×1,19`).

---

## 7. Limites méthodologiques

- **Q3** est un benchmark exploratoire et ne représente pas une accélération globale de l'application.
- **Q5 et Q6** reposent sur une mesure exploratoire unique (`repetitions = 1`), non une médiane de 10 répétitions ; les gains ne sont pas statistiquement garantis.
- **Q6** inclut le temps client Python et SQLAlchemy, ainsi que le comportement par défaut `fastupdate=on` des index `GIN`.
- Les lectures Q1–Q4 ont été exécutées en **cache chaud** (`shared read = 0`).
- Le `ROLLBACK` garantit l'intégrité logique mais ne restaure ni l'état physique des pages PostgreSQL ni les compteurs de séquences.

---

## 8. Commandes de reproduction (Windows PowerShell)

```powershell
$pythonExe = "C:\Users\aimane\OneDrive\Desktop\entretien-garanti\backend\.venv\Scripts\python.exe"

& $pythonExe backend/scripts/executer_benchmarks_e3.py --mode read --before-url "postgresql+psycopg2://pgtest:pgtest@127.0.0.1:5544/entretien_e3_bench_before" --after-url "postgresql+psycopg2://pgtest:pgtest@127.0.0.1:5544/entretien_e3_bench_after" --json-out "$env:TEMP\entretien_e3_validation\benchmarks_e3_lecture_final.json" --csv-out "$env:TEMP\entretien_e3_validation\benchmarks_e3_lecture_final.csv"

& $pythonExe backend/scripts/executer_benchmarks_e3.py --mode write --before-url "postgresql+psycopg2://pgtest:pgtest@127.0.0.1:5544/entretien_e3_bench_before" --after-url "postgresql+psycopg2://pgtest:pgtest@127.0.0.1:5544/entretien_e3_bench_after" --json-out "$env:TEMP\entretien_e3_validation\benchmarks_e3_ecriture_final.json"
```
