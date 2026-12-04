"""Tests unitaires et d'intégration du vérificateur robots.txt — AUCUN accès réseau."""

from __future__ import annotations

import io
import urllib.error
import urllib.request
from types import SimpleNamespace

from app.services.collecteur_offres import AgentCollecte
from app.utils.robots_checker import RobotsChecker


class _FakeResp:
    def __init__(self, body: str, status: int = 200) -> None:
        self._body = body.encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._body

    def getcode(self) -> int:
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_url_autorisee_et_interdite(monkeypatch):
    robots_txt = (
        "User-agent: *\n"
        "Allow: /offres.html\n"
        "Disallow: /prive/\n"
        "Disallow: /jobs-guest/\n"
    )
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=5.0: _FakeResp(robots_txt, 200),
    )

    checker = RobotsChecker()
    assert checker.is_allowed("https://www.rekrute.com/offres.html") is True
    assert checker.is_allowed("https://www.rekrute.com/prive/admin") is False
    assert checker.is_allowed("https://www.rekrute.com/jobs-guest/api") is False


def test_compatibilite_directives_emploi_ma_et_linkedin(monkeypatch):
    robots_emploi = (
        "User-agent: *\n"
        "Content-Signal: search=yes,ai-train=no,use=reference\n"
        "Allow: /\n"
    )
    robots_linkedin = (
        "User-agent: *\n"
        "Disallow: /\n"
    )

    def fake_urlopen(req, timeout=5.0):
        url = req.full_url
        if "emploi.ma" in url:
            return _FakeResp(robots_emploi, 200)
        return _FakeResp(robots_linkedin, 200)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    checker = RobotsChecker()
    assert checker.is_allowed("https://www.emploi.ma/recherche-jobs-maroc") is True
    assert checker.is_allowed("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search") is False


def test_http_404_autorise(monkeypatch):
    def fake_urlopen(req, timeout=5.0):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b""))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    checker = RobotsChecker()
    assert checker.is_allowed("https://www.exemple.ma/offres") is True


def test_http_401_et_403_bloquent(monkeypatch):
    for code in (401, 403):
        def fake_urlopen(req, timeout=5.0, c=code):
            raise urllib.error.HTTPError(req.full_url, c, "Forbidden", {}, io.BytesIO(b""))

        monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
        checker = RobotsChecker()
        assert checker.is_allowed("https://www.exemple.ma/offres") is False


def test_http_429_suspend_temporairement(monkeypatch):
    appels = {"n": 0}

    def fake_urlopen(req, timeout=5.0):
        appels["n"] += 1
        raise urllib.error.HTTPError(
            req.full_url, 429, "Too Many Requests", {"Retry-After": "120"}, io.BytesIO(b"")
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    checker = RobotsChecker()
    assert checker.is_allowed("https://www.exemple.ma/a") is False
    assert checker.is_allowed("https://www.exemple.ma/b") is False
    assert appels["n"] == 1


def test_timeout_reseau_et_5xx_bloquent_temporairement(monkeypatch):
    for exc in (
        TimeoutError("timed out"),
        urllib.error.URLError("connection refused"),
        urllib.error.HTTPError("https://www.exemple.ma/robots.txt", 503, "Service Unavailable", {}, io.BytesIO(b"")),
    ):
        def fake_urlopen(req, timeout=5.0, e=exc):
            raise e

        monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
        checker = RobotsChecker()
        assert checker.is_allowed("https://www.exemple.ma/offres") is False


def test_cache_robots_txt_24h_et_expiration(monkeypatch):
    appels = {"n": 0}
    horloge = {"t": 1000.0}

    def fake_urlopen(req, timeout=5.0):
        appels["n"] += 1
        return _FakeResp("User-agent: *\nAllow: /\n", 200)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr("app.utils.robots_checker.time.monotonic", lambda: horloge["t"])

    checker = RobotsChecker(cache_ttl_s=86400.0)
    assert checker.is_allowed("https://www.rekrute.com/offres.html") is True
    assert checker.is_allowed("https://www.rekrute.com/autre.html") is True
    assert appels["n"] == 1

    # Après 24h, le fichier robots.txt est rechargé
    horloge["t"] += 86401.0
    assert checker.is_allowed("https://www.rekrute.com/offres.html") is True
    assert appels["n"] == 2


def test_desactivation_limitee_aux_hotes_locaux(monkeypatch):
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=5.0: _FakeResp("User-agent: *\nDisallow: /\n", 200),
    )
    checker = RobotsChecker(enabled=False)
    # Hôte local/test : contournement autorisé
    assert checker.is_allowed("http://localhost:8000/offres") is True
    # Plateforme réelle : interdiction toujours appliquée
    assert checker.is_allowed("https://www.linkedin.com/jobs/search/") is False


def test_collecteur_ne_lance_aucune_requete_si_url_interdite(monkeypatch):
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=5.0: _FakeResp("User-agent: *\nDisallow: /interdit\n", 200),
    )
    monkeypatch.setattr("app.services.collecteur_offres.time.sleep", lambda _: None)

    agent = AgentCollecte()
    appels_http = {"n": 0}

    def fake_get(*args, **kwargs):
        appels_http["n"] += 1
        return SimpleNamespace(status_code=200, text="<html>ok</html>", headers={})

    monkeypatch.setattr(agent.session, "get", fake_get)
    resp = agent._requete_securisee("https://www.rekrute.com/interdit/offre")
    assert resp is None
    assert appels_http["n"] == 0


def test_collecteur_bloque_redirection_vers_url_interdite(monkeypatch):
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=5.0: _FakeResp("User-agent: *\nAllow: /depart\nDisallow: /interdit\n", 200),
    )
    monkeypatch.setattr("app.services.collecteur_offres.time.sleep", lambda _: None)

    agent = AgentCollecte()
    urls_appelees: list[str] = []

    def fake_get(url, **kwargs):
        urls_appelees.append(url)
        return SimpleNamespace(
            status_code=302,
            text="",
            headers={"location": "/interdit/cible"},
        )

    monkeypatch.setattr(agent.session, "get", fake_get)
    resp = agent._requete_securisee("https://www.rekrute.com/depart")
    assert resp is None
    assert urls_appelees == ["https://www.rekrute.com/depart"]


def test_jokers_et_priorites_robots(monkeypatch):
    robots_txt = (
        "User-agent: *\n"
        "Disallow: /jobs\n"
        "Allow: /jobs/public\n"
        "Disallow: /jobs/*.pdf$\n"
    )
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=5.0: _FakeResp(robots_txt, 200),
    )
    checker = RobotsChecker()
    assert checker.is_allowed("https://www.exemple.ma/jobs/public/123") is True
    assert checker.is_allowed("https://www.exemple.ma/jobs/private/123") is False
    assert checker.is_allowed("https://www.exemple.ma/jobs/offre.pdf") is False


def test_robots_verifie_avant_cache_et_avec_parametres(monkeypatch):
    horloge = {"t": 100.0}
    regle = {"txt": "User-agent: *\nAllow: /\n"}

    monkeypatch.setattr("app.utils.robots_checker.time.monotonic", lambda: horloge["t"])
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=5.0: _FakeResp(regle["txt"], 200),
    )
    monkeypatch.setattr("app.services.collecteur_offres.time.sleep", lambda _: None)

    agent = AgentCollecte()
    monkeypatch.setattr(
        agent.session,
        "get",
        lambda url, **kwargs: SimpleNamespace(status_code=200, text="<html>ok</html>", headers={}),
    )

    # 1er appel : autorisé et mis en cache
    r1 = agent._requete_securisee("https://www.rekrute.com/offres.html", params={"keyword": "secret"})
    assert r1 is not None

    # Expiration du cache robots.txt + nouvelle règle interdisant ?keyword=secret
    regle["txt"] = "User-agent: *\nDisallow: /*?keyword=secret*\n"
    horloge["t"] += 86401.0

    # Le cache API ne doit PAS être retourné car robots.txt interdit désormais cette URL paramétrée
    r2 = agent._requete_securisee("https://www.rekrute.com/offres.html", params={"keyword": "secret"})
    assert r2 is None


def test_http_429_requete_suspend_domaine_et_bloque_fallback(monkeypatch):
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=5.0: _FakeResp("User-agent: *\nAllow: /\n", 200),
    )
    monkeypatch.setattr("app.services.collecteur_offres.time.sleep", lambda _: None)

    agent = AgentCollecte()
    appels_http = {"n": 0}
    appels_camoufox = {"n": 0}

    def fake_get(url, **kwargs):
        appels_http["n"] += 1
        return SimpleNamespace(status_code=429, text="rate limited", headers={})

    monkeypatch.setattr(agent.session, "get", fake_get)
    monkeypatch.setattr("app.services.collecteur_offres.CAMOUFOX_DISPONIBLE", True)
    monkeypatch.setattr(
        "app.services.collecteur_offres.fetch_html",
        lambda *args, **kwargs: appels_camoufox.__setitem__("n", appels_camoufox["n"] + 1) or "<html></html>",
    )

    html = agent._html_rekrute("Data", "Casablanca")
    assert html == ""
    # La 1ère requête sur / a renvoyé 429 -> /offres.html et le fallback Camoufox sont suspendus
    assert appels_http["n"] == 1
    assert appels_camoufox["n"] == 0


def test_camoufox_filtre_navigation_bloque_redirection_avant_requete():
    import asyncio
    from app.services.camoufox_client import _installer_filtre_navigation

    handlers = []

    class FakePage:
        async def route(self, pattern, fn):
            handlers.append(fn)

    class FakeRoute:
        def __init__(self, url: str) -> None:
            self.request = SimpleNamespace(url=url, is_navigation_request=lambda: True)
            self.aborted = None
            self.continued = False

        async def abort(self, reason: str):
            self.aborted = reason

        async def continue_(self):
            self.continued = True

    async def scenario():
        await _installer_filtre_navigation(FakePage(), lambda u: "/interdit" not in u)
        r_bloque = FakeRoute("https://www.exemple.ma/interdit/cible")
        r_ok = FakeRoute("https://www.exemple.ma/offres")
        await handlers[0](r_bloque)
        await handlers[0](r_ok)
        return r_bloque, r_ok

    r_bloque, r_ok = asyncio.run(scenario())
    assert r_bloque.aborted == "blockedbyclient"
    assert r_bloque.continued is False
    assert r_ok.continued is True
    assert r_ok.aborted is None
