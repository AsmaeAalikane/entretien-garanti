"""Client LLM unique du projet « Entretien Garanti » (interrupteur de fournisseur).

À quoi sert ce module : c'est la seule porte d'entrée vers un modèle de langage.
Les autres modules appellent toujours ``generer_json()`` et reçoivent toujours
un objet Pydantic validé, quel que soit le fournisseur choisi.

Fournisseur choisi par la variable d'environnement ``LLM_PROVIDER`` :
- ``ollama`` (par défaut) : modèle local, privé, lent sur CPU ;
- ``gemini`` : API Gemini (niveau gratuit), rapide, NON privé :
  réservé aux CV fictifs, et refusé si ``APP_ENV`` n'est pas ``dev`` ou ``demo`` ;
- ``test`` : aucun modèle, renvoie un JSON fixe et valide, sans réseau.

Règles de sécurité appliquées ici :
- la configuration est lue uniquement avec ``os.environ`` (ce module ne lit
  jamais le fichier ``.env`` : c'est l'application qui le charge) ;
- la clé Gemini est envoyée dans un en-tête HTTP, jamais dans l'URL ;
- les journaux ne contiennent jamais le texte d'un CV, une donnée personnelle
  ou une clé : seulement fournisseur, modèle, durée, tokens, tentatives ;
- pseudonymisation (activée par défaut, Ollama comme Gemini) : nom, e-mail, téléphone
  et liens sont remplacés par [NOM], [EMAIL]… avant l'envoi, puis remis dans la réponse
  sur notre machine (``services/pseudonymisation.py``) ;
- rien ne s'exécute à l'import du module.

Comportements utiles :
- au premier appel du processus, le mode actif est annoncé dans le journal
  (« mode actif : ollama (valeur par défaut) » si LLM_PROVIDER n'est pas défini) ;
- Gemini : après une erreur HTTP 503 (service surchargé), 2 réessais
  automatiques au plus, avec des pauses croissantes ; jamais pour une autre erreur ;
- ``generer_json(..., nom_prompt=..., controles=...)`` : choix du prompt
  (défaut ``cv_extraction_v2``) et contrôles côté code (``controles_profil``, activés par défaut).

Documentation : docs/ia/llm-client.md
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError

journal = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

DOSSIER_PROMPTS = Path(__file__).resolve().parent / "prompts"
DOSSIER_FIXTURES = Path(__file__).resolve().parent / "llm_fixtures"

# Réponses fixes du mode « test » : nom du modèle Pydantic -> fichier JSON fictif.
FIXTURES_TEST = {
    "ProfilCV": "profil_cv_test.json",
    "LettreMotivationGeneree": "lettre_test.json",
    "AdaptationCV": "adaptation_cv_test.json",
}

FOURNISSEURS = ("ollama", "gemini", "test")
ENVIRONNEMENTS_GEMINI = ("dev", "demo")

# Valeurs par défaut (voir docs/ia/llm-client.md).
DEFAUTS = {
    "LLM_PROVIDER": "ollama",
    "LLM_MODELE": "qwen3.5:4b",
    "OLLAMA_HOST_URL": "http://localhost:11434",
    "LLM_TEMPERATURE": "0",
    # 8192 : prompt d'extraction ~2 200 tokens + CV + réponse ~1 000 tokens
    # (mesuré au benchmark), avec une marge pour un CV plus long.
    "LLM_NUM_CTX": "8192",
    "LLM_TIMEOUT_S": "600",
    "LLM_MAX_OUTPUT_TOKENS": "2048",
    "LLM_CACHE_ENABLED": "true",
    "LLM_CACHE_TTL_S": "3600",
    "LLM_CACHE_MAX_SIZE": "256",
    "LLM_MAX_CONCURRENCY": "2",
    "GEMINI_MODELE": "gemini-3.5-flash-lite",
    "APP_ENV": "prod",
}

MODELES_PAR_TACHE = {
    "extraction_cv": ("LLM_MODELE_EXTRACTION_CV", "GEMINI_MODELE_EXTRACTION_CV"),
    "offre": ("LLM_MODELE_OFFRE", "GEMINI_MODELE_OFFRE"),
    "document": ("LLM_MODELE_DOCUMENT", "GEMINI_MODELE_DOCUMENT"),
}

URL_GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent"

# Réessais automatiques de Gemini, seulement pour l'erreur HTTP 503 (service
# surchargé, fréquente pendant les tests) : 2 réessais, pauses croissantes.
PAUSES_REESSAI_503_S = (2, 5)

# Le mode actif est annoncé une seule fois par processus (premier appel).
_mode_annonce = False

# Placeholders acceptés dans les instructions (le texte y est inséré).
PLACEHOLDERS = ("{{TEXTE_CV}}", "{{TEXTE}}")


# --------------------------------------------------------------------------
# Erreurs
# --------------------------------------------------------------------------

class ErreurLLM(Exception):
    """Erreur de base du client LLM. Le message est en français et sans secret."""


class ErreurConfiguration(ErreurLLM):
    """Variable d'environnement absente ou invalide."""


class ErreurModeInterdit(ErreurLLM):
    """Le mode demandé est interdit dans cet environnement (garde-fou Gemini)."""


class ErreurDelai(ErreurLLM):
    """Le modèle n'a pas répondu dans le délai maximal."""


class ErreurFournisseur(ErreurLLM):
    """Le fournisseur est injoignable ou a renvoyé une erreur HTTP.

    ``code_http`` vaut le code HTTP (ex. 503) quand il y en a un, sinon ``None``.
    """

    def __init__(self, message: str, code_http: Optional[int] = None):
        super().__init__(message)
        self.code_http = code_http


class ErreurSortieInvalide(ErreurLLM):
    """La réponse du modèle reste invalide après une nouvelle tentative."""


# --------------------------------------------------------------------------
# Résultat
# --------------------------------------------------------------------------

@dataclass
class ResultatLLM:
    """Objet validé et informations de mesure (aucune donnée personnelle)."""

    objet: BaseModel
    fournisseur: str
    modele: str
    duree_s: float
    tentatives: int
    tokens_prompt: Optional[int] = None
    tokens_generes: Optional[int] = None
    # Corrections des contrôles côté code (champ et nature, jamais de valeur du CV).
    corrections: list[dict] = field(default_factory=list)
    requetes_http: int = 0
    cache_hit: bool = False
    cache_miss: bool = True
    cout_estime_usd: Optional[float] = None
    duree_ms: int = 0


@dataclass
class _Reponse:
    """Réponse brute d'un appel (usage interne)."""

    texte: str
    tokens_prompt: Optional[int] = None
    tokens_generes: Optional[int] = None
    requetes_http: int = 1


# Cache exact, borné et éphémère au processus. La clé est un hash des entrées
# originales et de la configuration ; aucun texte de CV n'est conservé comme clé.
_cache_llm: OrderedDict[str, tuple[float, ResultatLLM]] = OrderedDict()
_cache_llm_lock = threading.Lock()
_limiteurs_concurrence: dict[int, threading.BoundedSemaphore] = {}
_limiteurs_concurrence_lock = threading.Lock()


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------

def _env(nom: str) -> str:
    """Valeur d'une variable d'environnement, ou sa valeur par défaut."""
    valeur = os.environ.get(nom, "").strip()
    return valeur if valeur else DEFAUTS.get(nom, "")


def _env_nombre(nom: str, type_: type) -> Any:
    """Variable numérique, avec un message clair si la valeur est invalide."""
    brut = _env(nom)
    try:
        return type_(brut)
    except ValueError:
        raise ErreurConfiguration(
            f"La variable {nom} doit être un nombre (valeur actuelle invalide)."
        ) from None


def _env_booleen(nom: str) -> bool:
    valeur = _env(nom).lower()
    if valeur in ("1", "true", "yes", "on"):
        return True
    if valeur in ("0", "false", "no", "off"):
        return False
    raise ErreurConfiguration(f"La variable {nom} doit être un booléen.")


def _modele_pour_tache(fournisseur: str, tache: str) -> str:
    """Choisit un modèle propre à la tâche, ou conserve le modèle historique."""
    if tache not in MODELES_PAR_TACHE:
        raise ErreurConfiguration(
            f"Tâche LLM inconnue : '{tache}'. Valeurs possibles : "
            f"{', '.join(MODELES_PAR_TACHE)}."
        )
    env_tache = MODELES_PAR_TACHE[tache][1 if fournisseur == "gemini" else 0]
    env_defaut = "GEMINI_MODELE" if fournisseur == "gemini" else "LLM_MODELE"
    return _env(env_tache) or _env(env_defaut)


def _limiteur_concurrence() -> threading.BoundedSemaphore:
    maximum = _env_nombre("LLM_MAX_CONCURRENCY", int)
    if maximum < 1:
        raise ErreurConfiguration("La variable LLM_MAX_CONCURRENCY doit être supérieure à zéro.")
    with _limiteurs_concurrence_lock:
        return _limiteurs_concurrence.setdefault(maximum, threading.BoundedSemaphore(maximum))


def vider_cache_llm() -> None:
    """Vide le cache LLM en mémoire (utile lors d'une mise à jour de prompt)."""
    with _cache_llm_lock:
        _cache_llm.clear()


def _cache_active() -> bool:
    return _env_booleen("LLM_CACHE_ENABLED")


def _cle_cache_llm(
    *,
    fournisseur: str,
    modele: str,
    tache: str,
    instructions: str,
    texte: str,
    schema: dict,
    variables: Optional[Mapping[str, str]],
    temperature: float,
    max_output_tokens: int,
    controles: bool,
    pseudonymiser: bool,
    noms_connus: tuple[str, ...],
) -> str:
    empreinte = {
        "fournisseur": fournisseur,
        "modele": modele,
        "tache": tache,
        "instructions": instructions,
        "texte": texte,
        "schema": schema,
        "variables": dict(variables or {}),
        "temperature": temperature,
        "max_output_tokens": max_output_tokens,
        "controles": controles,
        "pseudonymiser": pseudonymiser,
        "noms_connus": noms_connus,
    }
    serialise = json.dumps(empreinte, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialise.encode("utf-8")).hexdigest()


def _cache_lire(cle: str) -> Optional[ResultatLLM]:
    if not _cache_active():
        return None
    ttl_s = _env_nombre("LLM_CACHE_TTL_S", float)
    if ttl_s <= 0:
        return None
    taille_max = _env_nombre("LLM_CACHE_MAX_SIZE", int)
    if taille_max <= 0:
        raise ErreurConfiguration("La variable LLM_CACHE_MAX_SIZE doit être supérieure à zéro.")
    maintenant = time.monotonic()
    with _cache_llm_lock:
        entree = _cache_llm.get(cle)
        if entree is None:
            return None
        expire, resultat = entree
        if expire <= maintenant:
            del _cache_llm[cle]
            journal.info("LLM cache: expiration")
            return None
        _cache_llm.move_to_end(cle)
        return copy.deepcopy(resultat)


def _cache_ecrire(cle: str, resultat: ResultatLLM) -> None:
    if not _cache_active():
        return
    ttl_s = _env_nombre("LLM_CACHE_TTL_S", float)
    taille_max = _env_nombre("LLM_CACHE_MAX_SIZE", int)
    if ttl_s <= 0:
        return
    if taille_max <= 0:
        raise ErreurConfiguration("La variable LLM_CACHE_MAX_SIZE doit être supérieure à zéro.")
    expire = time.monotonic() + ttl_s
    with _cache_llm_lock:
        _cache_llm[cle] = (expire, copy.deepcopy(resultat))
        _cache_llm.move_to_end(cle)
        while len(_cache_llm) > taille_max:
            _cache_llm.popitem(last=False)


def _cout_estime_usd(
    fournisseur: str,
    tokens_prompt: Optional[int],
    tokens_generes: Optional[int],
) -> Optional[float]:
    """Estime le coût API si les tarifs sont configurés ; Ollama/test ne sont pas facturés."""
    if fournisseur in ("ollama", "test"):
        return 0.0
    if tokens_prompt is None or tokens_generes is None:
        return None
    entree = os.environ.get("LLM_COST_INPUT_USD_PER_1M", "").strip()
    sortie = os.environ.get("LLM_COST_OUTPUT_USD_PER_1M", "").strip()
    if not entree or not sortie:
        return None
    try:
        taux_entree, taux_sortie = float(entree), float(sortie)
    except ValueError:
        raise ErreurConfiguration(
            "LLM_COST_INPUT_USD_PER_1M et LLM_COST_OUTPUT_USD_PER_1M doivent être numériques."
        ) from None
    if taux_entree < 0 or taux_sortie < 0:
        raise ErreurConfiguration("Les tarifs LLM configurés ne peuvent pas être négatifs.")
    return round(
        (tokens_prompt * taux_entree + tokens_generes * taux_sortie) / 1_000_000,
        8,
    )


def _valider_tarifs_cout(fournisseur: str) -> None:
    """Valide les tarifs renseignés avant de lancer un appel facturable."""
    if fournisseur != "gemini":
        return
    for nom in ("LLM_COST_INPUT_USD_PER_1M", "LLM_COST_OUTPUT_USD_PER_1M"):
        valeur = os.environ.get(nom, "").strip()
        if not valeur:
            continue
        try:
            taux = float(valeur)
        except ValueError:
            raise ErreurConfiguration(f"La variable {nom} doit être numérique.") from None
        if taux < 0:
            raise ErreurConfiguration(f"La variable {nom} ne peut pas être négative.")


def fournisseur_actif() -> str:
    """Nom du mode actif : 'ollama', 'gemini' ou 'test'. Ne contient aucun secret.

    Utile par exemple pour afficher un bandeau « Mode démo : données fictives ».
    """
    fournisseur = _env("LLM_PROVIDER").lower()
    if fournisseur not in FOURNISSEURS:
        raise ErreurConfiguration(
            f"LLM_PROVIDER='{fournisseur}' est inconnu. "
            f"Valeurs possibles : {', '.join(FOURNISSEURS)}."
        )
    return fournisseur


def _verifier_garde_fou_gemini() -> None:
    """Gemini est refusé hors des environnements dev et demo."""
    app_env = _env("APP_ENV").lower()
    if app_env not in ENVIRONNEMENTS_GEMINI:
        raise ErreurModeInterdit(
            f"Le mode gemini est interdit quand APP_ENV='{app_env}'. "
            "Gemini (niveau gratuit) est réservé aux données fictives : "
            "mettre APP_ENV=dev ou APP_ENV=demo, et n'utiliser que des CV fictifs."
        )


# --------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------

def charger_prompt(nom: str) -> str:
    """Lit un fichier de prompts/ (ex. 'cv_extraction_v1.txt' ou 'cv_extraction_v1').

    Seul un nom de fichier simple est accepté (pas de chemin).
    """
    if not nom or "/" in nom or "\\" in nom or ".." in nom:
        raise ErreurConfiguration("Nom de prompt invalide : donner seulement un nom de fichier.")
    if not nom.endswith(".txt"):
        nom += ".txt"
    chemin = DOSSIER_PROMPTS / nom
    if not chemin.is_file():
        raise ErreurConfiguration(f"Prompt introuvable : {nom} (dossier services/prompts/).")
    return chemin.read_text(encoding="utf-8")


def _remplacer_en_une_passe(instructions: str, variables: Mapping[str, str]) -> str:
    """Remplace les placeholders en une seule passe sans réinterpréter les données injectées."""
    if not variables:
        return instructions
    cles = sorted(variables.keys(), key=len, reverse=True)
    motif = re.compile("|".join(re.escape(cle) for cle in cles))
    return motif.sub(lambda m: str(variables[m.group(0)]), instructions)


def _construire_prompt(
    instructions: str,
    texte: str,
    variables: Optional[Mapping[str, str]] = None,
) -> str:
    """Insère les variables nommées et/ou le texte en une seule passe."""
    remplacements: dict[str, str] = dict(variables or {})
    a_placeholder_texte = any(marque in instructions for marque in PLACEHOLDERS)
    if a_placeholder_texte:
        for marque in PLACEHOLDERS:
            if marque in instructions and marque not in remplacements:
                remplacements[marque] = texte
    resultat = _remplacer_en_une_passe(instructions, remplacements)
    if not a_placeholder_texte and texte:
        return f"{resultat}\n\n{texte}"
    return resultat


# --------------------------------------------------------------------------
# HTTP (bibliothèque standard uniquement)
# --------------------------------------------------------------------------

def _post_json(url: str, corps: dict, entetes: dict, delai_s: float, nom: str) -> dict:
    """POST JSON avec délai maximal. Les messages d'erreur ne contiennent aucun secret."""
    requete = urllib.request.Request(
        url,
        data=json.dumps(corps).encode("utf-8"),
        headers={"Content-Type": "application/json", **entetes},
        method="POST",
    )
    try:
        with urllib.request.urlopen(requete, timeout=delai_s) as reponse:
            return json.loads(reponse.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ErreurFournisseur(
            f"{nom} a renvoyé une erreur HTTP {exc.code}{_detail_erreur(exc)}.",
            code_http=exc.code,
        ) from None
    except (TimeoutError, socket.timeout):
        raise ErreurDelai(f"{nom} n'a pas répondu en {delai_s:.0f} s (LLM_TIMEOUT_S).") from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise ErreurDelai(f"{nom} n'a pas répondu en {delai_s:.0f} s (LLM_TIMEOUT_S).") from None
        raise ErreurFournisseur(f"{nom} est injoignable. Vérifier qu'il est lancé et joignable.") from None
    except json.JSONDecodeError:
        raise ErreurFournisseur(f"{nom} a renvoyé une réponse qui n'est pas du JSON.") from None


def _detail_erreur(exc: urllib.error.HTTPError) -> str:
    """Court détail lisible (statut de l'API), sans recopier la requête."""
    try:
        corps = json.loads(exc.read().decode("utf-8"))
    except Exception:  # corps illisible : pas de détail
        return ""
    erreur = corps.get("error")
    if isinstance(erreur, dict):  # format Gemini : {"error": {"status": ...}}
        statut = erreur.get("status")
        return f" ({statut})" if statut else ""
    if isinstance(erreur, str):  # format Ollama : {"error": "message"}
        return f" ({erreur[:150]})"
    return ""


# --------------------------------------------------------------------------
# Mode Ollama
# --------------------------------------------------------------------------

_capacites_ollama: dict[str, bool] = {}


def _ollama_supporte_reflexion(hote: str, modele: str, delai_s: float) -> bool:
    """Vrai si le modèle a le mode réflexion (lu une fois avec /api/show)."""
    if modele not in _capacites_ollama:
        info = _post_json(f"{hote}/api/show", {"model": modele}, {}, min(delai_s, 60), "Ollama")
        _capacites_ollama[modele] = "thinking" in (info.get("capabilities") or [])
    return _capacites_ollama[modele]


def _appel_ollama(
    messages: list[dict],
    schema: dict,
    modele: str,
    delai_s: float,
    temperature: float,
) -> _Reponse:
    hote = _env("OLLAMA_HOST_URL").rstrip("/")
    corps = {
        "model": modele,
        "messages": messages,
        "stream": False,
        "format": schema,
        "options": {
            "temperature": temperature,
            "num_ctx": _env_nombre("LLM_NUM_CTX", int),
            "num_predict": _env_nombre("LLM_MAX_OUTPUT_TOKENS", int),
        },
        "keep_alive": "10m",
    }
    # think=false seulement si le modèle a ce mode (sinon Ollama peut refuser).
    if _ollama_supporte_reflexion(hote, modele, delai_s):
        corps["think"] = False
    rep = _post_json(f"{hote}/api/chat", corps, {}, delai_s, "Ollama")
    return _Reponse(
        texte=(rep.get("message") or {}).get("content", ""),
        tokens_prompt=rep.get("prompt_eval_count"),
        tokens_generes=rep.get("eval_count"),
    )


# --------------------------------------------------------------------------
# Mode Gemini
# --------------------------------------------------------------------------

# Mots-clés retirés du schéma pour Gemini (non pris en charge ou inutiles).
_CLES_RETIREES_GEMINI = {"pattern", "default", "examples", "title", "$defs"}


def schema_pour_gemini(schema: dict) -> dict:
    """Adapte un schéma Pydantic aux limites documentées de Gemini.

    - les ``$ref`` sont remplacés par leur définition (pas de récursion ici) ;
    - ``anyOf [X, null]`` devient ``X`` avec ``type: [type, "null"]`` ;
    - ``pattern``, ``default``, ``examples``, ``title`` sont retirés ;
    - toutes les propriétés deviennent obligatoires (``required``) : sans cela,
      Gemini omet la plupart des champs (constaté au test). Comme elles
      acceptent ``null`` ou ``[]``, rien n'oblige le modèle à inventer.
    Les règles retirées (ex. format des dates) restent contrôlées par Pydantic.
    """
    definitions = schema.get("$defs", {})

    def adapter(noeud: Any) -> Any:
        if isinstance(noeud, list):
            return [adapter(x) for x in noeud]
        if not isinstance(noeud, dict):
            return noeud
        if "$ref" in noeud:
            nom = noeud["$ref"].split("/")[-1]
            return adapter(copy.deepcopy(definitions[nom]))
        if "anyOf" in noeud:
            options = [o for o in noeud["anyOf"] if o.get("type") != "null"]
            accepte_null = len(options) < len(noeud["anyOf"])
            if len(options) == 1:
                fusion = adapter(options[0])
                if accepte_null:
                    type_ = fusion.get("type")
                    if isinstance(type_, str):
                        fusion["type"] = [type_, "null"]
                    if "enum" in fusion and None not in fusion["enum"]:
                        fusion["enum"] = fusion["enum"] + [None]
                if noeud.get("description") and "description" not in fusion:
                    fusion["description"] = noeud["description"]
                return fusion
        resultat = {
            cle: adapter(val)
            for cle, val in noeud.items()
            if cle not in _CLES_RETIREES_GEMINI
        }
        if isinstance(resultat.get("properties"), dict):
            resultat["required"] = list(resultat["properties"])
        return resultat

    return adapter(schema)


def _post_gemini_avec_reessais(
    url: str, corps: dict, cle: str, delai_s: float, modele: str
) -> tuple[dict, int]:
    """Appel Gemini, réessayé seulement après une erreur HTTP 503 (service surchargé).

    Au plus 2 réessais, après des pauses croissantes (PAUSES_REESSAI_503_S).
    Toute autre erreur (400, 401, 429, délai…) est renvoyée tout de suite.
    """
    for numero, pause in enumerate((*PAUSES_REESSAI_503_S, None), start=1):
        try:
            return _post_json(url, corps, {"x-goog-api-key": cle}, delai_s, "Gemini"), numero
        except ErreurFournisseur as exc:
            if exc.code_http != 503 or pause is None:
                raise
            journal.warning(
                "LLM gemini/%s : erreur 503 (service surchargé), réessai %s/%s dans %s s",
                modele, numero, len(PAUSES_REESSAI_503_S), pause,
            )
            time.sleep(pause)
    raise ErreurFournisseur("Gemini : aucun appel effectué.")  # liste de pauses vide


def _appel_gemini(
    messages: list[dict],
    schema: dict,
    modele: str,
    delai_s: float,
    temperature: float,
) -> _Reponse:
    cle = os.environ.get("GEMINI_API_KEY", "").strip()
    if not cle:
        raise ErreurConfiguration(
            "Mode gemini : la variable GEMINI_API_KEY est absente ou vide. "
            "L'ajouter dans son propre fichier .env (jamais dans le dépôt)."
        )
    # Rôles Gemini : "user" et "model".
    contenus = [
        {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
        for m in messages
    ]
    corps = {
        "contents": contenus,
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": _env_nombre("LLM_MAX_OUTPUT_TOKENS", int),
            "responseFormat": {
                "text": {"mimeType": "APPLICATION_JSON", "schema": schema_pour_gemini(schema)}
            },
            # « minimal » : niveau de réflexion le plus bas proposé pour les modèles Flash-Lite.
            "thinkingConfig": {"thinkingLevel": "minimal"},
        },
    }
    rep, requetes_http = _post_gemini_avec_reessais(
        URL_GEMINI.format(modele=modele), corps, cle, delai_s, modele
    )
    try:
        parties = rep["candidates"][0]["content"]["parts"]
        texte = "".join(p.get("text", "") for p in parties if not p.get("thought"))
    except (KeyError, IndexError, TypeError):
        raison = (rep.get("candidates") or [{}])[0].get("finishReason", "inconnue")
        raise ErreurFournisseur(f"Gemini n'a renvoyé aucun texte (raison : {raison}).") from None
    usage = rep.get("usageMetadata") or {}
    return _Reponse(
        texte=texte,
        tokens_prompt=usage.get("promptTokenCount"),
        tokens_generes=usage.get("candidatesTokenCount"),
        requetes_http=requetes_http,
    )


# --------------------------------------------------------------------------
# Mode test
# --------------------------------------------------------------------------

def _reponse_test(modele_pydantic: Type[BaseModel]) -> _Reponse:
    """JSON fixe et fictif, sans réseau."""
    fichier = FIXTURES_TEST.get(modele_pydantic.__name__)
    if fichier:
        return _Reponse(texte=(DOSSIER_FIXTURES / fichier).read_text(encoding="utf-8"))
    try:  # modèle dont tous les champs sont optionnels : objet vide valide
        return _Reponse(texte=modele_pydantic().model_dump_json())
    except ValidationError:
        raise ErreurConfiguration(
            f"Mode test : aucune réponse fixe prévue pour {modele_pydantic.__name__} "
            "(ajouter un fichier dans services/llm_fixtures/)."
        ) from None


# --------------------------------------------------------------------------
# Fonction principale
# --------------------------------------------------------------------------

def _annoncer_mode(fournisseur: str) -> None:
    """Écrit « mode actif : … » une seule fois par processus (aucun secret, aucun CV).

    Si LLM_PROVIDER n'est pas défini, le message est un avertissement
    (« valeur par défaut ») : il s'affiche même sans configuration des journaux.
    """
    global _mode_annonce
    if _mode_annonce:
        return
    _mode_annonce = True
    if os.environ.get("LLM_PROVIDER", "").strip():
        journal.info("LLM : mode actif : %s", fournisseur)
    else:
        journal.warning("LLM : mode actif : %s (valeur par défaut)", fournisseur)


def generer_json(instructions: Optional[str], texte: str, modele_pydantic: Type[T], *,
                 nom_prompt: str = "cv_extraction_v2", controles: bool = True,
                 pseudonymiser: bool = True, noms_connus: Iterable[str] = (),
                 variables: Optional[Mapping[str, str]] = None,
                 temperature: Optional[float] = None,
                 tache: str = "extraction_cv") -> ResultatLLM:
    """Envoie instructions + texte au fournisseur actif et renvoie un objet validé.

    - ``instructions`` : le prompt ; si ``None``, il est lu dans ``prompts/<nom_prompt>.txt`` ;
      le texte remplace ``{{TEXTE_CV}}`` ou ``{{TEXTE}}``, sinon il est ajouté à la fin ;
    - ``texte`` : le texte à traiter (ex. texte du CV, jamais journalisé) ;
    - ``modele_pydantic`` : la classe attendue (ex. ``ProfilCV``) ;
    - ``nom_prompt`` : prompt utilisé si ``instructions`` vaut ``None``
      (défaut ``cv_extraction_v2`` ; ``cv_extraction_v1`` reste disponible) ;
    - ``controles`` (défaut vrai) : appliqués seulement si la sortie est un ``ProfilCV``,
      jamais en mode ``test`` ; ``controles=False`` pour les désactiver ;
    - ``pseudonymiser`` (défaut vrai) : le texte est masqué avant l'envoi et la réponse
      restaurée avant les contrôles, qui lisent le texte d'origine ; ``noms_connus`` :
      noms à masquer en plus du nom détecté (ex. nom du compte).
    - ``tache`` : route de modèle facultative (extraction_cv, offre ou document) ;
      sans modèle dédié, le modèle historique ``LLM_MODELE`` / ``GEMINI_MODELE`` est utilisé.

    Si la réponse est invalide, une seule nouvelle tentative est faite avec
    l'erreur de validation ; ensuite ``ErreurSortieInvalide``.
    """
    fournisseur = fournisseur_actif()
    _annoncer_mode(fournisseur)
    debut = time.perf_counter()
    if tache not in MODELES_PAR_TACHE:
        raise ErreurConfiguration(
            f"Tâche LLM inconnue : '{tache}'. Valeurs possibles : "
            f"{', '.join(MODELES_PAR_TACHE)}."
        )
    noms_connus = tuple(noms_connus)
    if instructions is None:
        instructions = charger_prompt(nom_prompt)

    if fournisseur == "gemini":
        _verifier_garde_fou_gemini()
        modele, appel = _modele_pour_tache(fournisseur, tache), _appel_gemini
    elif fournisseur == "test":
        modele, appel = "fixture", None
    else:
        modele, appel = _modele_pour_tache(fournisseur, tache), _appel_ollama

    temp_effective = float(temperature) if temperature is not None else _env_nombre("LLM_TEMPERATURE", float)
    max_output_tokens = _env_nombre("LLM_MAX_OUTPUT_TOKENS", int)
    if max_output_tokens < 1:
        raise ErreurConfiguration("La variable LLM_MAX_OUTPUT_TOKENS doit être supérieure à zéro.")
    schema = modele_pydantic.model_json_schema()
    # schema_version est rempli par le code, jamais par le modèle (règle 10).
    schema.get("properties", {}).pop("schema_version", None)
    cle_cache = _cle_cache_llm(
        fournisseur=fournisseur,
        modele=modele,
        tache=tache,
        instructions=instructions,
        texte=texte,
        schema=schema,
        variables=variables,
        temperature=temp_effective,
        max_output_tokens=max_output_tokens,
        controles=controles,
        pseudonymiser=pseudonymiser,
        noms_connus=noms_connus,
    )
    resultat_cache = _cache_lire(cle_cache)
    if resultat_cache is not None:
        duree_cache_s = time.perf_counter() - debut
        resultat_cache.duree_s = round(duree_cache_s, 2)
        resultat_cache.duree_ms = round(duree_cache_s * 1000)
        resultat_cache.tentatives = 0
        resultat_cache.tokens_prompt = None
        resultat_cache.tokens_generes = None
        resultat_cache.requetes_http = 0
        resultat_cache.cache_hit = True
        resultat_cache.cache_miss = False
        resultat_cache.cout_estime_usd = 0.0
        journal.info(
            "LLM %s/%s : cache=HIT, latence_ms=%s, tentatives=0, coût_estimé_usd=0",
            fournisseur, modele, resultat_cache.duree_ms,
        )
        return resultat_cache

    _valider_tarifs_cout(fournisseur)
    if fournisseur == "test":
        rep = _reponse_test(modele_pydantic)
        rep.requetes_http = 0
        objet = modele_pydantic.model_validate_json(rep.texte)
        resultat = _terminer(objet, fournisseur, modele, debut, 1, rep)
        _cache_ecrire(cle_cache, resultat)
        return resultat

    delai_s = _env_nombre("LLM_TIMEOUT_S", float)
    texte_envoye, table = texte, {}
    if pseudonymiser:
        from app.services.pseudonymisation import masquer
        texte_envoye, table = masquer(texte, noms_connus)
        journal.info("LLM : %d valeur(s) personnelle(s) masquée(s) avant l'envoi", len(table))
    messages = [{"role": "user", "content": _construire_prompt(instructions, texte_envoye, variables)}]

    tokens_prompt, tokens_generes, requetes_http_totales = 0, 0, 0
    for tentative in (1, 2):
        limiteur = _limiteur_concurrence()
        if not limiteur.acquire(timeout=delai_s):
            raise ErreurDelai(
                f"Appel LLM non démarré dans le délai de {delai_s:.0f} s "
                "(limite de concurrence atteinte)."
            )
        try:
            rep = appel(messages, schema, modele, delai_s, temp_effective)
        finally:
            limiteur.release()
        tokens_prompt += rep.tokens_prompt or 0
        tokens_generes += rep.tokens_generes or 0
        requetes_http_totales += rep.requetes_http
        try:
            objet = modele_pydantic.model_validate_json(rep.texte)
        except ValidationError as exc:
            if tentative == 2:
                journal.warning("LLM %s/%s : sortie invalide après 2 tentatives", fournisseur, modele)
                raise ErreurSortieInvalide(
                    f"La réponse de {fournisseur} reste invalide après 2 tentatives "
                    f"({exc.error_count()} erreur(s) de validation)."
                ) from None
            # Nouvelle tentative : on renvoie l'erreur (sans valeurs du CV) au modèle.
            erreurs = "; ".join(
                f"{'.'.join(str(p) for p in e['loc'])} : {e['msg']}" for e in exc.errors()[:5]
            )
            messages = messages + [
                {"role": "assistant", "content": rep.texte},
                {"role": "user", "content": (
                    f"Ta réponse n'est pas valide : {erreurs}. "
                    "Corrige-la. Réponds uniquement par le JSON."
                )},
            ]
            continue
        if table:
            from app.services.pseudonymisation import restaurer
            objet = modele_pydantic.model_validate(restaurer(objet.model_dump(), table))
        rep_totale = _Reponse(
            "",
            tokens_prompt or None,
            tokens_generes or None,
            requetes_http=requetes_http_totales,
        )
        corrections: list[dict] = []
        if controles:
            objet, corrections = _appliquer_controles(objet, texte)
        resultat = _terminer(objet, fournisseur, modele, debut, tentative, rep_totale, corrections)
        _cache_ecrire(cle_cache, resultat)
        return resultat
    # La boucle renvoie un résultat ou lève une erreur : aucune autre sortie possible.


def _appliquer_controles(objet: BaseModel, texte: str) -> tuple[BaseModel, list[dict]]:
    """Contrôles côté code, seulement pour un ProfilCV (import tardif : rien à l'import)."""
    from app.schemas.cv import ProfilCV
    from app.services.controles_profil import appliquer_controles

    if not isinstance(objet, ProfilCV):
        return objet, []
    return appliquer_controles(objet, texte)


def _terminer(objet: BaseModel, fournisseur: str, modele: str, debut: float,
              tentatives: int, rep: _Reponse, corrections: Optional[list[dict]] = None) -> ResultatLLM:
    """Construit le résultat et écrit un journal sans aucune donnée personnelle."""
    corrections = corrections or []
    duree = time.perf_counter() - debut
    duree_ms = round(duree * 1000)
    cout = _cout_estime_usd(fournisseur, rep.tokens_prompt, rep.tokens_generes)
    journal.info(
        "LLM %s/%s : latence_ms=%s, tentatives=%s, tokens_prompt=%s, tokens_completion=%s, "
        "coût_estimé_usd=%s, cache=MISS, corrections=%s",
        fournisseur, modele, duree_ms, tentatives, rep.tokens_prompt, rep.tokens_generes,
        cout if cout is not None else "indisponible", len(corrections),
    )
    return ResultatLLM(
        objet=objet, fournisseur=fournisseur, modele=modele, duree_s=round(duree, 2), duree_ms=duree_ms,
        tentatives=tentatives, tokens_prompt=rep.tokens_prompt, tokens_generes=rep.tokens_generes,
        corrections=corrections, requetes_http=rep.requetes_http,
        cout_estime_usd=cout,
    )
