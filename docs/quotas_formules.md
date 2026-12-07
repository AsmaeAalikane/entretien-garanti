# Quotas des formules

Sert à : expliquer comment le backend limite les actions selon la formule. Pour : E1, E2, E3, E4, E5, E6. Version 1.0, 2026-12-03. Code : `backend/app/services/quotas.py`, `backend/app/routers/abonnement.py`, `backend/app/schemas/abonnement.py`. Tests : `backend/tests/test_quotas.py` (PostgreSQL).

## Les 3 formules (valeurs de `init_db.py`)

| Formule | Offres consultées / mois | Lettres de motivation / mois | Matching |
|---|---|---|---|
| GRATUITE | 10 | 2 | oui |
| STANDARD | 50 | 20 | oui |
| PREMIUM | illimité | illimité | oui |

En base, `-1` veut dire illimité ; dans l'API, c'est `null`. La période est le mois du calendrier : le compteur repart à zéro le 1er du mois suivant (un nouveau compteur est créé, rien n'est effacé).

## Fonctionnement : vérifier avant, compter après

1. **Avant l'action** : la dépendance `verifier_quota("lettres")` (ou `"offres"`) regarde le compteur du mois, sans rien compter. Limite atteinte : erreur 403.
2. **Après la réussite** : l'endpoint appelle `enregistrer_usage(db, utilisateur, "lettres")`, puis `db.commit()`. Le +1 est atomique (`plan_manager`) : deux demandes en même temps ne dépassent pas la limite.
3. **Si l'action échoue** (erreur du LLM, par exemple) : `enregistrer_usage` n'est pas appelé, donc le quota n'est pas consommé.

## Format de l'erreur 403

```json
{"detail": {"code": "QUOTA_DEPASSE", "action": "lettres", "formule": "GRATUITE",
  "message": "Limite atteinte : votre formule GRATUITE permet 2 lettres par mois. Le compteur repart à zéro le 01/01/2027.",
  "limite": 2, "utilise": 2, "restant": 0, "renouvellement": "2027-01-01"}}
```

`limite` et `restant` valent `null` pour une formule illimitée. Fonction absente de la formule : `{"code": "FONCTIONNALITE_NON_INCLUSE", "action": "matching", "formule": "...", "message": "..."}` (dépendance `verifier_matching_autorise`). E2 peut afficher `message` tel quel, et `restant` / `renouvellement` dans l'interface.

## Exemple pour E4 (génération de lettre)

```python
from app.services.quotas import enregistrer_usage, verifier_quota

@router.post("/candidatures/{id_candidature}/documents")
def generer_documents(
    id_candidature: int,
    db: Session = Depends(get_db),
    utilisateur: Utilisateur = Depends(verifier_quota("lettres")),
):
    lettre = generer_lettre(db, utilisateur, id_candidature)
    enregistrer_usage(db, utilisateur, "lettres")
    db.commit()
    return lettre
```

Même principe pour la future consultation du détail d'une offre (`verifier_quota("offres")`). La liste `GET /matching/recommandations` n'est pas comptée : elle est déjà plafonnée par `limite_offres` (travail d'E3).

## Endpoints d'abonnement (préfixe `/api/v1`, jeton obligatoire)

| Méthode | Route | Réponse |
|---|---|---|
| GET | `/formules` | Formules actives et leurs limites |
| GET | `/abonnement` | Formule actuelle, utilisation des offres et des lettres (limite, utilisé, restant), date de renouvellement |
| PUT | `/abonnement` | Corps `{"id_formule": 2}` ; 404 si inconnue, 400 si inactive ; les compteurs du mois sont gardés |

## Propositions (non appliquées, fichiers d'autres membres)

- `routers/matching.py` : remplacer l'appel à `verifier_fonctionnalite` par `Depends(verifier_matching_autorise)`, pour que `POST /matching/lancer` renvoie le même format d'erreur 403.
- `api_design.md` : la ligne « vérifie quota » de `POST /candidatures` ne correspond plus à la décision ci-dessous.

## Limites (honnêtes)

- Pas de paiement : n'importe quel utilisateur connecté peut passer en PREMIUM avec `PUT /abonnement`.
- Les valeurs des limites sont à valider avec l'encadrant (commentaire de `init_db.py`).
- Pas de quota de candidatures : on ne peut pas postuler sans consulter l'offre ni générer de lettre, donc les candidatures sont déjà limitées par ces deux quotas, sans nouvelle colonne.
- Le mois est celui du serveur (`date.today()`, sans fuseau horaire).
- Un passage à une formule plus petite garde les compteurs : si l'utilisation dépasse la nouvelle limite, `restant` vaut 0 jusqu'au mois suivant.
