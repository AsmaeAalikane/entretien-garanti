"""Tests unitaires et d'intégration du cache API et des protections HTTP — AUCUN accès réseau."""

from __future__ import annotations

import logging
import threading
from types import SimpleNamespace

from app.services.collecteur_offres import AgentCollecte
from app.utils.api_cache import ApiCache, construire_cle_cache


def test_cache_miss_hit_et_logs(caplog):
    cache = ApiCache(ttl_s=3600.0)
    cle = construire_cle_cache("https://www.rekrute.com/offres.html", {"keyword": "Data", "city": "Casablanca"})

    with caplog.at_level(logging.INFO):
        assert cache.get(cle) is None
        assert cache.set(cle, "<html>offres</html>") is True
        assert cache.get(cle) == "<html>offres</html>"

    messages = "\n".join(r.message for r in caplog.records)
    assert "CACHE MISS" in messages
    assert "CACHE HIT" in messages


def test_cache_expiration_ttl(monkeypatch, caplog):
    horloge = {"t": 100.0}
    monkeypatch.setattr("app.utils.api_cache.time.monotonic", lambda: horloge["t"])

    cache = ApiCache(ttl_s=60.0)
    cle = construire_cle_cache("https://www.emploi.ma/recherche-jobs-maroc")
    cache.set(cle, "<html>contenu</html>")
    assert cache.get(cle) == "<html>contenu</html>"

    horloge["t"] += 61.0
    with caplog.at_level(logging.INFO):
        assert cache.get(cle) is None

    assert any("CACHE EXPIRED" in r.message for r in caplog.records)


def test_invalidation_et_vidage():
    cache = ApiCache(ttl_s=3600.0)
    cache.set("k1", "v1")
    cache.set("k2", "v2")
    assert cache.taille() == 2

    assert cache.invalider("k1") is True
    assert cache.invalider("k1") is False
    assert cache.get("k1") is None
    assert cache.get("k2") == "v2"

    cache.vider()
    assert cache.taille() == 0


def test_reponses_invalides_non_cachees():
    cache = ApiCache(ttl_s=3600.0)
    assert cache.set("k_none", None) is False
    assert cache.set("k_vide", "   ") is False
    assert cache.set("k_403", {"status": 403, "html": "forbidden", "blocked": None}) is False
    assert cache.set("k_blocked", {"status": 200, "html": "cf", "blocked": "cloudflare"}) is False
    assert cache.set("k_walled", {"status": 200, "html": "login", "walled": True}) is False
    assert cache.set("k_html_vide", {"status": 200, "html": ""}) is False
    assert cache.taille() == 0


def test_isolation_sessions_authentifiees():
    url = "https://www.linkedin.com/jobs/search/?keywords=Data"
    cle_user_a = construire_cle_cache(url, session_id="cookie_user_a")
    cle_user_b = construire_cle_cache(url, session_id="cookie_user_b")
    cle_pub = construire_cle_cache(url)

    assert cle_user_a != cle_user_b
    assert cle_user_a != cle_pub


def test_cles_parametres_normalisees():
    c1 = construire_cle_cache("https://www.rekrute.com/offres.html", {"p": "1", "keyword": "Data"})
    c2 = construire_cle_cache("https://www.rekrute.com/offres.html", {"keyword": "Data", "p": "1"})
    assert c1 == c2


def test_taille_max_et_nettoyage_expires(monkeypatch):
    horloge = {"t": 10.0}
    monkeypatch.setattr("app.utils.api_cache.time.monotonic", lambda: horloge["t"])

    cache = ApiCache(ttl_s=100.0, max_size=2)
    cache.set("k1", "v1", ttl_s=10.0)
    cache.set("k2", "v2", ttl_s=100.0)
    cache.set("k3", "v3", ttl_s=100.0)  # évince k1
    assert cache.get("k1") is None
    assert cache.get("k2") == "v2"
    assert cache.get("k3") == "v3"

    horloge["t"] = 200.0
    assert cache.nettoyer_expires() == 2
    assert cache.taille() == 0


def test_activation_et_desactivation_via_env(monkeypatch):
    monkeypatch.setenv("API_CACHE_ENABLED", "false")
    cache_off = ApiCache()
    assert cache_off.enabled is False
    assert cache_off.set("k1", "v1") is False
    assert cache_off.get("k1") is None

    monkeypatch.setenv("API_CACHE_ENABLED", "true")
    cache_on = ApiCache()
    assert cache_on.enabled is True
    assert cache_on.set("k1", "v1") is True
    assert cache_on.get("k1") == "v1"


def test_thread_safety():
    cache = ApiCache(ttl_s=3600.0, max_size=500)
    erreurs: list[Exception] = []

    def travailleur(idx: int):
        try:
            for j in range(50):
                cle = f"t-{idx}-{j}"
                cache.set(cle, f"val-{j}")
                _ = cache.get(cle)
        except Exception as exc:  # pragma: no cover
            erreurs.append(exc)

    threads = [threading.Thread(target=travailleur, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert erreurs == []


def test_collecteur_reutilise_cache_sur_requetes_identiques(monkeypatch):
    monkeypatch.setattr("app.services.collecteur_offres.time.sleep", lambda _: None)

    agent = AgentCollecte()
    appels_http = {"n": 0}

    def fake_get(url, **kwargs):
        appels_http["n"] += 1
        return SimpleNamespace(status_code=200, text="<html>offre data</html>", headers={})

    monkeypatch.setattr(agent.session, "get", fake_get)

    r1 = agent._requete_securisee("https://www.rekrute.com/offres.html", params={"keyword": "Data"})
    r2 = agent._requete_securisee("https://www.rekrute.com/offres.html", params={"keyword": "Data"})

    assert r1 is r2
    assert appels_http["n"] == 1


def test_collecteur_ne_cache_pas_erreur_http(monkeypatch):
    monkeypatch.setattr("app.services.collecteur_offres.time.sleep", lambda _: None)

    agent = AgentCollecte()
    statuts = [403, 200]

    def fake_get(url, **kwargs):
        code = statuts.pop(0)
        return SimpleNamespace(status_code=code, text="<html>ok</html>" if code == 200 else "forbidden", headers={})

    monkeypatch.setattr(agent.session, "get", fake_get)

    assert agent._requete_securisee("https://www.rekrute.com/offres.html") is None
    resp = agent._requete_securisee("https://www.rekrute.com/offres.html")
    assert resp is not None and resp.status_code == 200


def test_fetch_pages_avec_cache_reutilise_et_filtre(monkeypatch):
    agent = AgentCollecte()
    appels: list[list[str]] = []

    def fake_fetch_pages(urls, **kwargs):
        appels.append(list(urls))
        return {u: {"status": 200, "html": f"<html>{u}</html>", "blocked": None} for u in urls}

    res1 = agent._fetch_pages_avec_cache(
        fake_fetch_pages,
        ["https://www.emploi.ma/ok/1", "https://www.emploi.ma/ok/2"],
    )
    assert set(res1.keys()) == {"https://www.emploi.ma/ok/1", "https://www.emploi.ma/ok/2"}
    assert appels == [["https://www.emploi.ma/ok/1", "https://www.emploi.ma/ok/2"]]

    # Deuxième appel : /ok/1 vient du cache, seul /ok/3 est téléchargé
    res2 = agent._fetch_pages_avec_cache(
        fake_fetch_pages,
        ["https://www.emploi.ma/ok/1", "https://www.emploi.ma/ok/3"],
    )
    assert set(res2.keys()) == {"https://www.emploi.ma/ok/1", "https://www.emploi.ma/ok/3"}
    assert appels == [
        ["https://www.emploi.ma/ok/1", "https://www.emploi.ma/ok/2"],
        ["https://www.emploi.ma/ok/3"],
    ]


def test_http_200_page_blocage_non_cachee(monkeypatch):
    monkeypatch.setattr("app.services.collecteur_offres.time.sleep", lambda _: None)

    agent = AgentCollecte()
    appels_http = {"n": 0}
    cf_html = "<html><head><title>Just a moment...</title></head><body>cf</body></html>"

    def fake_get(url, **kwargs):
        appels_http["n"] += 1
        return SimpleNamespace(status_code=200, text=cf_html, headers={})

    monkeypatch.setattr(agent.session, "get", fake_get)
    agent._requete_securisee("https://www.rekrute.com/offres.html")
    agent._requete_securisee("https://www.rekrute.com/offres.html")
    assert appels_http["n"] == 2

    appels_pages = {"n": 0}

    def fake_fetch_pages(urls, **kwargs):
        appels_pages["n"] += 1
        return {u: {"status": 200, "html": cf_html, "blocked": None} for u in urls}

    agent._fetch_pages_avec_cache(fake_fetch_pages, ["https://www.emploi.ma/ok/cf"])
    agent._fetch_pages_avec_cache(fake_fetch_pages, ["https://www.emploi.ma/ok/cf"])
    assert appels_pages["n"] == 2


def test_identifiant_session_jamais_expose_dans_logs(caplog):
    cache = ApiCache(ttl_s=3600.0)
    secret = "mon_cookie_li_at_super_secret"
    cle = construire_cle_cache("https://www.linkedin.com/jobs/search/", session_id=secret)

    with caplog.at_level(logging.INFO):
        cache.get(cle)
        cache.set(cle, "<html>prive</html>")
        cache.get(cle)

    logs = "\n".join(r.message for r in caplog.records)
    assert secret not in logs
    assert "CACHE MISS" in logs
    assert "CACHE HIT" in logs


def test_http_429_respecte_retry_after_et_bloque_fallback(monkeypatch):
    horloge = {"t": 1000.0}
    monkeypatch.setattr("app.services.collecteur_offres.time.monotonic", lambda: horloge["t"])
    monkeypatch.setattr("app.services.collecteur_offres.time.sleep", lambda _: None)

    agent = AgentCollecte()
    # Pré-remplir le cache pour vérifier que la suspension 429 empêche même le contournement
    cle = construire_cle_cache("https://www.rekrute.com/offres.html", {"s": "1", "p": "1", "o": "1", "keyword": "Data", "city": "Casablanca"})
    agent.api_cache.set(cle, SimpleNamespace(status_code=200, text="<html>cache</html>", headers={}))

    appels_http = {"n": 0}
    appels_camoufox = {"n": 0}

    def fake_get(url, **kwargs):
        appels_http["n"] += 1
        return SimpleNamespace(status_code=429, text="rate limited", headers={"Retry-After": "120"})

    monkeypatch.setattr(agent.session, "get", fake_get)
    monkeypatch.setattr("app.services.collecteur_offres.CAMOUFOX_DISPONIBLE", True)
    monkeypatch.setattr(
        "app.services.collecteur_offres.fetch_html",
        lambda *args, **kwargs: appels_camoufox.__setitem__("n", appels_camoufox["n"] + 1) or "<html></html>",
    )

    html = agent._html_rekrute("Data", "Casablanca")
    assert html == ""
    assert appels_http["n"] == 1
    assert appels_camoufox["n"] == 0

    # Pendant les 120s de Retry-After, aucun appel fetch_pages n'est déclenché sur ce domaine
    appels_pages = {"n": 0}
    res_pages = agent._fetch_pages_avec_cache(
        lambda urls, **kw: appels_pages.__setitem__("n", appels_pages["n"] + 1) or {},
        ["https://www.rekrute.com/offre-1.html"],
    )
    assert res_pages == {}
    assert appels_pages["n"] == 0

    # Après expiration de Retry-After (120s), le domaine redevient accessible
    horloge["t"] += 121.0
    assert agent._est_domaine_suspendu("https://www.rekrute.com/offre-1.html") is False


def test_redirection_invalide_ou_domaine_suspendu_bloquee(monkeypatch):
    monkeypatch.setattr("app.services.collecteur_offres.time.sleep", lambda _: None)

    agent = AgentCollecte()
    urls_appelees: list[str] = []

    def fake_get(url, **kwargs):
        urls_appelees.append(url)
        return SimpleNamespace(
            status_code=302,
            text="",
            headers={"location": "file:///etc/passwd"},
        )

    monkeypatch.setattr(agent.session, "get", fake_get)
    resp = agent._requete_securisee("https://www.rekrute.com/depart")
    assert resp is None
    assert urls_appelees == ["https://www.rekrute.com/depart"]


def test_retry_after_date_http_et_expiration(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from email.utils import format_datetime

    horloge = {"t": 500.0}
    monkeypatch.setattr("app.services.collecteur_offres.time.monotonic", lambda: horloge["t"])
    monkeypatch.setattr("app.services.collecteur_offres.time.sleep", lambda _: None)

    cible = datetime.now(timezone.utc) + timedelta(seconds=90)
    date_http = format_datetime(cible, usegmt=True)

    agent = AgentCollecte()
    monkeypatch.setattr(
        agent.session,
        "get",
        lambda url, **kwargs: SimpleNamespace(status_code=429, text="rate limited", headers={"Retry-After": date_http}),
    )

    assert agent._requete_securisee("https://www.rekrute.com/offres.html") is None
    assert agent._est_domaine_suspendu("https://www.rekrute.com/autre") is True

    # Avant les 90s : toujours suspendu
    horloge["t"] += 45.0
    assert agent._est_domaine_suspendu("https://www.rekrute.com/autre") is True

    # Après expiration de la date HTTP : suspension levée
    horloge["t"] += 50.0
    assert agent._est_domaine_suspendu("https://www.rekrute.com/autre") is False


def test_camoufox_http_429_suspend_domaine_et_bloque_fallback(monkeypatch):
    agent = AgentCollecte()
    appels_html = {"n": 0}

    monkeypatch.setattr("app.services.collecteur_offres.CAMOUFOX_DISPONIBLE", True)
    monkeypatch.setattr(
        "app.services.camoufox_client.fetch_recherche",
        lambda *args, **kwargs: ("<html>429</html>", "https://www.emploi.ma/recherche-jobs-maroc", "http_429"),
    )
    monkeypatch.setattr(
        "app.services.collecteur_offres.fetch_html",
        lambda *args, **kwargs: appels_html.__setitem__("n", appels_html["n"] + 1) or "<html></html>",
    )

    offres = agent._scraper_emploi_ma("Data", "Casablanca")
    assert offres == []
    assert agent._est_domaine_suspendu("https://www.emploi.ma/recherche-jobs-maroc") is True
    # Le repli vers fetch_html dans _scraper_emploi_ma ne doit pas s'exécuter après http_429
    assert appels_html["n"] == 0
