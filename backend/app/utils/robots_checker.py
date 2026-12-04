"""Vérificateur du protocole robots.txt — backend/app/utils/robots_checker.py.

Utilise uniquement la bibliothèque standard Python (``urllib.robotparser`` et
``urllib.request``) sans dépendance externe.

Comportement par statut HTTP lors de la récupération de ``/robots.txt`` :
- HTTP 200 : applique les directives publiées par le site (Allow / Disallow).
- HTTP 404 : autorise la collecte (protocole robots.txt).
- HTTP 401 / 403 : bloque la collecte.
- HTTP 429 : suspend temporairement les requêtes vers ce domaine.
- Timeout, erreur réseau ou HTTP 5xx : bloque temporairement la collecte.

Les fichiers ``robots.txt`` sont mis en cache en mémoire pendant 24 heures
(configurable via ``ROBOTS_CACHE_TTL_S``, défaut : 86400 s).
"""

from __future__ import annotations

import logging
import os
import threading
import time
import urllib.error
import urllib.request
import urllib.robotparser
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse

journal = logging.getLogger(__name__)

_USER_AGENT_DEFAUT = "EntretienGarantiBot/1.0"
_HOTES_TESTS_LOCAUX = {
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
    "example.com",
    "www.example.com",
    "exemple.ma",
    "www.exemple.ma",
}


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


def _est_hote_local_ou_test(host: str) -> bool:
    h = (host or "").lower().split(":")[0]
    if h in _HOTES_TESTS_LOCAUX:
        return True
    return h.endswith((".local", ".test", ".localhost", ".example"))


@dataclass
class _EntreeRobots:
    """Entrée en cache pour le robots.txt d'une origine (scheme://netloc)."""

    expire_a: float
    autorise_tout: bool = False
    bloque_tout: bool = False
    raison: str = ""
    parser: Optional[urllib.robotparser.RobotFileParser] = None


class RobotsChecker:
    """Vérifie automatiquement le respect de ``robots.txt`` avant tout scraping."""

    def __init__(
        self,
        user_agent: str = _USER_AGENT_DEFAUT,
        cache_ttl_s: Optional[float] = None,
        temporaire_ttl_s: float = 300.0,
        timeout_s: float = 5.0,
        enabled: Optional[bool] = None,
    ) -> None:
        self.user_agent = user_agent
        self.cache_ttl_s = (
            cache_ttl_s
            if cache_ttl_s is not None
            else _lire_float_env("ROBOTS_CACHE_TTL_S", 86400.0)
        )
        self.temporaire_ttl_s = max(1.0, temporaire_ttl_s)
        self.timeout_s = max(0.5, timeout_s)
        self.enabled = (
            enabled
            if enabled is not None
            else _lire_bool_env("ROBOTS_CHECK_ENABLED", True)
        )
        self._cache: dict[str, _EntreeRobots] = {}
        self._verrou = threading.Lock()

    @staticmethod
    def _origine(url: str) -> tuple[str, str]:
        """Retourne ``(origine, hostname)`` pour une URL donnée."""
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return "", ""
        return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}", (parsed.hostname or "").lower()

    def _lire_entree_valide(self, origine: str) -> Optional[_EntreeRobots]:
        maintenant = time.monotonic()
        with self._verrou:
            entree = self._cache.get(origine)
            if entree is None:
                return None
            if maintenant >= entree.expire_a:
                del self._cache[origine]
                return None
            return entree

    def _stocker_entree(self, origine: str, entree: _EntreeRobots) -> None:
        with self._verrou:
            self._cache[origine] = entree

    def _telecharger_et_parser(self, origine: str) -> _EntreeRobots:
        robots_url = f"{origine}/robots.txt"
        maintenant = time.monotonic()
        req = urllib.request.Request(
            robots_url,
            headers={"User-Agent": self.user_agent},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                statut = getattr(resp, "status", None) or resp.getcode() or 200
                contenu = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as err:
            statut = err.code
            if statut == 404:
                journal.info(
                    "[robots.txt] HTTP 404 sur %s — collecte autorisée selon le protocole.",
                    robots_url,
                )
                return _EntreeRobots(
                    expire_a=maintenant + self.cache_ttl_s,
                    autorise_tout=True,
                    raison="http_404",
                )
            if statut in (401, 403):
                journal.warning(
                    "[robots.txt] HTTP %d sur %s — collecte bloquée.",
                    statut,
                    robots_url,
                )
                return _EntreeRobots(
                    expire_a=maintenant + self.cache_ttl_s,
                    bloque_tout=True,
                    raison=f"http_{statut}",
                )
            if statut == 429:
                retry_after = self._lire_retry_after(err.headers)
                delai = retry_after if retry_after is not None else self.temporaire_ttl_s
                journal.warning(
                    "[robots.txt] HTTP 429 sur %s — requêtes suspendues temporairement (%ds).",
                    robots_url,
                    int(delai),
                )
                return _EntreeRobots(
                    expire_a=maintenant + delai,
                    bloque_tout=True,
                    raison="http_429",
                )
            if 500 <= statut < 600:
                journal.warning(
                    "[robots.txt] HTTP %d sur %s — collecte bloquée temporairement (%ds).",
                    statut,
                    robots_url,
                    int(self.temporaire_ttl_s),
                )
                return _EntreeRobots(
                    expire_a=maintenant + self.temporaire_ttl_s,
                    bloque_tout=True,
                    raison=f"http_{statut}",
                )
            journal.warning(
                "[robots.txt] Statut HTTP inattendu %d sur %s — collecte bloquée temporairement.",
                statut,
                robots_url,
            )
            return _EntreeRobots(
                expire_a=maintenant + self.temporaire_ttl_s,
                bloque_tout=True,
                raison=f"http_{statut}",
            )
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            journal.warning(
                "[robots.txt] Erreur réseau/timeout sur %s (%s) — collecte bloquée temporairement (%ds).",
                robots_url,
                type(err).__name__,
                int(self.temporaire_ttl_s),
            )
            return _EntreeRobots(
                expire_a=maintenant + self.temporaire_ttl_s,
                bloque_tout=True,
                raison=f"network_{type(err).__name__}",
            )
        except Exception as err:  # pragma: no cover - garde défensive
            journal.warning(
                "[robots.txt] Erreur imprévue sur %s (%s) — collecte bloquée temporairement.",
                robots_url,
                err,
            )
            return _EntreeRobots(
                expire_a=maintenant + self.temporaire_ttl_s,
                bloque_tout=True,
                raison="unexpected_error",
            )

        parser = urllib.robotparser.RobotFileParser()
        parser.set_url(robots_url)
        parser.parse(contenu.splitlines())
        journal.debug("[robots.txt] Fichier chargé et mis en cache pour %s (statut=%s).", origine, statut)
        return _EntreeRobots(
            expire_a=maintenant + self.cache_ttl_s,
            parser=parser,
            raison="ok",
        )

    @staticmethod
    def _lire_retry_after(headers: object) -> Optional[float]:
        if headers is None:
            return None
        getter = getattr(headers, "get", None)
        if not callable(getter):
            return None
        brut = getter("Retry-After")
        if not brut:
            return None
        try:
            return max(1.0, float(str(brut).strip()))
        except ValueError:
            return None

    def is_allowed(self, url: str, user_agent: Optional[str] = None) -> bool:
        """Retourne ``True`` si l'URL peut être scrapée selon ``robots.txt``."""
        if not url or not isinstance(url, str):
            return False

        origine, hostname = self._origine(url)
        if not origine:
            journal.warning("[robots.txt] URL invalide ignorée : %r", url)
            return False

        if not self.enabled:
            if _est_hote_local_ou_test(hostname):
                journal.debug(
                    "[robots.txt] Vérification désactivée pour hôte local/test : %s",
                    url,
                )
                return True
            journal.warning(
                "[robots.txt] ROBOTS_CHECK_ENABLED=false ignoré pour la plateforme réelle %s.",
                hostname,
            )

        entree = self._lire_entree_valide(origine)
        if entree is None:
            entree = self._telecharger_et_parser(origine)
            self._stocker_entree(origine, entree)

        if entree.bloque_tout:
            journal.info(
                "[robots.txt] URL bloquée (%s) : %s",
                entree.raison,
                url,
            )
            return False
        if entree.autorise_tout or entree.parser is None:
            return True

        ua = user_agent or self.user_agent
        autorise = entree.parser.can_fetch(ua, url)
        if not autorise:
            journal.info(
                "[robots.txt] Collecte interdite par robots.txt pour %s (ua=%s).",
                url,
                ua,
            )
        return autorise

    def suspendre_temporairement(
        self,
        url: str,
        delai_s: Optional[float] = None,
        raison: str = "http_429",
    ) -> None:
        """Suspend temporairement les requêtes vers le domaine d'une URL (ex. HTTP 429)."""
        origine, _ = self._origine(url)
        if not origine:
            return
        delai = self.temporaire_ttl_s if delai_s is None else max(1.0, delai_s)
        self._stocker_entree(
            origine,
            _EntreeRobots(
                expire_a=time.monotonic() + delai,
                bloque_tout=True,
                raison=raison,
            ),
        )
        journal.warning(
            "[robots.txt] Domaine suspendu temporairement (%s, %ds) : %s",
            raison,
            int(delai),
            origine,
        )

    def vider_cache(self) -> None:
        """Vide le cache interne des fichiers ``robots.txt``."""
        with self._verrou:
            self._cache.clear()
