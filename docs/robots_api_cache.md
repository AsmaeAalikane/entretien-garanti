# Vérification `robots.txt` et Cache API — Agent de collecte

Documentation technique des deux modules ajoutés dans `backend/app/utils/` et intégrés à [`AgentCollecte`](../backend/app/services/collecteur_offres.py) :

- [`backend/app/utils/robots_checker.py`](../backend/app/utils/robots_checker.py) — `RobotsChecker`
- [`backend/app/utils/api_cache.py`](../backend/app/utils/api_cache.py) — `ApiCache`, `construire_cle_cache`, `est_valeur_cacheable`

---

## 1. Analyse réelle des `robots.txt` des plateformes

Vérification réalisée avec `urllib.robotparser.RobotFileParser` sur les fichiers publiés par les 3 plateformes :

| Plateforme | URL `robots.txt` | Compatibilité `urllib.robotparser` | Résultat pour `*` / `EntretienGarantiBot` |
|---|---|---|---|
| **Rekrute.com** | `https://www.rekrute.com/robots.txt` | ✅ Totale | ✅ Autorisé (`/`, `/offres.html`, `/offre-*.html`) |
| **Emploi.ma** | `https://www.emploi.ma/robots.txt` | ✅ Totale (ignore `Content-Signal:` sans erreur) | ✅ Autorisé (`/`, `/recherche-jobs-maroc`) |
| **LinkedIn** | `https://www.linkedin.com/robots.txt` | ✅ Totale (`User-agent: *` → `Disallow: /`) | ❌ **Interdit** (`/jobs/search/`, `/jobs-guest/...`, `/jobs/view/...`) |

### Règles appliquées par `RobotsChecker`

| Situation lors du chargement de `/robots.txt` | Comportement | Durée de mise en cache |
|---|---|---|
| **HTTP 200** | Applique les directives `Allow` / `Disallow` du site | `ROBOTS_CACHE_TTL_S` (24h) |
| **HTTP 404** | Autorise la collecte (protocole `robots.txt`) | `ROBOTS_CACHE_TTL_S` (24h) |
| **HTTP 401 / 403** | Bloque la collecte | `ROBOTS_CACHE_TTL_S` (24h) |
| **HTTP 429** | Suspend temporairement les requêtes vers ce domaine | `Retry-After` ou 300 s |
| **Timeout / Erreur réseau / HTTP 5xx** | Bloque temporairement la collecte | 300 s |

---

## 2. Configuration centralisée

Les variables sont définies dans [`backend/app/core/config.py`](../backend/app/core/config.py) et documentées dans [`.env.example`](../.env.example) (lues également depuis `os.environ` pour l'exécution autonome de `collecteur_offres.py`) :

```env
ROBOTS_CHECK_ENABLED=true
ROBOTS_CACHE_TTL_S=86400

API_CACHE_ENABLED=true
API_CACHE_TTL_S=3600
API_CACHE_MAX_SIZE=1000
```

### Activer / désactiver le cache API (sans modifier le code)

```env
# Désactiver le cache API
API_CACHE_ENABLED=false

# Réactiver le cache API (défaut)
API_CACHE_ENABLED=true
```

### Modifier les durées d'expiration et la taille maximale

```env
# Cache des fichiers robots.txt : 12 heures (en secondes)
ROBOTS_CACHE_TTL_S=43200

# Cache des réponses API : 30 minutes (en secondes)
API_CACHE_TTL_S=1800

# Nombre maximal d'entrées en mémoire
API_CACHE_MAX_SIZE=500
```

### Tester avec ou sans vérificateur `robots.txt` en environnement local simulé

`ROBOTS_CHECK_ENABLED=false` est **strictement réservé aux hôtes locaux/simulés** (`localhost`, `127.0.0.1`, `::1`, `*.local`, `*.test`, `example.com`, `exemple.ma`).  
Même si `ROBOTS_CHECK_ENABLED=false` est présent dans `.env`, toute URL d'une plateforme réelle (`rekrute.com`, `emploi.ma`, `linkedin.com`) reste soumise à la vérification `robots.txt`.

Pour les tests unitaires avec réponses simulées :

```powershell
$env:PYTHONPATH="backend"
backend\.venv\Scripts\python.exe -m pytest backend/tests/test_robots_checker.py backend/tests/test_api_cache.py backend/tests/test_collecteur_offres.py -v
```

---

## 3. Vider ou invalider le cache par code

```python
from app.services.collecteur_offres import AgentCollecte
from app.utils.api_cache import construire_cle_cache

agent = AgentCollecte()

# Vider tout le cache API
agent.api_cache.vider()

# Invalider une requête précise
cle = construire_cle_cache("https://www.rekrute.com/offres.html", {"keyword": "Data"})
agent.api_cache.invalider(cle)

# Purger uniquement les entrées expirées
nb_supprimes = agent.api_cache.nettoyer_expires()

# Vider le cache des fichiers robots.txt
agent.robots_checker.vider_cache()
```

---

## 4. Modifications apportées aux fichiers existants

L'intégration a été volontairement isolée pour préserver le travail des autres membres de l'équipe :

1. [`backend/app/utils/__init__.py`](../backend/app/utils/__init__.py) : export de `ApiCache`, `RobotsChecker`, `construire_cle_cache`, `est_valeur_cacheable`.
2. [`backend/app/core/config.py`](../backend/app/core/config.py#L13-L18) : ajout des 5 champs de configuration (`ROBOTS_CHECK_ENABLED`, `ROBOTS_CACHE_TTL_S`, `API_CACHE_ENABLED`, `API_CACHE_TTL_S`, `API_CACHE_MAX_SIZE`).
3. [`.env.example`](../.env.example#L20-L25) : ajout des 5 variables d'exemple.
4. [`backend/app/services/collecteur_offres.py`](../backend/app/services/collecteur_offres.py) :
   - Import de `urljoin`, `ApiCache`, `RobotsChecker`, `construire_cle_cache`.
   - Instanciation de `self.robots_checker` et `self.api_cache` dans `AgentCollecte.__init__`.
   - Ajout de `_url_autorisee`, `_filtrer_urls_autorisees`, `_fetch_pages_avec_cache` et `_url_avec_params`.
   - Intégration dans `_requete_securisee` (vérification `robots.txt` sur l'URL complète avec paramètres **avant** lecture du cache, vérification avant chaque redirection `301/302/303/307/308`, non-mise en cache des pages HTTP 200 de blocage, suspension du domaine sur HTTP 429).
   - Intégration dans `_html_rekrute`, `_enrichir_emploi_details`, `_rechercher_emploi_ma`, `_scraper_emploi_ma` (`charger`), `_scraper_linkedin_guest`, `_scraper_linkedin_session` (isolation par `session_id` + transmission de `url_autorisee` à Camoufox).
5. [`backend/app/services/camoufox_client.py`](../backend/app/services/camoufox_client.py) :
   - Ajout du paramètre optionnel `url_autorisee` et du filtre Playwright `_installer_filtre_navigation` dans `_with_page` pour bloquer toute navigation ou redirection interdite **avant** l'envoi de la requête réseau.

---

## 5. Retirer proprement ces fonctionnalités si nécessaire

1. Supprimer les 4 fichiers créés :
   - `backend/app/utils/robots_checker.py`
   - `backend/app/utils/api_cache.py`
   - `backend/tests/test_robots_checker.py`
   - `backend/tests/test_api_cache.py`
2. Vider `backend/app/utils/__init__.py`.
3. Retirer les 5 variables ajoutées dans `backend/app/core/config.py` et `.env.example`.
4. Dans `backend/app/services/collecteur_offres.py`, retirer l'import `utils`, les attributs/helpers ajoutés dans `AgentCollecte` et remettre les appels directs `self.session.get(..., timeout=TIMEOUT_HTTP_S)` et `fetch_pages(...)`.
