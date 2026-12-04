"""Client navigateur anti-détection Camoufox — backend/app/services/camoufox_client.py

Fonctions publiques :
    fetch_html(url, ...)                 -> str    (Cloudflare : Emploi.ma, Rekrute…)
    fetch_linkedin(url, li_at, ...)      -> str    (une page LinkedIn, "" si authwall)
    fetch_linkedin_session(search_url, li_at, ..., max_details, extract_urls) -> dict
    detect_block(status, html)           -> vendeur anti-bot ou None
    is_available()                       -> bool

Pour passer Cloudflare (Emploi.ma) — À FAIRE UNE SEULE FOIS, fenêtre visible :
    cd <racine du projet>
    $env:PYTHONPATH="backend"
    .\\.venv\\Scripts\\python.exe -m app.services.camoufox_client --warmup
→ résolvez la case Cloudflare si elle apparaît. Le cookie cf_clearance est
  sauvegardé dans data/camoufox_profile/ et réutilisé ensuite en headless.

Variables d'environnement :
    CAMOUFOX_HEADLESS      true (défaut) | false (fenêtre visible) | virtual (Xvfb, Linux)
    CAMOUFOX_PROFILE_DIR   dossier de profil persistant (défaut : data/camoufox_profile)
                           "none" pour désactiver la persistance
"""

from __future__ import annotations

import asyncio
import logging
import os
import random
import re
import shutil
import sys
import threading
import time
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import unquote, urlparse

journal = logging.getLogger(__name__)

# backend/app/services/camoufox_client.py -> racine = parents[3]
_RACINE_PROJET = Path(__file__).resolve().parents[3]

# Empreinte cohérente avec la machine (évite l'avertissement Canvas / WebGL)
_OS_HOTE = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


# ─────────────────────────────────────────────────────────────────────────────
# Détection de blocage / challenge anti-bot
# ─────────────────────────────────────────────────────────────────────────────
BLOCK_MARKERS = [
    ("cloudflare",  "<title>just a moment",                        False),
    ("cloudflare",  "<title>un instant",                           False),
    ("cloudflare",  "<title>attention required! | cloudflare",     False),
    ("cloudflare",  "checking your browser before accessing",       False),
    ("cloudflare",  "enable javascript and cookies to continue",    False),
    ("cloudflare",  "cf-browser-verification",                      False),
    ("cloudflare",  "verify you are human",                         True),
    ("cloudflare",  "verifying you are human",                      True),
    ("datadome",    "captcha-delivery.com",                         False),
    ("datadome",    "geo.captcha-delivery",                         False),
    ("imperva",     "_incapsula_resource",                          False),
    ("imperva",     "incapsula incident id",                        False),
    ("imperva",     "pardon our interruption",                      False),
    ("perimeterx",  "px-captcha",                                   True),
    ("perimeterx",  "press & hold",                                 True),
    ("akamai",      "errors.edgesuite.net",                         False),
    ("akamai",      "you don't have permission to access",          True),
    ("kasada",      "/ips.js",                                      True),
    ("cloudfront",  "the request could not be satisfied",           True),
    ("generic",     "unusual traffic from your computer network",   True),
    ("generic",     "access denied",                                True),
    ("generic",     "are you a robot",                              True),
    ("generic",     "request blocked",                              True),
]

HARD_STATUS = {401, 403, 407, 429, 451, 502, 503, 504}

_SCRIPT_STYLE = re.compile(r"<(script|style|noscript)\b.*?</\1>", re.I | re.S)
_TAGS = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def visible_text(html: str) -> str:
    """Extrait le texte visible d'une page HTML (sans scripts/styles)."""
    return _WS.sub(" ", _TAGS.sub(" ", _SCRIPT_STYLE.sub(" ", html))).strip()


def detect_block(status: Optional[int], html: str) -> Optional[str]:
    """Détecte un challenge anti-bot. Retourne le vendeur (ex. 'cloudflare') ou None."""
    low = html[:400_000].lower()
    short = len(visible_text(html)) < 3000
    for vendor, marker, short_only in BLOCK_MARKERS:
        if marker in low and (short or not short_only):
            return vendor
    if status in HARD_STATUS:
        return f"http_{status}"
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Cookies
# ─────────────────────────────────────────────────────────────────────────────
_COOKIE_FIELDS = {
    "name", "value", "domain", "path", "url", "expires", "expirationDate",
    "secure", "httpOnly", "sameSite", "hostOnly", "session", "storeId", "id",
}
_SAMESITE = {"strict": "Strict", "lax": "Lax", "none": "None", "no_restriction": "None"}


class CookieError(ValueError):
    """Erreur de format de cookie."""


def _cookie_obj(c: dict, origin: str) -> dict:
    name, value = c.get("name"), c.get("value")
    if not name or value is None:
        raise CookieError("cookie objects need non-empty 'name' and a 'value'")
    item: dict[str, Any] = {"name": str(name), "value": str(value)}
    if c.get("domain"):
        item["domain"] = str(c["domain"])
        item["path"] = str(c.get("path") or "/")
    else:
        item["url"] = origin
    if c.get("secure") is not None:
        item["secure"] = bool(c["secure"])
    if c.get("httpOnly") is not None:
        item["httpOnly"] = bool(c["httpOnly"])
    exp = c.get("expires", c.get("expirationDate"))
    if isinstance(exp, (int, float)) and exp > 0:
        item["expires"] = float(exp)
    ss = _SAMESITE.get(str(c.get("sameSite", "")).lower())
    if ss:
        item["sameSite"] = ss
    return item


def normalize_cookies(raw: Any, url: str) -> list[dict]:
    """None | "a=1; b=2" | {"a": "1"} | objet cookie | liste → cookies Playwright."""
    if raw is None or raw == "" or raw == [] or raw == {}:
        return []
    u = urlparse(url)
    origin = f"{u.scheme}://{u.netloc}/"
    out: list[dict] = []

    def from_header(s: str) -> None:
        for part in s.split(";"):
            part = part.strip()
            if not part:
                continue
            if "=" not in part:
                raise CookieError(f"bad cookie fragment {part[:30]!r}")
            k, v = part.split("=", 1)
            if not k.strip():
                raise CookieError("cookie with empty name")
            out.append({"name": k.strip(), "value": v.strip(), "url": origin})

    if isinstance(raw, str):
        from_header(raw)
    elif isinstance(raw, dict):
        if "name" in raw and "value" in raw and set(raw) <= _COOKIE_FIELDS:
            out.append(_cookie_obj(raw, origin))
        else:
            for k, v in raw.items():
                out.append({"name": str(k), "value": str(v), "url": origin})
    elif isinstance(raw, list):
        for c in raw:
            if isinstance(c, str):
                from_header(c)
            elif isinstance(c, dict):
                out.append(_cookie_obj(c, origin))
            else:
                raise CookieError("cookie list items must be objects or 'name=value' strings")
    else:
        raise CookieError("cookies must be a string, an object, or a list")
    return out


def _cookies_linkedin(li_at: str, jsessionid: str = "") -> list[dict]:
    base = {"domain": ".linkedin.com", "path": "/", "secure": True,
            "httpOnly": True, "sameSite": "None"}
    cookies = [{"name": "li_at", "value": li_at.strip(), **base}]
    if jsessionid:
        js = jsessionid.strip().strip('"')
        cookies.append({"name": "JSESSIONID", "value": f'"{js}"', **{**base, "httpOnly": False}})
    return cookies


# ─────────────────────────────────────────────────────────────────────────────
# Résultat
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class Result:
    url: str
    final_url: str = ""
    status: int = 0
    html: str = ""
    title: str = ""
    ok: bool = False
    block_reason: Optional[str] = None
    elapsed: float = 0.0
    cookies: list = field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers navigateur
# ─────────────────────────────────────────────────────────────────────────────
def _proxy_dict(p: str) -> dict:
    u = urlparse(p)
    d = {"server": f"{u.scheme}://{u.hostname}:{u.port}"}
    if u.username:
        d["username"] = unquote(u.username)
        d["password"] = unquote(u.password or "")
    return d


def _title(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    return _WS.sub(" ", m.group(1)).strip() if m else ""


def _run(coro):
    """asyncio.run sûr même si une boucle tourne déjà (ex. appel depuis FastAPI)."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    box: dict[str, Any] = {}

    def cible():
        try:
            box["v"] = asyncio.run(coro)
        except BaseException as e:  # noqa: BLE001
            box["e"] = e

    t = threading.Thread(target=cible)
    t.start()
    t.join()
    if "e" in box:
        raise box["e"]
    return box["v"]


def _headless_defaut() -> Any:
    v = os.environ.get("CAMOUFOX_HEADLESS", "true").strip().lower()
    if v in ("0", "false", "non", "no"):
        return False
    if v == "virtual":
        return "virtual"
    return True


def _has_display() -> bool:
    if sys.platform in ("win32", "darwin"):
        return True  # un écran est toujours disponible
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _modes(headless: Any) -> list:
    """Liste ordonnée des modes à essayer pour lancer Camoufox."""
    if headless is None:
        headless = _headless_defaut()
    if headless is True:
        return [True]
    if headless == "virtual":
        return ["virtual", True]
    # fenêtre visible demandée
    if _has_display():
        return [False, True]
    if sys.platform.startswith("linux") and shutil.which("Xvfb"):
        return ["virtual", True]
    return [True]


def _profile_dir(nom: str) -> Optional[str]:
    """Dossier de profil persistant (garde cf_clearance entre les exécutions)."""
    base = os.environ.get("CAMOUFOX_PROFILE_DIR", "").strip()
    if base.lower() in ("none", "off", "0", "false"):
        return None
    racine = Path(base) if base else _RACINE_PROJET / "data" / "camoufox_profile"
    return str(racine / nom)


async def _human_click(page, x: float, y: float) -> None:
    await page.mouse.move(x + random.uniform(-90, 90), y + random.uniform(-60, 60),
                          steps=random.randint(8, 15))
    await page.mouse.move(x, y, steps=random.randint(12, 25))
    await asyncio.sleep(random.uniform(0.15, 0.45))
    await page.mouse.down()
    await asyncio.sleep(random.uniform(0.05, 0.15))
    await page.mouse.up()


async def _try_challenge(page, reason: str) -> Optional[str]:
    """Tente de résoudre un challenge : case Turnstile (Cloudflare) ou press&hold (PerimeterX)."""
    with suppress(Exception):
        # 1) iframe Turnstile trouvable dans le DOM
        for sel in ("iframe[src*='challenges.cloudflare.com']", "iframe[src*='turnstile']"):
            el = await page.query_selector(sel)
            if el:
                box = await el.bounding_box()
                if box and box["width"] > 0:
                    await _human_click(page, box["x"] + random.uniform(24, 40),
                                       box["y"] + box["height"] / 2)
                    return "turnstile_click"
        # 2) iframe cachée dans un shadow DOM : on passe par la liste des frames
        for fr in page.frames:
            if "challenges.cloudflare.com" in (fr.url or ""):
                el = await fr.frame_element()
                box = await el.bounding_box()
                if box and box["width"] > 0:
                    await _human_click(page, box["x"] + random.uniform(24, 40),
                                       box["y"] + box["height"] / 2)
                    return "turnstile_frame_click"
        if reason == "perimeterx":
            el = await page.query_selector("#px-captcha")
            if el:
                box = await el.bounding_box()
                if box:
                    cx = box["x"] + box["width"] / 2
                    cy = box["y"] + box["height"] / 2
                    await page.mouse.move(cx + random.uniform(-40, 40),
                                          cy + random.uniform(-20, 20),
                                          steps=random.randint(10, 20))
                    await page.mouse.move(cx, cy, steps=10)
                    await page.mouse.down()
                    end = time.monotonic() + random.uniform(7, 10)
                    while time.monotonic() < end:
                        await page.mouse.move(cx + random.uniform(-2, 2),
                                              cy + random.uniform(-2, 2))
                        await asyncio.sleep(random.uniform(0.2, 0.5))
                    await page.mouse.up()
                    return "px_press_hold"
    return None


async def _content(page) -> str:
    for _ in range(6):
        try:
            return await page.content()
        except Exception:
            await asyncio.sleep(0.5)
    return ""


async def _dom_stable(page, max_wait: float = 8.0) -> None:
    end = time.monotonic() + max_wait
    prev, stable = -1, 0
    while time.monotonic() < end and stable < 2:
        with suppress(Exception):
            n = await page.evaluate("document.documentElement.outerHTML.length")
            stable = stable + 1 if n == prev else 0
            prev = n
        await asyncio.sleep(0.7)


async def _idle_behavior(page, seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        with suppress(Exception):
            await page.mouse.move(random.randint(100, 1100), random.randint(100, 600),
                                  steps=random.randint(10, 25))
            if random.random() < 0.5:
                await page.mouse.wheel(0, random.randint(150, 500))
        await asyncio.sleep(random.uniform(0.3, 0.9))


async def _apply_cookies(ctx, cookies: list) -> None:
    if not cookies:
        return
    try:
        await ctx.add_cookies(cookies)
    except Exception:
        for c in cookies:
            with suppress(Exception):
                await ctx.add_cookies([c])


async def _scroll_resultats(page, tours: int) -> None:
    """Fait défiler la liste (fenêtre ET panneau gauche LinkedIn) et clique « voir plus »."""
    for _ in range(tours):
        with suppress(Exception):
            await page.mouse.move(random.randint(250, 450), random.randint(450, 650),
                                  steps=random.randint(5, 12))
            await page.mouse.wheel(0, random.randint(1200, 2200))
        await asyncio.sleep(random.uniform(1.2, 2.4))
        with suppress(Exception):
            btn = await page.query_selector(
                "button.infinite-scroller__show-more-button--visible, "
                "button[aria-label*='See more jobs'], button[aria-label*='Voir plus']")
            if btn:
                await btn.click()
                await asyncio.sleep(random.uniform(1.5, 2.5))


# ─────────────────────────────────────────────────────────────────────────────
# Cœur : pilote Camoufox
# ─────────────────────────────────────────────────────────────────────────────
async def _drive_and_wait(page, url: str, cookies: list,
                          challenge_timeout: int, timeout: int,
                          scroll: int = 0) -> Result:
    """Navigue, survit aux challenges anti-bot, retourne le Result avec le HTML final."""
    t_start = time.monotonic()
    nav = {"status": 0}

    def on_response(resp):
        with suppress(Exception):
            if resp.request.is_navigation_request() and resp.frame == page.main_frame:
                nav["status"] = resp.status

    page.on("response", on_response)
    await _apply_cookies(page.context, cookies)

    async def naviguer() -> None:
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
        except Exception as e:
            journal.warning("[camoufox] goto échoué : %s: %s", type(e).__name__, str(e)[:160])

    await naviguer()

    # ── attente / interaction avec le challenge ─────────────────────────
    t0 = time.monotonic()
    clicks, last_click, renavigations = 0, 0.0, 0
    reason = None
    while True:
        html = await _content(page)

        # Page vide (about:blank, navigation avortée) : ce n'est PAS une page propre.
        if len(html) < 500 and len(visible_text(html)) < 20:
            if time.monotonic() - t0 > min(challenge_timeout, 30):
                reason = "empty_page"
                journal.warning("[camoufox] Page vide après %ds (url=%s)",
                                int(time.monotonic() - t0), page.url)
                break
            if renavigations < 2 and time.monotonic() - t0 > 6 * (renavigations + 1):
                renavigations += 1
                journal.info("[camoufox] Page vide, nouvelle navigation (%d/2)", renavigations)
                await naviguer()
            await asyncio.sleep(1.5)
            continue

        reason = detect_block(None, html)
        if not reason:
            break
        limit = challenge_timeout if reason == "cloudflare" else min(challenge_timeout, 25)
        if time.monotonic() - t0 > limit:
            journal.info("[camoufox] Timeout du challenge (%s) après %ds",
                         reason, int(time.monotonic() - t0))
            break
        if clicks < 6 and time.monotonic() - last_click > 5:
            act = await _try_challenge(page, reason)
            if act:
                clicks += 1
                last_click = time.monotonic()
                journal.debug("[camoufox] Challenge '%s' : action=%s", reason, act)
        await asyncio.sleep(random.uniform(1.0, 2.0))

    # ── contenu réel une fois le challenge passé ────────────────────────
    if not reason:
        with suppress(Exception):
            await page.wait_for_load_state("networkidle", timeout=min(timeout, 10) * 1000)
        await _dom_stable(page)
        if scroll > 0:
            await _scroll_resultats(page, scroll)

    html = await _content(page)

    res = Result(url=url, final_url=page.url, status=nav["status"] or 200, html=html)
    res.title = _title(html)
    res.block_reason = reason or detect_block(None, html)
    res.ok = res.block_reason is None
    res.elapsed = time.monotonic() - t_start
    with suppress(Exception):
        res.cookies = await page.context.cookies()
    return res


async def _installer_filtre_navigation(page, url_autorisee: Optional[Callable[[str], bool]]) -> None:
    """Bloque toute navigation ou redirection vers une URL interdite avant son exécution."""
    if url_autorisee is None:
        return

    async def _filtrer(route) -> None:
        req = route.request
        if req.is_navigation_request() and not url_autorisee(req.url):
            journal.info("[camoufox] Navigation/redirection bloquée par robots.txt : %s", req.url)
            await route.abort("blockedbyclient")
            return
        await route.continue_()

    await page.route("**/*", _filtrer)


async def _with_page(work: Callable, headless: Any, proxy: Optional[str],
                     profile: Optional[str],
                     url_autorisee: Optional[Callable[[str], bool]] = None):
    """Lance Camoufox (essais successifs : mode × profil persistant × disable_coop) puis work(page)."""
    from camoufox.async_api import AsyncCamoufox

    profils: list[Optional[str]] = [profile, None] if profile else [None]
    extras: list[dict] = [{"disable_coop": True}, {}]  # disable_coop : clic dans l'iframe Turnstile
    last_err: Optional[Exception] = None

    for mode in _modes(headless):
        for prof in profils:
            for extra in extras:
                kw: dict[str, Any] = dict(
                    headless=mode, humanize=True, block_webrtc=True,
                    os=_OS_HOTE,                # empreinte cohérente avec votre OS
                    i_know_what_im_doing=True,  # silence les LeakWarning
                    **extra,
                )
                if proxy:
                    kw["proxy"] = _proxy_dict(proxy)
                    kw["geoip"] = True  # pip install "camoufox[geoip]"
                if prof:
                    Path(prof).mkdir(parents=True, exist_ok=True)
                    kw["persistent_context"] = True
                    kw["user_data_dir"] = prof

                cm = AsyncCamoufox(**kw)
                try:
                    browser = await cm.__aenter__()
                except Exception as e:
                    last_err = e
                    journal.warning("[camoufox] Échec du lancement (mode=%s, profil=%s) : %s: %s",
                                    mode, bool(prof), type(e).__name__, str(e)[:100])
                    with suppress(Exception):
                        await cm.__aexit__(None, None, None)
                    continue

                try:
                    page = await browser.new_page()
                    await _installer_filtre_navigation(page, url_autorisee)
                    return await work(page)
                finally:
                    with suppress(Exception):
                        await cm.__aexit__(None, None, None)

    raise RuntimeError(f"Camoufox n'a pas pu démarrer : {last_err}")


# ─────────────────────────────────────────────────────────────────────────────
# API publique : pages protégées par Cloudflare
# ─────────────────────────────────────────────────────────────────────────────
def fetch_html(url: str, cookies=None,
               headless: Any = None,
               challenge_timeout: int = 90,
               timeout: int = 60,
               proxy: Optional[str] = None,
               profile: Optional[str] = "auto",
               url_autorisee: Optional[Callable[[str], bool]] = None) -> str:
    """Récupère le HTML d'une URL avec Camoufox (Firefox anti-détection).

    headless : None = selon CAMOUFOX_HEADLESS (défaut True) ; False = fenêtre visible
    profile  : "auto" = profil persistant data/camoufox_profile/emploi ; None = aucun
    """
    prof = _profile_dir("emploi") if profile == "auto" else profile
    norm = normalize_cookies(cookies, url)

    async def work(page):
        return await _drive_and_wait(page, url, norm, challenge_timeout, timeout)

    result: Result = _run(_with_page(work, headless, proxy, prof, url_autorisee=url_autorisee))
    if not result.ok:
        journal.warning("[camoufox] Page bloquée — vendor=%s titre='%s' url=%s",
                        result.block_reason, result.title[:60], url)
    return result.html


# ─────────────────────────────────────────────────────────────────────────────
# API publique : LinkedIn (cookie li_at)
# ─────────────────────────────────────────────────────────────────────────────
def _mur_linkedin(url: str) -> bool:
    return any(k in (url or "").lower() for k in ("authwall", "/login", "/checkpoint", "/uas/"))


def fetch_linkedin_session(search_url: str, li_at: str = "",
                           jsessionid: str = "",
                           headless: Any = None,
                           timeout: int = 45,
                           proxy: Optional[str] = None,
                           max_details: int = 0,
                           extract_urls: Optional[Callable[[str], list[str]]] = None,
                           scroll: int = 6,
                           url_autorisee: Optional[Callable[[str], bool]] = None) -> dict:
    """Ouvre LinkedIn avec le cookie li_at, charge la recherche (avec défilement) puis,
    si max_details > 0, visite les pages de détail des premières offres.

    Retourne {"html": str, "details": {url: html}, "walled": bool}.
    """
    # li_at est optionnel : si le profil Camoufox est déjà connecté
    # (python -m app.services.camoufox_client --linkedin-login), il suffit.
    cookies = _cookies_linkedin(li_at, jsessionid) if li_at else []
    forcer_cookie = os.environ.get("LINKEDIN_FORCE_COOKIE", "").strip().lower() in ("1", "true", "oui")

    async def work(page):
        out: dict[str, Any] = {"html": "", "details": {}, "walled": False, "final_url": ""}
        ctx = page.context

        # Le profil persistant garde le cookie RENOUVELÉ par LinkedIn : on ne l'écrase
        # pas avec une ancienne valeur, sauf si le profil n'a pas de session ou si on le force.
        deja_connecte = False
        with suppress(Exception):
            existants = await ctx.cookies("https://www.linkedin.com")
            deja_connecte = any(c.get("name") == "li_at" and c.get("value") for c in existants)

        async def ouvrir_feed() -> bool:
            """Échauffement : page d'accueil connectée, comme un vrai utilisateur."""
            with suppress(Exception):
                await page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded",
                                timeout=timeout * 1000)
                await _idle_behavior(page, random.uniform(2, 4))
            return not _mur_linkedin(page.url)

        if cookies and (not deja_connecte or forcer_cookie):
            await _apply_cookies(ctx, cookies)
        connecte = await ouvrir_feed()

        # Session du profil expirée : on tente une fois avec le cookie fourni
        if not connecte and cookies and deja_connecte and not forcer_cookie:
            journal.info("[camoufox] Session du profil expirée, essai avec LINKEDIN_LI_AT.")
            await _apply_cookies(ctx, cookies)
            connecte = await ouvrir_feed()

        if not connecte:
            out["walled"] = True
            return out

        res = await _drive_and_wait(page, search_url, [], 30, timeout, scroll=scroll)
        out["final_url"] = res.final_url
        if _mur_linkedin(res.final_url):
            out["walled"] = True
            return out
        out["html"] = res.html

        if max_details > 0 and extract_urls:
            for u in extract_urls(res.html)[:max_details]:
                await asyncio.sleep(random.uniform(3.0, 6.0))  # courtoisie
                try:
                    await page.goto(u, wait_until="domcontentloaded", timeout=timeout * 1000)
                    await _dom_stable(page, 4)
                    if _mur_linkedin(page.url):
                        out["walled"] = True
                        break
                    with suppress(Exception):
                        b = await page.query_selector(
                            "button.show-more-less-html__button, "
                            "button.jobs-description__footer-button")
                        if b:
                            await b.click()
                    out["details"][u] = await _content(page)
                except Exception as e:
                    journal.debug("[camoufox] Détail LinkedIn échoué %s : %s", u, e)
        return out

    return _run(_with_page(work, headless, proxy, _profile_dir("linkedin"), url_autorisee=url_autorisee))


def fetch_linkedin(url: str, li_at: str = "",
                   jsessionid: str = "",
                   headless: Any = None,
                   timeout: int = 45,
                   proxy: Optional[str] = None,
                   url_autorisee: Optional[Callable[[str], bool]] = None) -> str:
    """HTML d'une page LinkedIn avec cookie li_at. Retourne "" si authwall (cookie expiré)."""
    res = fetch_linkedin_session(url, li_at, jsessionid, headless, timeout, proxy,
                                 max_details=0, scroll=4, url_autorisee=url_autorisee)
    if res["walled"]:
        journal.warning("[camoufox] LinkedIn authwall — le cookie li_at est expiré ou invalide. "
                        "Reconnectez-vous à LinkedIn et mettez à jour LINKEDIN_LI_AT.")
        return ""
    return res["html"]


# ─────────────────────────────────────────────────────────────────────────────
# Disponibilité
# ─────────────────────────────────────────────────────────────────────────────
def fetch_recherche(url: str, mot: str, cookies=None,
                    headless: Any = None,
                    challenge_timeout: int = 90,
                    timeout: int = 60,
                    proxy: Optional[str] = None,
                    profile: Optional[str] = "auto",
                    url_autorisee: Optional[Callable[[str], bool]] = None) -> tuple[str, str, Optional[str]]:
    """Ouvre `url`, tape `mot` dans le champ de recherche du site, valide (Entrée).

    Retourne (html, url_finale, blocage). Utile quand les paramètres d'URL de recherche du site
    sont inconnus : l'URL finale permet ensuite de les réutiliser directement.
    """
    prof = _profile_dir("emploi") if profile == "auto" else profile
    norm = normalize_cookies(cookies, url)
    selecteurs = ("input[type='search']", "input[name*='keyword' i]", "input[name*='search' i]",
                  "input[name*='key' i]", "input[id*='search' i]", "input[placeholder*='echerch' i]",
                  "input[placeholder*='mot' i]", "input[type='text']")

    async def work(page):
        r = await _drive_and_wait(page, url, norm, challenge_timeout, timeout)
        if r.block_reason:
            return r.html, r.final_url, r.block_reason
        champ = None
        for sel in selecteurs:
            with suppress(Exception):
                for el in await page.query_selector_all(sel):
                    if await el.is_visible():
                        champ = el
                        break
            if champ is not None:
                break
        if champ is None:
            journal.warning("[camoufox] Aucun champ de recherche visible sur %s", url)
            return r.html, r.final_url, None
        try:
            await champ.click()
            await champ.fill("")
            await champ.type(mot, delay=random.randint(70, 150))
            await asyncio.sleep(random.uniform(0.5, 1.2))
            await champ.press("Enter")
        except Exception as e:
            journal.warning("[camoufox] Saisie dans le champ de recherche échouée : %s", e)
            return r.html, r.final_url, None
        with suppress(Exception):
            await page.wait_for_load_state("domcontentloaded", timeout=30_000)
        with suppress(Exception):
            await page.wait_for_load_state("networkidle", timeout=10_000)
        await _dom_stable(page)
        html = await _content(page)
        return html, page.url, detect_block(None, html)

    return _run(_with_page(work, headless, proxy, prof, url_autorisee=url_autorisee))


def fetch_pages(urls: list[str],
                headless: Any = None,
                proxy: Optional[str] = None,
                delai: tuple[float, float] = (3.0, 6.0),
                timeout: int = 45,
                profil: Optional[str] = None,
                anti_bot: bool = False,
                pause_429: tuple[float, float] = (45.0, 60.0),
                url_autorisee: Optional[Callable[[str], bool]] = None) -> dict[str, dict]:
    """Charge plusieurs URLs, UNE PAR UNE, dans une même session Camoufox.

    profil    : nom d'un profil persistant ("emploi" garde le cookie Cloudflare) ; None = aucun
    anti_bot  : True = attend / résout les challenges (Cloudflare) sur chaque page
    pause_429 : sur HTTP 429, pause puis UN nouvel essai ; si 429 persiste, on s'arrête.

    Retourne {url: {"status": int, "html": str, "blocked": vendeur|None}}.
    """
    async def work(page):
        sortie: dict[str, dict] = {}
        for i, u in enumerate(urls):
            if i:
                await asyncio.sleep(random.uniform(*delai))  # courtoisie
            statut, html, bloque = 0, "", None
            for tentative in (1, 2):
                try:
                    if anti_bot:
                        r = await _drive_and_wait(page, u, [], 90, timeout)
                        statut, html, bloque = r.status, r.html, r.block_reason
                    else:
                        resp = await page.goto(u, wait_until="domcontentloaded", timeout=timeout * 1000)
                        statut = resp.status if resp else 0
                        html, bloque = await _content(page), None
                except Exception as e:
                    journal.warning("[camoufox] Chargement échoué %s : %s: %s",
                                    u, type(e).__name__, str(e)[:120])
                    statut, html, bloque = 0, "", None
                    break
                if statut == 429 and tentative == 1:
                    attente = random.uniform(*pause_429)
                    journal.info("[camoufox] HTTP 429 : pause de %d s puis nouvel essai.", int(attente))
                    await asyncio.sleep(attente)
                    continue
                break
            sortie[u] = {"status": statut, "html": html, "blocked": bloque}
            if statut == 429:
                journal.warning("[camoufox] HTTP 429 persistant sur %s : arrêt.", u)
                break
            if bloque:
                journal.warning("[camoufox] Page bloquée (%s) : %s — arrêt.", bloque, u)
                break
        return sortie

    return _run(_with_page(work, headless, proxy, _profile_dir(profil) if profil else None, url_autorisee=url_autorisee))


def linkedin_profile_ready() -> bool:
    """True si le profil LinkedIn existe et n'est pas vide (connexion déjà faite)."""
    p = _profile_dir("linkedin")
    if not p:
        return False
    d = Path(p)
    return d.is_dir() and any(d.iterdir())


def linkedin_login(attente_max: int = 300) -> bool:
    """Ouvre LinkedIn en fenêtre visible : connectez-vous À LA MAIN (compte jetable conseillé).

    La session est sauvegardée dans le profil persistant data/camoufox_profile/linkedin :
    plus besoin de copier le cookie li_at depuis votre navigateur.
    Retourne True si la page /feed est atteinte.
    """
    prof = _profile_dir("linkedin")
    if not prof:
        raise RuntimeError("Profil persistant désactivé (CAMOUFOX_PROFILE_DIR=none).")

    async def work(page) -> bool:
        await page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded",
                        timeout=60_000)
        fin = time.monotonic() + attente_max
        while time.monotonic() < fin:
            await asyncio.sleep(2)
            with suppress(Exception):
                if "/feed" in page.url:
                    await asyncio.sleep(6)  # laisse le temps d'écrire les cookies dans le profil
                    return True
        return False

    return bool(_run(_with_page(work, False, None, prof)))


def is_available() -> bool:
    """Vérifie si Camoufox est installé."""
    try:
        import camoufox  # noqa: F401
        return True
    except ImportError:
        return False


# ─────────────────────────────────────────────────────────────────────────────
# CLI : test et "warmup" du profil Cloudflare
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(asctime)s │ %(levelname)s │ %(message)s")
    ap = argparse.ArgumentParser(description="Test Camoufox / warmup du profil Cloudflare")
    ap.add_argument("--url", default="https://www.emploi.ma/")
    ap.add_argument("--warmup", action="store_true",
                    help="fenêtre visible, 4 min pour résoudre Cloudflare à la main")
    ap.add_argument("--linkedin-login", action="store_true",
                    help="fenêtre visible : connectez-vous à LinkedIn, la session est gardée dans le profil")
    args = ap.parse_args()

    if args.linkedin_login:
        print("\n🦊 Une fenêtre Firefox va s'ouvrir sur LinkedIn. Connectez-vous (et validez une "
              "éventuelle vérification). Attendez d'arriver sur votre fil d'actualité, "
              "sans fermer la fenêtre. 5 minutes maximum.\n")
        ok_login = linkedin_login()
        print("✅ Connexion enregistrée dans le profil." if ok_login
              else "❌ Connexion non détectée (le fil d'actualité n'a pas été atteint).")
        print(f"Profil : {_profile_dir('linkedin')}")
        sys.exit(0 if ok_login else 1)

    if args.warmup:
        print("\n🦊 WARMUP : une fenêtre Firefox va s'ouvrir. Si une case Cloudflare apparaît, "
              "cliquez dessus. Ne fermez pas la fenêtre.\n")
        page_html = fetch_html(args.url, headless=False, challenge_timeout=240)
    else:
        page_html = fetch_html(args.url)

    bloc = detect_block(None, page_html)
    if len(page_html) < 500:
        bloc = "empty_page (la page n'a pas chargé)"
    print(f"\n{'=' * 60}")
    print(f"Longueur : {len(page_html):,} caractères")
    print(f"Bloqué   : {bloc}   (None = page propre ✅)")
    print(f"Titre    : {_title(page_html)!r}")
    print(f"Profil   : {_profile_dir('emploi')}")
    print(f"{'=' * 60}")