# Cache API en mémoire — `AgentCollecte`

Documentation technique du système de cache API implémenté dans [`backend/app/utils/api_cache.py`](../backend/app/utils/api_cache.py) et intégré à [`AgentCollecte`](../backend/app/services/collecteur_offres.py).

---

## 1. Objectif et architecture

Le cache API réduit les requêtes HTTP externes redondantes lors de la collecte des offres d'emploi (appels `requests` et navigations `Camoufox`), tout en préservant :

- le système de fallback JSON existant (`data/cache_offres_live.json` et `data/offres_demo.json`) ;
- les protections HTTP existantes (`403`, `429` avec `Retry-After` et interdiction de contournement par fallback, `5xx`, détection anti-bot `detect_block`).

```text
Appel externe (requests / Camoufox)
  ├── 1. Vérifier suspension HTTP 429 du domaine
  ├── 2. Construire clé normalisée (URL + params + hash session_id)
  ├── 3. Consulter ApiCache.get(cle)
  │      ├── CACHE HIT     → retourne la réponse sans appel réseau
  │      ├── CACHE EXPIRED → supprime l'entrée et poursuit
  │      └── CACHE MISS    → poursuit vers la requête réseau
  └── 4. Si réponse valide (HTTP 200, non vide, non bloquée, non walled)
         → ApiCache.set(cle, valeur)
```

---

## 2. Fonctionnement détaillé

- **Stockage et concurrence :** dictionnaire Python protégé par `threading.Lock` et horodatage monotone `time.monotonic()`.
- **TTL configurable :** durée de vie par défaut de **3600 secondes** (1 heure), configurable via `API_CACHE_TTL_S`.
- **Taille maximale et éviction FIFO :** plafond par défaut de **1000 entrées** (`API_CACHE_MAX_SIZE`). À chaque insertion, les entrées expirées sont purgées ; si la limite est toujours atteinte, l'entrée insérée le plus anciennement est évincée.
- **Normalisation des clés (`construire_cle_cache`) :** l'URL (schéma/hôte en minuscules) et la somme des paramètres (`query` + `params` triés) produisent une clé déterministe indépendante de l'ordre des paramètres.
- **Isolation et hachage des sessions authentifiées :** lorsqu'un `session_id` est fourni (ex. cookies LinkedIn ou Emploi.ma), la clé inclut un préfixe `auth:<sha256[:16]>:` (sinon `pub:`). Les réponses authentifiées ne sont jamais partagées entre utilisateurs, et l'identifiant brut n'apparaît jamais dans les logs.
- **Non-mise en cache des réponses invalides (`est_valeur_cacheable` + `detect_block`) :**
  - `None`, chaînes ou octets vides ;
  - codes HTTP `!= 200` (`403`, `429`, `5xx`, etc.) ;
  - pages bloquées (`blocked` non nul ou challenge détecté par `detect_block` même en HTTP 200) ;
  - sessions `walled=True`.
- **Logs :** événements explicites `CACHE HIT`, `CACHE MISS` et `CACHE EXPIRED` sur le logger `app.utils.api_cache`.

---

## 3. Intégration dans `collecteur_offres.py`

- **`_requete_securisee` (`requests`) :** vérifie la suspension HTTP 429, consulte `self.api_cache.get(cle)`, contrôle les redirections (`allow_redirects=False`), et stocke uniquement les réponses HTTP 200 non vides et non bloquées.
- **`_fetch_pages_avec_cache` (`Camoufox` / `fetch_pages`) :** utilisé pour les pages de détail Emploi.ma (`_enrichir_emploi_details`) et LinkedIn Guest (`_scraper_linkedin_guest`), ne charge que les URLs absentes du cache et ignore les réponses HTTP 429 ou bloquées.
- **`_html_rekrute`, `_rechercher_emploi_ma`, `_scraper_emploi_ma`, `_scraper_linkedin_session` :** réutilisent le cache API (avec `session_id` pour les sessions authentifiées) tout en respectant les suspensions HTTP 429.

---

## 4. Configuration via variables d'environnement

Définies dans [`backend/app/core/config.py`](../backend/app/core/config.py) et [`.env.example`](../.env.example) :

```env
API_CACHE_ENABLED=true
API_CACHE_TTL_S=3600
API_CACHE_MAX_SIZE=1000
```

- Pour **désactiver** le cache sans modifier le code : `API_CACHE_ENABLED=false`.
- Pour **modifier le TTL** (ex. 30 minutes) : `API_CACHE_TTL_S=1800`.
- Pour **modifier la taille maximale** : `API_CACHE_MAX_SIZE=500`.

---

## 5. Invalidation et nettoyage par code

```python
from app.services.collecteur_offres import AgentCollecte
from app.utils.api_cache import construire_cle_cache

agent = AgentCollecte()

# Invalider une requête précise
cle = construire_cle_cache("https://www.rekrute.com/offres.html", {"keyword": "Data"})
agent.api_cache.invalider(cle)

# Purger les entrées expirées
nb_supprimes = agent.api_cache.nettoyer_expires()

# Vider intégralement le cache
agent.api_cache.vider()
```

---

## 6. Exécution des tests (réponses simulées, sans réseau)

**Localement (Python 3.13) :**
```powershell
$env:PYTHONPATH="backend"
backend\.venv\Scripts\python.exe -m pytest backend/tests/test_api_cache.py backend/tests/test_collecteur_offres.py -v
```

**Dans Docker (Python 3.11) :**
```powershell
docker exec entretien_backend pytest tests/test_api_cache.py tests/test_collecteur_offres.py -v
```

---

## 7. Limites connues

- Le cache est **en mémoire par processus Python** : il n'est pas persisté sur disque et n'est pas partagé entre plusieurs workers Uvicorn ou après un redémarrage du serveur.
