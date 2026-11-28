# Matching CV / offres (rôle E4)

Sert à : expliquer comment le score de compatibilité est calculé. Pour : E1 (appel), E2 (affichage), E3 (stockage), E5, E6. Version 1.3 (offres du collecteur, CV stocké), 2026-11-28. Code : `backend/app/services/matching.py`, résultat : `backend/app/schemas/matching.py`.

## Comment ça marche

1. Le profil devient un texte : titre, compétences, postes et technologies, formations, langues. Jamais le nom, l'e-mail, le téléphone ni l'adresse. Un CV stocké (`ParsedCVSchema`, ligne `Profil` ou son dictionnaire) est lu par son `profil`, ou par son texte nettoyé s'il est en `ECHEC`. Un texte brut est aussi accepté ; dans ce cas, le nom, les e-mails, liens et téléphones sont retirés (`pseudonymisation.py`).
2. L'offre devient un texte : titre, description, compétences exigées et souhaitées. Deux formats sont lus (voir la dernière section).
3. Un modèle d'embedding transforme chaque texte en vecteur. Le **cosinus** entre le vecteur du profil et celui de l'offre mesure leur proximité. Aucun modèle de langage n'est utilisé.
4. Règle du score : cosinus ≤ 0,15 → 0 ; cosinus ≥ 0,75 → 100 ; linéaire entre les deux, arrondi à l'entier. Les bornes viennent des mesures ci-dessous.
5. Les compétences communes, manquantes et souhaitées sont calculées **par le code**. La comparaison ignore les majuscules, les accents, la ponctuation et les espaces, et gère quelques variantes (« sklearn » = « Scikit-learn », « Apache Airflow » = « Airflow »). Si l'offre ne liste aucune compétence exigée, on cherche les compétences du profil dans sa description.
6. L'explication suit un gabarit fixe et ne cite que ces faits calculés (score, compétences, ville de l'offre).
7. Le modèle est chargé au premier appel, une seule fois. Les vecteurs restent en mémoire, avec l'empreinte du texte comme clé (5 000 au plus).

## Modèle retenu : `paraphrase-multilingual-MiniLM-L12-v2`

Mesuré sur ce PC (processeur seul, une mesure par cas), 8 offres fictives et les CV de test :

| | MiniLM-L12-v2 (retenu) | multilingual-e5-small |
|---|---|---|
| Taille sur disque | 458 Mo | 470 Mo |
| Import + chargement (premier lancement) | 10,2 s + 3,4 s | 8,9 s + 3,9 s |
| Temps par texte | 70 ms | 77 ms |
| Paires (offre data, offre éloignée) bien classées | 53/54 | 52/54 |
| Écart FR → EN (data − hors data) | +0,21 à +0,31 | −0,01 à +0,04 |

Pourquoi : taille et vitesse proches, mais MiniLM sépare nettement les domaines, alors que e5 tasse tous les cosinus entre 0,78 et 0,89. Il rapproche aussi un profil français d'une offre anglaise du même domaine, ce que e5 fait mal. Avec MiniLM, un seuil simple suffit. Durées avec `verifier_matching.py` (modèle déjà téléchargé) : chargement 4,2 s ; 1 profil + 20 offres 1,6 s (cache vide), 0,01 s (déjà en cache). Téléchargement : 216 Mo de paquets (dont PyTorch CPU 118 Mo), 930 Mo une fois installés, plus 458 Mo pour le modèle.

## Limites (honnêtes)

- Le score mesure la proximité des textes, pas l'adéquation réelle : « Machine Learning Engineer » obtient 75/100 pour cv1 avec seulement 2 compétences exigées sur 5. Il faut lire les compétences manquantes à côté du score.
- Exception mesurée : pour cv2 en texte brut (deux colonnes, données personnelles), l'offre RH (0,276) passe devant l'offre ML (0,226). Un `ProfilCV` propre donne de meilleurs résultats qu'un texte brut.
- Les bornes 0,15 / 0,75 viennent de 8 offres et 7 profils fictifs : à recalibrer sur de vraies offres.
- Variantes de compétences : table courte (`ALIAS`), aucun synonyme entre langues au-delà de quelques cas (« apprentissage automatique » = « Machine Learning »). Une compétence d'une lettre (« R ») peut être trouvée à tort.
- Ville : `NormalizedOffer.ville` vaut « Casablanca » par défaut ; une ville par défaut n'est pas distinguée d'une vraie ville. « Tanger » et « Tangier » sont des villes différentes pour le code.
- Le cache est perdu au redémarrage et n'est pas partagé entre processus. Format de la base : la table `offres` n'a qu'une liste (`competences_demandees`), traitée comme compétences exigées ; si c'est un objet JSON, toutes ses listes sont fusionnées.

## Comment E1 l'appelle

```python
from app.services.matching import MatchingIndisponible, calculer_matching

resultats = calculer_matching(profil, offres)   # profil : ProfilCV ou texte ; offres : NormalizedOffer ou lignes de la table offres
lignes = [{**r.model_dump(), "cv_id": cv_id} for r in resultats]   # cv_id ajouté par E1
```

`MatchingIndisponible` est levée si `sentence-transformers` n'est pas installé : le reste du backend fonctionne. À lancer en tâche de fond : le premier appel charge le modèle (environ 4 s).

## Schéma d'offre utilisé

Une offre peut être un objet ou un dictionnaire (sortie du collecteur E5), avec l'un des deux jeux de noms (`CHAMPS_OFFRE` dans `matching.py`) ; aucun schéma n'est modifié :

| Donnée | `NormalizedOffer` (E5) | Table `offres` (base) |
|---|---|---|
| Titre | `titre_poste` | `titre` |
| Description | `description_texte` | `description` |
| Compétences exigées | `competences_exigees` | `competences_demandees` |
| Compétences souhaitées | `competences_souhaitees` | (absent) |

`ville` et `mode_travail` ont le même nom (« teletravail » et « Remote » valent « à distance »). `offre_id` = `id_offre` recopié tel quel (texte ou entier), sinon `reference_externe` (offres du collecteur). L'import de `offer_schema.py` ne charge pas le parseur. Vérifications : `python docs/ia/benchmark/verifier_matching.py` (44 vérifications ; 19 seulement si `sentence-transformers` est absent).
