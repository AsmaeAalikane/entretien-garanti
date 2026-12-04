"""Cache API en mémoire avec TTL configurable — backend/app/utils/api_cache.py.

Utilise uniquement la bibliothèque standard Python (``time.monotonic``,
``threading.Lock``, ``hashlib``, ``urllib.parse``) sans dépendance externe.

Variables d'environnement :
    API_CACHE_ENABLED   : ``true`` (défaut) ou ``false`` pour désactiver le cache
    API_CACHE_TTL_S     : durée de vie par défaut en secondes (défaut : 3600)
    API_CACHE_MAX_SIZE  : nombre maximal d'entrées en mémoire (défaut : 1000)
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
from collections.abc import Mapping
from typing import Any, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

journal = logging.getLogger(__name__)


def _lire_bool_env(nom: str, defaut: bool) -> bool:
    val = os.environ.get(nom)
    if val is None or not val.strip():
        return defaut
    return val.strip().lower() in ("1", "true", "oui", "yes", "on")


def _lire_float_env(nom: str, defaut: float) -> float:
    val = os.environ.get(nom)
    if val is None or not val.strip():
        return defaut
    try:
        return float(val.strip())
    except ValueError:
        return defaut


def _lire_int_env(nom: str, defaut: int) -> int:
    val = os.environ.get(nom)
    if val is None or not val.strip():
        return defaut
    try:
        return int(val.strip())
    except ValueError:
        return defaut


def construire_cle_cache(
    url: str,
    params: Optional[Mapping[str, Any]] = None,
    session_id: Optional[str] = None,
) -> str:
    """Construit une clé de cache déterministe à partir de l'URL, des paramètres
    et d'un éventuel identifiant de session authentifiée (isolé par hash).
    """
    parsed = urlparse(url.strip())
    paires_query = parse_qsl(parsed.query, keep_blank_values=True)
    if params:
        for k, v in params.items():
            if v is not None:
                paires_query.append((str(k), str(v)))
    paires_query.sort()
    query_normalisee = urlencode(paires_query)
    url_normalisee = urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        parsed.path,
        parsed.params,
        query_normalisee,
        "",
    ))
    if session_id:
        empreinte_session = hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:16]
        return f"auth:{empreinte_session}:{url_normalisee}"
    return f"pub:{url_normalisee}"


def est_valeur_cacheable(valeur: Any) -> bool:
    """Vérifie qu'une réponse est valide avant mise en cache."""
    if valeur is None:
        return False
    if isinstance(valeur, (str, bytes)) and not valeur.strip():
        return False
    if isinstance(valeur, Mapping):
        statut = valeur.get("status")
        if statut is not None and statut != 200:
            return False
        if valeur.get("blocked") or valeur.get("walled"):
            return False
        html = valeur.get("html")
        if isinstance(html, str) and not html.strip():
            return False
    return True


class ApiCache:
    """Cache en mémoire thread-safe avec expiration TTL et taille maximale."""

    def __init__(
        self,
        ttl_s: Optional[float] = None,
        max_size: Optional[int] = None,
        enabled: Optional[bool] = None,
    ) -> None:
        self.ttl_s = (
            max(0.0, ttl_s)
            if ttl_s is not None
            else max(0.0, _lire_float_env("API_CACHE_TTL_S", 3600.0))
        )
        self.max_size = (
            max(1, max_size)
            if max_size is not None
            else max(1, _lire_int_env("API_CACHE_MAX_SIZE", 1000))
        )
        self.enabled = (
            enabled
            if enabled is not None
            else _lire_bool_env("API_CACHE_ENABLED", True)
        )
        self._store: dict[str, tuple[Any, float]] = {}
        self._verrou = threading.Lock()

    def _purger_expires_sans_verrou(self, maintenant: float) -> int:
        cles_expirees = [
            cle for cle, (_, expire_a) in self._store.items() if maintenant >= expire_a
        ]
        for cle in cles_expirees:
            del self._store[cle]
        return len(cles_expirees)

    def get(self, cle: str) -> Any | None:
        """Retourne la valeur en cache si présente et non expirée, sinon ``None``."""
        if not self.enabled:
            return None

        maintenant = time.monotonic()
        with self._verrou:
            entree = self._store.get(cle)
            if entree is None:
                journal.info("CACHE MISS | %s", cle)
                return None

            valeur, expire_a = entree
            if maintenant >= expire_a:
                del self._store[cle]
                journal.info("CACHE EXPIRED | %s", cle)
                return None

        journal.info("CACHE HIT | %s", cle)
        return valeur

    def set(self, cle: str, valeur: Any, ttl_s: Optional[float] = None) -> bool:
        """Stocke une réponse valide dans le cache. Retourne ``True`` si stockée."""
        if not self.enabled:
            return False

        if not est_valeur_cacheable(valeur):
            journal.debug("CACHE SKIP (réponse invalide ou vide) | %s", cle)
            return False

        duree = self.ttl_s if ttl_s is None else ttl_s
        if duree <= 0:
            return False

        maintenant = time.monotonic()
        expire_a = maintenant + duree

        with self._verrou:
            self._purger_expires_sans_verrou(maintenant)
            if cle not in self._store and len(self._store) >= self.max_size:
                # Éviction FIFO (insertion la plus ancienne)
                plus_ancienne = next(iter(self._store))
                del self._store[plus_ancienne]
                journal.debug("CACHE EVICT (taille max=%d) | %s", self.max_size, plus_ancienne)
            self._store[cle] = (valeur, expire_a)
        return True

    def invalider(self, cle: str) -> bool:
        """Supprime une entrée du cache. Retourne ``True`` si elle existait."""
        with self._verrou:
            return self._store.pop(cle, None) is not None

    def vider(self) -> None:
        """Vide intégralement le cache."""
        with self._verrou:
            self._store.clear()

    def nettoyer_expires(self) -> int:
        """Supprime les entrées expirées et retourne le nombre d'entrées supprimées."""
        maintenant = time.monotonic()
        with self._verrou:
            return self._purger_expires_sans_verrou(maintenant)

    def taille(self) -> int:
        """Retourne le nombre d'entrées valides actuellement en cache."""
        maintenant = time.monotonic()
        with self._verrou:
            self._purger_expires_sans_verrou(maintenant)
            return len(self._store)
