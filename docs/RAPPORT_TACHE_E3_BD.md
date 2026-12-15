# Rapport final — Tâche E3 : Nettoyage des scripts SQL, indexation et jeux de données d'évaluation

## 1. Contexte et objectifs
Dans le cadre du projet « Entretien Garanti » (PostgreSQL 17, FastAPI, SQLAlchemy 2.0, Alembic), la tâche E3 de la dernière section visait à :
1. Nettoyer et consolider la couche base de données et son initialisation.
2. Optimiser l'indexation PostgreSQL par migrations Alembic réversibles et vérifiées.
3. Construire deux jeux de données d'évaluation déterministes et isolés (`SMALL` et `LARGE`).
4. Mesurer objectivement les performances Avant/Après via `EXPLAIN (ANALYZE, BUFFERS)`.

---

## 2. Audit initial de la base
L'audit initial du dépôt a mis en évidence :
- L'absence de fichiers `.sql` bruts : le schéma est porté par les 8 modèles SQLAlchemy (`formules`, `utilisateurs`, `utilisation_formules`, `profils`, `offres`, `matching_resultats`, `candidatures`, `journal_activite`).
- Une duplication de connexion entre [connection.py](../backend/app/database/connection.py) et [session.py](../backend/app/database/session.py).
- Un appel à `init_db()` à l'import de [main.py](../backend/app/main.py) exécutant `DROP TABLE IF EXISTS users` et `Base.metadata.create_all()`.
- Deux index redondants (`ix_utilisateurs_email`, `ix_journal_activite_id`) et une clé étrangère non indexée (`matching_resultats.id_offre`).

---

## 3. Nettoyage et consolidation de la couche SQLAlchemy
- [session.py](../backend/app/database/session.py) est l'unique source pour `DATABASE_URL`, `engine`, `SessionLocal` et `get_db`.
- [connection.py](../backend/app/database/connection.py) est conservé comme alias de compatibilité vers `session.py`, sans identifiants codés en dur.
- [main.py](../backend/app/main.py) utilise un `lifespan` FastAPI asynchrone (aucune opération DB lors d'un simple `import app.main`).
- [init_db.py](../backend/app/database/init_db.py) supprime `DROP TABLE IF EXISTS users` et `Base.metadata.create_all()`, et initialise les 3 formules (`GRATUITE` 10/2, `STANDARD` 50/20, `PREMIUM` -1/-1) de façon idempotente (`ON CONFLICT DO NOTHING`).

---

## 4. Gestion des migrations Alembic
Historique linéaire à une seule tête (`c4e9b2a7d103`), avec support de `Config.attributes["connection"]` dans [env.py](../backend/alembic/env.py) et verrou `pg_advisory_xact_lock` dans `init_db.py` :
- `d55a5d5b58b4` → `718b4bfd4fcb` : migrations historiques conservées intactes (24 index).
- `a8f3c2d1e904` ([a8f3c2d1e904_optimisation_index_et_pg_trgm.py](../backend/alembic/versions/a8f3c2d1e904_optimisation_index_et_pg_trgm.py)) : activation `pg_trgm`, suppression des 2 index redondants, création de 4 index (26 index).
- `c4e9b2a7d103` ([c4e9b2a7d103_retrait_index_composite_journal.py](../backend/alembic/versions/c4e9b2a7d103_retrait_index_composite_journal.py)) : migration corrective retirant `ix_journal_activite_user_cree_le_id` (25 index).

Commande Alembic recommandée sous Windows PowerShell depuis `backend/` :
```powershell
& "C:\Users\aimane\OneDrive\Desktop\entretien-garanti\backend\.venv\Scripts\python.exe" -m alembic upgrade head
```

---

## 5. Adoption sécurisée des anciennes bases
[schema_historique.py](../backend/app/database/schema_historique.py) fige les schémas `718b4bfd4fcb` (24 index) et `a8f3c2d1e904` (26 index).
`verifier_schema_selon_etat()` et `verifier_compatibilite_schema()` contrôlent strictement types, longueurs, nullabilité, défauts serveur, séquences, `PK`, `UNIQUE`, `CHECK`, `FK` (`ON DELETE`/`ON UPDATE`), validité et opclasses `pg_index` avant d'autoriser `--adopter-schema-existant` (`stamp 718b4bfd4fcb` puis `upgrade head`). Toute base incompatible est rejetée sans modification.

---

## 6. Optimisation des index
Configuration finale (`c4e9b2a7d103`, **25 index**, **26 804 224 octets** contre **19 259 392 octets** en `718b4bfd4fcb`, soit **+39,17 %**) :
- **Supprimés (redondants)** : `ix_utilisateurs_email`, `ix_journal_activite_id`.
- **Conservés** : `ix_matching_resultats_id_offre`, `ix_offres_titre_trgm`, `ix_offres_entreprise_trgm`, `ix_journal_activite_utilisateur_id`, `ix_matching_resultats_profil_score`.
- **Retiré par `c4e9b2a7d103`** : `ix_journal_activite_user_cree_le_id` (~6,36 Mio en `a8f3c2d1e904`, inutilisé par PostgreSQL 17 dans Q1).

---

## 7. Génération des datasets `SMALL` et `LARGE`
Implémentée dans [eval_datasets.py](../backend/app/database/eval_datasets.py) et [generer_datasets_eval.py](../backend/scripts/generer_datasets_eval.py) :
- `SMALL` (`entretien_e3_eval_small`, 133 lignes, SHA-256 `ecf7d2113bf488f10b9f863d53267b6192a1b87fb79cfd469e9833bd19bc9052`).
- `LARGE` (`entretien_e3_eval_large`, 237 503 lignes, SHA-256 `03f433aa5da9565417bf73bdb78da761d381c918e926f02a33751b3b8f32171d`).

---

## 8. Reproductibilité et sécurité des données synthétiques
- Seed fixe (`20261215`), `random.Random(seed)` local, date de référence UTC fixe (`2026-12-15T12:00:00+00:00`), profils validés par `ProfilCV`, données 100 % synthétiques, empreinte SHA-256 calculée sur le contenu logique canonique.
- Garde-fous stricts : URL explicite sur `127.0.0.1:5544` sans paramètres `query`, bases restreintes (`entretien_e3_eval_small` / `entretien_e3_eval_large`), vérification de révision, refus de toute base métier non vide, transaction atomique et aucun secret journalisé.

---

## 9. Benchmarks et résultats
La campagne définitive comparant `718b4bfd4fcb` (24 index) à `c4e9b2a7d103` (25 index) sur PostgreSQL 17.12 est détaillée dans [BENCHMARK_INDEX_E3.md](../docs/BENCHMARK_INDEX_E3.md) :
- **Q1** : écarts absolus `< 0,013 ms` (non concluants, `ix_journal_activite_utilisateur_id` conservé).
- **Q2** : rare `0,6975 -> 0,0840 ms` (`×8,30`) ; absent `0,7520 -> 0,0770 ms` (`×9,77`) ; fréquent `-6,95 %` (`COUNT` `-8,24 %` et `-9,93 %`).
- **Q3 *(exploratoire)*** : paginé rare `13,9485 -> 0,0595 ms`, absent `16,8615 -> 0,0710 ms`, complet fréquent `17,0150 -> 3,2640 ms`, complet rare `15,8540 -> 0,0650 ms`.
- **Q4** : `0,1930 -> 0,2205 ms` (non concluant).
- **Q5 *(mesure unique)*** : `3,406 -> 1,038 ms` (`-69,52 %`).
- **Q6 *(mesure unique côté client)*** : `568,424 -> 478,5785 ms` (`-15,81 %`).

---

## 10. Tests et validations (V1 à V7 validées)
- Historique Alembic linéaire (`c4e9b2a7d103`), migration de `SMALL`, `LARGE`, `bench_after` et `integration` avec conservation des empreintes SHA-256, vérification des 25 index définitifs, downgrade/upgrade de `c4e9b2a7d103` validés.
- **96 tests unitaires et de non-régression réussis**, 2 tests optionnels ignorés (`11,50 s`).
- **72 tests d'intégration PostgreSQL réussis** (`6,70 s`), soit **168 tests réussis, 0 échec, 2 ignorés** (3 formules conservées, autres tables vides après rollback des tests).
- `git diff --check` réussi.

---

## 11. Limites et perspectives
- Les comptes synthétiques utilisent une empreinte fictive fixe et ne sont pas destinés à une connexion réelle.
- Les lectures reflètent un cache chaud ; Q5/Q6 sont des mesures uniques et le `ROLLBACK` ne restaure pas l'état physique des pages ni les séquences PostgreSQL.
- Les évolutions futures (documents adaptés, simulation d'entretien, e-mails) s'appuieront sur des migrations Alembic dédiées.

---

## 12. Conclusion
La tâche E3 est entièrement terminée et validée : couche SQLAlchemy unifiée, chaîne Alembic `718b4bfd4fcb` → `a8f3c2d1e904` → `c4e9b2a7d103` vérifiée, datasets `SMALL`/`LARGE` reproductibles et benchmarks définitifs documentés.
