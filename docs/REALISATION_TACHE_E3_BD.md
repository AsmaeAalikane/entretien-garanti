# Tâche E3 - Sauvegarde automatisée des offres collectées et stockage des scores de pertinence


## 1. Objectif de la tâche

La tâche demandait de mettre en place la partie base de données correspondant à la Section 3 du planning :

> Sauvegarder automatiquement les offres collectées et stocker les scores de pertinence dans `Candidature`.

Dans le modèle déjà conçu, un score n'est pas stocké directement dans la table `candidatures`. Il est stocké dans `matching_resultats`, puis la candidature référence ce matching via `id_matching`.

La chaîne de données mise en œuvre est donc :

```text
Offre collectée
    -> table offres
    -> calcul du matching par le moteur IA
    -> table matching_resultats (score, explication, détails)
    -> table candidatures (liaison vers matching_resultats)
```

Cette conception évite la duplication du score et conserve une relation claire :

- une candidature appartient à un seul matching ;
- un matching relie exactement un profil à une offre ;
- un profil ne peut avoir qu'un seul score pour une même offre.

## 2. Contexte et état initial

Le projet disposait déjà des modèles SQLAlchemy suivants :

- `Offre` : annonces collectées ;
- `Profil` : profil issu du CV ;
- `MatchingResultat` : score calculé profil-offre ;
- `Candidature` : suivi de la candidature.

Le moteur IA `calculer_matching()` produisait déjà un objet `ResultatMatching` contenant :

- l'identifiant de l'offre ;
- le score de pertinence ;
- le cosinus ;
- les compétences communes ;
- les compétences manquantes ;
- les compétences souhaitées communes ;
- la correspondance de ville ;
- l'explication du score.

Il restait à connecter ces résultats à PostgreSQL de manière automatique et dédupliquée.

## 3. Fichiers réalisés ou modifiés

### 3.1 Nouveau service de persistance

Fichier :

`backend/app/services/matching_persistence.py`

Ce service contient les fonctions suivantes :

- `sauvegarder_offres_collectees()` ;
- `sauvegarder_matchings()` ;
- `sauvegarder_candidatures()` ;
- `enregistrer_collecte_et_matchings()`.

### 3.2 Modèle de matching enrichi

Fichier :

`backend/app/models/matching_resultat.py`

Une colonne JSONB `details` a été ajoutée au modèle `MatchingResultat` pour conserver les informations utiles au tableau de bord :

- cosinus ;
- compétences communes ;
- compétences manquantes ;
- compétences souhaitées communes ;
- correspondance de ville.

Le score reste dans `score_matching`, limité de 0 à 100 par une contrainte SQL.

### 3.3 Tests d'intégration

Fichier :

`backend/tests/test_database.py`

Les tests couvrent la collecte en lot, la déduplication, l'enregistrement des scores et détails, les routes API et la création facultative de candidatures.

### 3.4 Routes API

Fichiers :

- `backend/app/routers/offres.py` ;
- `backend/app/routers/matching.py` ;
- `backend/app/main.py`.

Les routeurs sont enregistrés sous `/api/v1`. Le collecteur transmet les offres normalisées
à `POST /api/v1/offres/collecte`. Le candidat lance ensuite `POST /api/v1/matching/lancer`
pour calculer et persister les scores associés à son profil.

## 4. Sauvegarde automatisée des offres

La fonction `sauvegarder_offres_collectees()` accepte à la fois :

- un objet Pydantic tel que `NormalizedOffer` ;
- un dictionnaire issu du collecteur ;
- une instance ORM `Offre`, c'est-à-dire un objet Python représentant une ligne déjà lue
  dans la table SQL `offres`.

La route d'ingestion accepte les deux formats JSON : les champs normalisés (`id_offre`,
`titre_poste`, `nom_entreprise`, `description_texte`, `url_source`) et les alias du fichier
collecté (`reference_externe`, `titre`, `entreprise`, `description`, `url`).

Elle accepte les deux conventions de nommage utilisées dans le projet :

| Élément | Format collecteur | Format base |
|---|---|---|
| Référence | `id_offre` ou `hash_dedup` | `reference_externe` |
| Titre | `titre_poste` | `titre` |
| Entreprise | `nom_entreprise` | `entreprise` |
| Description | `description_texte` | `description` |
| URL | `url_source` | `url` |

Une normalisation interne convertit les champs dans la structure SQL.

### 4.1 Validation des données obligatoires

Une offre est refusée si elle ne contient pas :

- une référence externe ;
- un titre ;
- une entreprise ;
- une URL.

Cette validation empêche d'enregistrer une annonce incomplète qui ne pourrait pas être identifiée ou consultée.

### 4.2 Normalisation des compétences

Les compétences sont séparées en :

- compétences exigées ;
- compétences souhaitées.

Elles sont enregistrées dans la colonne JSONB `competences_demandees`, sous la forme :

```json
{
  "exigees": ["Python", "FastAPI"],
  "souhaitees": ["Docker"]
}
```

Si le JSON de la source contient des listes dans plusieurs clés, les valeurs sont aplaties en listes de chaînes.

### 4.3 Déduplication

La contrainte PostgreSQL existante impose l'unicité de l'ensemble :

```text
(source, reference_externe)
```

Le code utilise une opération PostgreSQL `INSERT ... ON CONFLICT DO UPDATE`.

Ainsi, l'appel suivant ne crée pas de nouvelle offre :

```python
sauvegarder_offres_collectees(
    db,
    [offre_collectee, offre_collectee],
)
```

Si une offre existe déjà, ses champs sont actualisés. Si elle n'existe pas, elle est créée.

## 5. Stockage des scores de pertinence

La fonction `sauvegarder_matchings()` reçoit :

- le profil SQL concerné ;
- les objets `ResultatMatching` calculés par le moteur IA ;
- les offres précédemment enregistrées.

### 5.1 Liaison du résultat à l'offre

Le résultat contient `offre_id`, qui peut être :

- un entier correspondant à `Offre.id_offre` ;
- une chaîne correspondant à `Offre.reference_externe`.

Le service recherche la ligne SQL correspondante avant d'insérer le score.

### 5.2 Enregistrement SQL

Pour chaque paire profil-offre valide, le code insère ou met à jour :

- `id_profil` ;
- `id_offre` ;
- `score_matching` ;
- `explication_score` ;
- `details` au format JSONB.

L'opération utilise également `ON CONFLICT DO UPDATE` sur la contrainte :

```text
(id_profil, id_offre)
```

Le résultat est donc recalculé et actualisé, sans créer plusieurs scores pour le même profil et la même offre.

### 5.3 Contenu du champ JSONB `details`

Exemple :

```json
{
  "cosinus": 0.63,
  "competences_communes": ["Python"],
  "competences_manquantes": ["FastAPI"],
  "competences_souhaitees_communes": ["Docker"],
  "ville_correspond": true
}
```

Cette séparation permet de conserver les données détaillées nécessaires à l'explication, tout en laissant `score_matching` disponible directement pour les tris SQL et les filtres.

## 6. Stockage lié à Candidature

La tâche prévoit que les scores soient accessibles depuis la candidature. Le modèle existant réalise cette relation ainsi :

```text
Candidature.id_matching
        ->
MatchingResultat.id_matching
        ->
MatchingResultat.score_matching
```

La fonction `sauvegarder_candidatures()` :

1. reçoit les lignes `MatchingResultat` enregistrées ;
2. vérifie si une candidature existe déjà pour ce matching ;
3. crée une candidature seulement si elle est absente ;
4. applique le statut par défaut `POSTULEE`.

La contrainte SQL `uq_candidatures_id_matching` garantit qu'une candidature ne peut pas être dupliquée pour le même matching.

La création des candidatures reste facultative grâce au paramètre `creer_candidatures=False` du pipeline principal.

Cette distinction est importante :

- un matching automatique peut exister pour une offre recommandée ;
- une candidature doit être créée uniquement lorsqu'un utilisateur sélectionne ou postule à cette offre.

## 7. Pipeline complet

La fonction principale est :

```python
enregistrer_collecte_et_matchings(
    db,
    profil,
    offres,
    resultats,
    creer_candidatures=False,
)
```

Elle réalise l'ordre suivant :

1. sauvegarde ou met à jour les offres ;
2. associe chaque résultat à son offre ;
3. sauvegarde ou met à jour les matchings ;
4. crée éventuellement les candidatures ;
5. retourne les listes d'offres, de matchings et de candidatures.

Le résultat retourné est sous forme de dictionnaire :

```python
{
    "offres": offres_liste,
    "matchings": matchings,
    "candidatures": candidatures,
}
```

### 7.1 Déclenchement par l'API

Le parcours exposé par le backend est le suivant :

1. Le collecteur envoie un tableau JSON d'offres au format `NormalizedOffer` à
   `POST /api/v1/offres/collecte`, avec un jeton JWT valide.
2. L'API convertit chaque objet vers les colonnes du modèle `Offre`, déduplique avec
   `(source, reference_externe)`, puis valide la transaction avec `commit`.
3. Le candidat appelle `POST /api/v1/matching/lancer`, également avec son jeton JWT.
4. L'API retrouve son profil et les offres enregistrées, puis appelle
   `calculer_matching()`.
5. Les scores et leurs détails sont insérés ou actualisés dans `matching_resultats`.
   Une nouvelle exécution met à jour le score existant au lieu de créer un doublon.

Le dépôt ne contient pas encore le scraper lui-même : le service de collecte externe doit
appeler `POST /api/v1/offres/collecte` avec les offres normalisées.

## 8. Contraintes de cohérence SQL

La solution s'appuie sur les contraintes déjà présentes dans les modèles.

### Offres

- une source ne peut contenir qu'une seule fois une même référence externe ;
- `titre`, `entreprise`, `source`, `reference_externe` et `url` sont obligatoires.

### Matchings

- le score doit être compris entre 0 et 100 ;
- un même profil ne peut avoir qu'un résultat pour une même offre ;
- la suppression d'un profil ou d'une offre entraîne la suppression des matchings associés.

### Candidatures

- une candidature est liée à un matching existant ;
- un matching ne peut être lié qu'à une seule candidature ;
- les statuts autorisés sont `POSTULEE`, `ENTRETIEN`, `ACCEPTE` et `REFUS`.

## 9. Test réalisé

Les tests ajoutent ou simulent :

- un utilisateur ;
- un profil ;
- une offre collectée ;
- la même offre collectée deux fois ;
- un résultat de matching avec un score de 82 ;
- une création de candidature demandée.

Les assertions vérifiées sont :

- les deux occurrences de l'offre produisent une seule ligne SQL ;
- un seul matching est créé pour le profil et l'offre ;
- le score enregistré vaut 82 ;
- les compétences manquantes sont présentes dans le champ JSONB ;
- une candidature est créée.
- les routes de collecte et de matching renvoient un succès et le score est bien présent
  dans PostgreSQL.

Commande de validation exécutée dans le conteneur backend :

```bash
docker exec entretien_backend python -m pytest -q tests/test_database.py tests/test_model_consolidation.py
```

Résultat :

```text
18 tests réussis
```
