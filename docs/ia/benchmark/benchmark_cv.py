#!/usr/bin/env python3
"""Benchmark de l'extraction de CV par les modèles Ollama locaux.

À quoi sert ce script : comparer plusieurs modèles Ollama sur les 5 CV fictifs
de ``cvs_fictifs/`` et écrire ``resultats.md`` (vitesse, validité du JSON,
contrôle anti-invention, cohérence avec ``attendus.json``).

Utilisation (depuis la racine du dépôt, Ollama lancé) :
    python docs/ia/benchmark/benchmark_cv.py --modeles llama3.2:3b qwen3.5:4b
    python docs/ia/benchmark/benchmark_cv.py --auto-test      # sans modèle

Les modèles sont donnés du plus petit au plus grand : la conclusion retient
le premier qui passe tous les seuils.
Dépendances : Python 3.10+, pydantic 2 (bibliothèque standard pour le HTTP).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Optional

ICI = Path(__file__).resolve().parent
RACINE = ICI.parents[2]
sys.path.insert(0, str(RACINE / "backend"))

from pydantic import ValidationError  # noqa: E402

from app.schemas.cv import ProfilCV, schema_pour_llm  # noqa: E402

FICHIER_PROMPT = RACINE / "backend" / "app" / "services" / "prompts" / "cv_extraction_v1.txt"
DOSSIER_CV = ICI / "cvs_fictifs"
FICHIER_ATTENDUS = DOSSIER_CV / "attendus.json"
FICHIER_REFERENCE = ICI / "exemples" / "cv1_sortie_reference.json"

# Seuils proposés (à confirmer par l'équipe), voir docs/ia/choix-llm.md
SEUIL_VALIDES_1ER_ESSAI = 4      # sur 5 CV
SEUIL_VALIDES_APRES_REESSAI = 5  # sur 5 CV
SEUIL_INVENTIONS_CRITIQUES = 0   # entreprises ou diplômes inventés
SEUIL_MEDIANE_SECONDES = 90.0
SEUIL_CV_SANS_ECART = 4          # sur 5 CV : cohérence avec attendus.json

TEMPERATURE = 0
NUM_CTX_DEFAUT = 8192
TIMEOUT_DEFAUT = 300


# --------------------------------------------------------------------------
# Normalisation et contrôle anti-invention
# --------------------------------------------------------------------------

def normaliser(texte: str) -> str:
    """Minuscules, sans accents, ponctuation remplacée par des espaces.

    Renvoie le texte entouré d'espaces pour faire des recherches « mot entier ».
    """
    texte = unicodedata.normalize("NFKD", texte)
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    texte = re.sub(r"[^a-z0-9]+", " ", texte.lower()).strip()
    return f" {texte} "


def present_dans(texte_normalise: str, valeur: str) -> bool:
    """Vrai si ``valeur`` (normalisée) apparaît en mots entiers dans le texte."""
    v = normaliser(valeur).strip()
    return bool(v) and f" {v} " in texte_normalise


def competences_extraites(profil: dict[str, Any]) -> list[str]:
    """Toutes les compétences du profil (3 catégories + technologies)."""
    valeurs: list[str] = []
    comp = profil.get("competences") or {}
    for cle in ("techniques", "outils", "transversales"):
        valeurs += comp.get(cle) or []
    for exp in profil.get("experiences") or []:
        valeurs += exp.get("technologies") or []
    for projet in profil.get("projets") or []:
        valeurs += projet.get("technologies") or []
    return [v for v in valeurs if isinstance(v, str)]


def controle_invention(profil: dict[str, Any], texte_cv: str) -> dict[str, list[str]]:
    """Liste les valeurs du JSON absentes du texte du CV.

    - ``critiques`` : entreprises et diplômes (seuil : zéro) ;
    - ``competences`` : compétences et technologies (signalées, à revoir).
    """
    t = normaliser(texte_cv)
    critiques = []
    for exp in profil.get("experiences") or []:
        if exp.get("entreprise") and not present_dans(t, exp["entreprise"]):
            critiques.append(f"entreprise: {exp['entreprise']}")
    for form in profil.get("formations") or []:
        if form.get("diplome") and not present_dans(t, form["diplome"]):
            critiques.append(f"diplome: {form['diplome']}")
    competences = sorted({c for c in competences_extraites(profil) if not present_dans(t, c)})
    return {"critiques": critiques, "competences": competences}


# --------------------------------------------------------------------------
# Cohérence avec attendus.json
# --------------------------------------------------------------------------

def lire_chemin(objet: Any, chemin: str) -> tuple[bool, Any]:
    """Lit ``experiences[0].en_cours`` dans un dict. Renvoie (trouvé, valeur)."""
    for morceau in re.findall(r"[^.\[\]]+|\[\d+\]", chemin):
        if morceau.startswith("["):
            i = int(morceau[1:-1])
            if not isinstance(objet, list) or i >= len(objet):
                return False, None
            objet = objet[i]
        else:
            if not isinstance(objet, dict):
                # Parent absent (ex. identite = null) : le champ vaut null.
                return objet is None, None
            objet = objet.get(morceau)
    return True, objet


def valeurs_texte(objet: Any) -> list[str]:
    """Toutes les valeurs texte d'un JSON (sans les clés)."""
    if isinstance(objet, dict):
        return [v for x in objet.values() for v in valeurs_texte(x)]
    if isinstance(objet, list):
        return [v for x in objet for v in valeurs_texte(x)]
    return [str(objet)] if objet is not None else []


def controle_coherence(profil: dict[str, Any], attendu: dict[str, Any]) -> list[str]:
    """Liste des écarts entre le profil extrait et les attendus (vide = OK)."""
    ecarts = []
    for cle in ("experiences", "formations", "langues"):
        n_attendu = attendu.get(f"nb_{cle}")
        n_obtenu = len(profil.get(cle) or [])
        if n_attendu is not None and n_obtenu != n_attendu:
            ecarts.append(f"{cle}: {n_obtenu} au lieu de {n_attendu}")
    for chemin in attendu.get("chemins_null", []):
        trouve, valeur = lire_chemin(profil, chemin)
        if trouve and valeur is not None:
            ecarts.append(f"{chemin} devrait être null")
    for chemin in attendu.get("chemins_vrais", []):
        trouve, valeur = lire_chemin(profil, chemin)
        if valeur is not True:
            ecarts.append(f"{chemin} devrait être true")
    extraites = {normaliser(c) for c in competences_extraites(profil)}
    for interdite in attendu.get("competences_interdites", []):
        if normaliser(interdite) in extraites:
            ecarts.append(f"compétence non citée extraite: {interdite}")
    texte_json = normaliser(" ".join(valeurs_texte(profil)))
    for mot in attendu.get("valeurs_interdites", []):
        if present_dans(texte_json, mot):
            ecarts.append(f"donnée non autorisée extraite: {mot}")
    n_max = attendu.get("nb_competences_max")
    if n_max is not None and len(competences_extraites(profil)) > n_max:
        ecarts.append(f"{len(competences_extraites(profil))} compétences au lieu de {n_max} max")
    return ecarts


# --------------------------------------------------------------------------
# Appels à Ollama
# --------------------------------------------------------------------------

def requete(hote: str, route: str, corps: Optional[dict], timeout: float) -> dict:
    """Appel HTTP JSON vers Ollama (POST si corps, sinon GET)."""
    donnees = json.dumps(corps).encode("utf-8") if corps is not None else None
    req = urllib.request.Request(
        f"{hote}{route}", data=donnees, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as rep:
        return json.loads(rep.read().decode("utf-8"))


def supporte_reflexion(hote: str, modele: str) -> bool:
    """Vrai si le modèle a la capacité « thinking » (d'après /api/show)."""
    info = requete(hote, "/api/show", {"model": modele}, 60)
    return "thinking" in (info.get("capabilities") or [])


def decharger(hote: str, modele: str) -> None:
    """Retire le modèle de la mémoire (keep_alive=0) avant de passer au suivant.

    Sinon deux modèles restent chargés ensemble et se disputent la RAM.
    """
    requete(hote, "/api/generate", {"model": modele, "keep_alive": 0}, 60)


# Variante compacte du schéma (test de vitesse) : champs retirés.
CHAMPS_RETIRES_COMPACT = {
    "racine": ["centres_interet", "certifications"],
    "Experience": ["realisations", "lieu"],
    "Formation": ["lieu"],
}


def schema_compact() -> dict[str, Any]:
    """Schéma pour Ollama sans les champs de CHAMPS_RETIRES_COMPACT."""
    schema = schema_pour_llm()
    for cle in CHAMPS_RETIRES_COMPACT["racine"]:
        schema["properties"].pop(cle, None)
    for definition in ("Experience", "Formation"):
        for cle in CHAMPS_RETIRES_COMPACT[definition]:
            schema["$defs"][definition]["properties"].pop(cle, None)
    schema["$defs"].pop("Certification", None)
    return schema


def _retirer_compact(objet: dict) -> dict:
    """Retire les champs compacts d'un JSON de profil (gabarit ou exemple)."""
    for cle in CHAMPS_RETIRES_COMPACT["racine"]:
        objet.pop(cle, None)
    for liste, definition in (("experiences", "Experience"), ("formations", "Formation")):
        for element in objet.get(liste) or []:
            for cle in CHAMPS_RETIRES_COMPACT[definition]:
                element.pop(cle, None)
    return objet


def prompt_compact(texte: str) -> str:
    """Même prompt, avec gabarit et exemple sans les champs retirés."""
    debut, reste = texte.split("<<<GABARIT", 1)
    gabarit, fin = reste.split("GABARIT>>>", 1)
    gabarit = _retirer_compact(json.loads(gabarit))
    lignes = fin.splitlines()
    for i, ligne in enumerate(lignes):
        if ligne.startswith('{"langue_cv"'):
            lignes[i] = json.dumps(_retirer_compact(json.loads(ligne)), ensure_ascii=False)
    # Une ligne par champ principal : format proche de l'original, sans espaces en plus.
    gabarit_txt = "{\n" + ",\n".join(
        f'  "{cle}": {json.dumps(val, ensure_ascii=False)}' for cle, val in gabarit.items()
    ) + "\n}"
    return debut + "<<<GABARIT\n" + gabarit_txt + "\nGABARIT>>>" + "\n".join(lignes)


def chat(hote: str, modele: str, messages: list, num_ctx: int, timeout: float,
         desactiver_reflexion: bool, schema: Optional[dict] = None) -> dict:
    """Un appel /api/chat non streamé avec sortie JSON forcée par le schéma."""
    corps = {
        "model": modele,
        "messages": messages,
        "stream": False,
        "format": schema or schema_pour_llm(),
        "options": {"temperature": TEMPERATURE, "num_ctx": num_ctx},
        "keep_alive": "15m",
    }
    if desactiver_reflexion:
        corps["think"] = False
    return requete(hote, "/api/chat", corps, timeout)


@dataclass
class Essai:
    """Mesures d'un appel au modèle."""

    duree_s: float = 0.0
    tokens_generes: int = 0
    tokens_par_s: Optional[float] = None
    tokens_prompt: int = 0
    tokens_prompt_caches: Optional[int] = None  # prompt_eval_cached_count
    lecture_prompt_s: Optional[float] = None   # prompt_eval_duration
    generation_s: Optional[float] = None       # eval_duration
    valide: bool = False
    erreur: Optional[str] = None
    contenu: str = ""


@dataclass
class ResultatCV:
    """Résultat d'un CV pour un modèle (1 ou 2 essais)."""

    modele: str
    cv: str
    essais: list[Essai] = field(default_factory=list)
    inventions: dict[str, list[str]] = field(default_factory=dict)
    ecarts: list[str] = field(default_factory=list)

    @property
    def valide_1er(self) -> bool:
        return bool(self.essais) and self.essais[0].valide

    @property
    def valide_final(self) -> bool:
        return bool(self.essais) and self.essais[-1].valide

    @property
    def duree_totale(self) -> float:
        return sum(e.duree_s for e in self.essais)


def mesurer(fonction_appel, messages: list, timeout: float) -> Essai:
    """Exécute un appel et remplit les mesures. Un timeout compte comme un échec."""
    essai = Essai()
    debut = time.perf_counter()
    try:
        rep = fonction_appel(messages)
    except (TimeoutError, urllib.error.URLError, OSError) as exc:
        essai.duree_s = time.perf_counter() - debut
        essai.erreur = f"échec appel ({type(exc).__name__}: {exc})"
        return essai
    essai.duree_s = time.perf_counter() - debut
    if essai.duree_s > timeout:
        essai.erreur = "timeout"
        return essai
    essai.tokens_generes = int(rep.get("eval_count") or 0)
    essai.tokens_prompt = int(rep.get("prompt_eval_count") or 0)
    if rep.get("eval_duration"):
        essai.generation_s = rep["eval_duration"] / 1e9
        essai.tokens_par_s = essai.tokens_generes / essai.generation_s
    if rep.get("prompt_eval_duration"):
        essai.lecture_prompt_s = rep["prompt_eval_duration"] / 1e9
    if "prompt_eval_cached_count" in rep:
        essai.tokens_prompt_caches = int(rep["prompt_eval_cached_count"] or 0)
    essai.contenu = (rep.get("message") or {}).get("content", "")
    try:
        ProfilCV.model_validate_json(essai.contenu)
        essai.valide = True
    except ValidationError as exc:
        essai.erreur = f"JSON invalide ({exc.error_count()} erreur(s)) : {exc.errors()[0]['msg']}"
    return essai


def evaluer_cv(nom_cv: str, texte_cv: str, attendu: dict, fonction_appel,
               timeout: float, modele: str, modele_prompt: Optional[str] = None) -> ResultatCV:
    """Extraction d'un CV avec une nouvelle tentative si le JSON est invalide."""
    modele_prompt = modele_prompt or FICHIER_PROMPT.read_text(encoding="utf-8")
    prompt = modele_prompt.replace("{{TEXTE_CV}}", texte_cv)
    messages = [{"role": "user", "content": prompt}]
    res = ResultatCV(modele=modele, cv=nom_cv)
    res.essais.append(mesurer(fonction_appel, messages, timeout))
    premier = res.essais[0]
    if not premier.valide and premier.erreur != "timeout" and premier.contenu:
        messages = messages + [
            {"role": "assistant", "content": premier.contenu},
            {"role": "user", "content": (
                f"Ta réponse n'est pas valide : {premier.erreur}. "
                "Corrige-la. Réponds uniquement par le JSON."
            )},
        ]
        res.essais.append(mesurer(fonction_appel, messages, timeout))
    if res.valide_final:
        profil = json.loads(res.essais[-1].contenu)
        res.inventions = controle_invention(profil, texte_cv)
        res.ecarts = controle_coherence(profil, attendu)
    return res


# --------------------------------------------------------------------------
# Rapport
# --------------------------------------------------------------------------

def synthese_modele(resultats: list[ResultatCV]) -> dict[str, Any]:
    """Indicateurs d'un modèle et passage des seuils."""
    n = len(resultats)
    v1 = sum(r.valide_1er for r in resultats)
    vf = sum(r.valide_final for r in resultats)
    critiques = sum(len(r.inventions.get("critiques", [])) for r in resultats)
    competences = sum(len(r.inventions.get("competences", [])) for r in resultats)
    ecarts = sum(len(r.ecarts) for r in resultats)
    sans_ecart = sum(1 for r in resultats if r.valide_final and not r.ecarts)
    mediane = statistics.median([r.duree_totale for r in resultats]) if resultats else None
    vitesses = [e.tokens_par_s for r in resultats for e in r.essais if e.tokens_par_s]
    vitesse = statistics.median(vitesses) if vitesses else None
    passe = (
        v1 >= SEUIL_VALIDES_1ER_ESSAI
        and vf >= SEUIL_VALIDES_APRES_REESSAI
        and critiques <= SEUIL_INVENTIONS_CRITIQUES
        and sans_ecart >= SEUIL_CV_SANS_ECART
        and mediane is not None and mediane <= SEUIL_MEDIANE_SECONDES
    )
    return {"n": n, "v1": v1, "vf": vf, "critiques": critiques, "competences": competences,
            "ecarts": ecarts, "sans_ecart": sans_ecart, "mediane": mediane, "vitesse": vitesse, "passe": passe}


def fmt(x: Optional[float], dec: int = 1) -> str:
    return "n/d" if x is None else f"{x:.{dec}f}"


def ecrire_rapport(chemin: Path, modeles: list[str], resultats: list[ResultatCV],
                   num_ctx: int, version_ollama: str, simulation: bool = False,
                   timeout: float = TIMEOUT_DEFAUT, variante: str = "complet") -> None:
    """Écrit resultats.md : tableau détaillé, synthèse, conclusion."""
    lignes = [
        "# Résultats du benchmark d'extraction de CV",
        "",
        "- **À quoi sert ce document** : comparer les modèles Ollama locaux sur l'extraction "
        "de CV et justifier le choix du modèle.",
        "- **Qui l'utilise** : E4 (choix du modèle), toute l'équipe (décision), E6 (rapport).",
        f"- **Version** : générée par `benchmark_cv.py` le {date.today().isoformat()}.",
        "",
    ]
    if simulation:
        lignes += ["> **SIMULATION** : ces lignes viennent de sorties simulées (auto-test), "
                   "pas d'un vrai modèle. Ne pas utiliser pour une décision.", ""]
    lignes += [
        "## Conditions du test",
        "",
        "| Paramètre | Valeur |",
        "|---|---|",
        f"| Version d'Ollama | {version_ollama} |",
        f"| Prompt | `{FICHIER_PROMPT.name}` |",
        "| Schéma | `ProfilCV` v1.0 (`backend/app/schemas/cv.py`), passé dans `format` |",
        f"| Variante du schéma | {variante} |",
        f"| Température | {TEMPERATURE} |",
        f"| num_ctx | {num_ctx} |",
        "| Mode réflexion | désactivé (`think: false`) si le modèle l'a |",
        "| Nouvelle tentative | 1 seule, si le JSON est invalide |",
        f"| Timeout | {timeout:.0f} s par appel (un timeout = échec) |",
        "| Configuration de référence | Windows, 16 Go de RAM, Intel Core i5 8e génération, sans GPU dédié |",
        "",
        "## Détail par modèle et par CV",
        "",
        "| Modèle | CV | Durée totale (s) | Tokens générés | Tokens/s | Valide 1er essai | "
        "Valide après reprise | Entreprises/diplômes non trouvés | Compétences non trouvées | Écarts attendus |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in resultats:
        e = r.essais[-1] if r.essais else Essai()
        tokens = sum(x.tokens_generes for x in r.essais)
        crit = ", ".join(r.inventions.get("critiques", [])) or ("0" if r.valide_final else "n/d")
        comp = ", ".join(r.inventions.get("competences", [])) or ("0" if r.valide_final else "n/d")
        ecarts = "; ".join(r.ecarts) or ("0" if r.valide_final else "n/d")
        if not r.valide_final and e.erreur:
            ecarts = f"échec : {e.erreur}"
        lignes.append(
            f"| `{r.modele}` | {r.cv} | {fmt(r.duree_totale)} | {tokens} | {fmt(e.tokens_par_s)} | "
            f"{'oui' if r.valide_1er else 'non'} | {'oui' if r.valide_final else 'non'} | "
            f"{crit} | {comp} | {ecarts} |"
        )
    lignes += [
        "",
        "## Décomposition du temps (par appel)",
        "",
        "Lecture du prompt = `prompt_eval_duration` ; génération = `eval_duration` "
        "(métadonnées d'Ollama). n/d = appel sans réponse (timeout).",
        "",
        "| Modèle | CV | Essai | Durée mesurée (s) | Tokens du prompt | dont en cache | "
        "Lecture du prompt (s) | Tokens générés | Génération (s) | Tokens/s |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in resultats:
        for i, e in enumerate(r.essais, start=1):
            caches = "n/d" if e.tokens_prompt_caches is None else e.tokens_prompt_caches
            lignes.append(
                f"| `{r.modele}` | {r.cv} | {i} | {fmt(e.duree_s)} | "
                f"{e.tokens_prompt or 'n/d'} | {caches} | {fmt(e.lecture_prompt_s)} | "
                f"{e.tokens_generes or 'n/d'} | {fmt(e.generation_s)} | {fmt(e.tokens_par_s)} |"
            )
    lignes += [
        "",
        "## Synthèse et seuils",
        "",
        f"Seuils proposés : JSON valide ≥ {SEUIL_VALIDES_1ER_ESSAI}/5 au 1er essai et "
        f"{SEUIL_VALIDES_APRES_REESSAI}/5 après reprise ; {SEUIL_INVENTIONS_CRITIQUES} entreprise "
        f"ou diplôme inventé ; au moins {SEUIL_CV_SANS_ECART}/5 CV sans écart avec "
        f"`attendus.json` ; durée médiane ≤ {SEUIL_MEDIANE_SECONDES:.0f} s par CV.",
        "",
        "| Modèle | Valides 1er essai | Valides après reprise | Entreprises/diplômes non trouvés | "
        "Compétences non trouvées | CV sans écart | Durée médiane (s) | Tokens/s médian | Seuils |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    syntheses = {}
    for m in modeles:
        s = synthese_modele([r for r in resultats if r.modele == m])
        syntheses[m] = s
        lignes.append(
            f"| `{m}` | {s['v1']}/{s['n']} | {s['vf']}/{s['n']} | {s['critiques']} | "
            f"{s['competences']} | {s['sans_ecart']}/{s['n']} | {fmt(s['mediane'])} | {fmt(s['vitesse'])} | "
            f"{'passe' if s['passe'] else 'ne passe pas'} |"
        )
    retenu = next((m for m in modeles if syntheses[m]["passe"]), None)
    lignes += ["", "## Conclusion", ""]
    if retenu:
        lignes.append(f"Plus petit modèle qui passe tous les seuils : **`{retenu}`** "
                      "(modèles testés du plus petit au plus grand).")
    else:
        lignes.append("**Aucun modèle testé ne passe tous les seuils.** Voir le plan de repli "
                      "dans `docs/ia/choix-llm.md`.")
    lignes += [
        "",
        "À relire à la main : le contrôle anti-invention est automatique et strict "
        "(recherche du texte exact après normalisation). Une valeur « non trouvée » peut être "
        "une invention ou une simple reformulation ; il faut vérifier chaque cas dans "
        "les réponses brutes (dossier `--dossier-sorties`, hors du dépôt, non versionné).",
        "",
    ]
    chemin.write_text("\n".join(lignes), encoding="utf-8")


# --------------------------------------------------------------------------
# Programme principal
# --------------------------------------------------------------------------

def charger_cvs() -> tuple[dict[str, str], dict[str, dict]]:
    attendus = json.loads(FICHIER_ATTENDUS.read_text(encoding="utf-8"))
    cvs = {p.name: p.read_text(encoding="utf-8") for p in sorted(DOSSIER_CV.glob("cv*.txt"))}
    return cvs, attendus


def lancer(args: argparse.Namespace) -> int:
    hote = args.hote.rstrip("/")
    try:
        version = requete(hote, "/api/version", None, 10).get("version", "inconnue")
    except (urllib.error.URLError, OSError) as exc:
        print(f"Ollama injoignable sur {hote} : {exc}")
        print("Lancer Ollama, ou tester le script sans modèle avec --auto-test.")
        return 2
    cvs, attendus = charger_cvs()
    if args.cvs:
        cvs = {nom: texte for nom, texte in cvs.items() if nom in args.cvs}
    resultats: list[ResultatCV] = []
    compact = args.variante == "compact"
    schema = schema_compact() if compact else schema_pour_llm()
    modele_prompt = FICHIER_PROMPT.read_text(encoding="utf-8")
    if compact:
        modele_prompt = prompt_compact(modele_prompt)
    # Aucun autre modèle ne doit occuper la mémoire pendant les mesures.
    for deja in requete(hote, "/api/ps", None, 10).get("models") or []:
        if deja.get("name") not in args.modeles[:1]:
            print(f"Déchargement de {deja.get('name')} (encore en mémoire).")
            decharger(hote, deja["name"])
    for modele in args.modeles:
        try:
            reflexion = supporte_reflexion(hote, modele)
        except urllib.error.HTTPError as exc:
            print(f"Modèle {modele} introuvable ({exc}). Faire : ollama pull {modele}")
            return 2
        print(f"== {modele} (réflexion désactivée : {reflexion}) : chargement du modèle...")
        # Chauffe : /api/generate sans prompt charge le modèle en mémoire (non mesuré).
        requete(hote, "/api/generate", {"model": modele, "keep_alive": "15m"}, args.timeout)

        def appel(messages, _m=modele, _r=reflexion):
            return chat(hote, _m, messages, args.num_ctx, args.timeout, _r, schema)

        suffixe = "_compact" if compact else ""
        dossier_brut = Path(args.dossier_sorties) / (re.sub(r"[^\w.-]", "_", modele) + suffixe)
        dossier_brut.mkdir(parents=True, exist_ok=True)
        for nom_cv, texte in cvs.items():
            res = evaluer_cv(nom_cv, texte, attendus.get(nom_cv, {}), appel, args.timeout, modele,
                             modele_prompt)
            resultats.append(res)
            for i, e in enumerate(res.essais, start=1):
                (dossier_brut / f"{Path(nom_cv).stem}_essai{i}.json").write_text(
                    e.contenu or "", encoding="utf-8")
            print(f"   {nom_cv}: {res.duree_totale:.1f} s, valide={res.valide_final}, "
                  f"inventions={res.inventions.get('critiques', [])}, écarts={res.ecarts}",
                  flush=True)
        decharger(hote, modele)
    ecrire_rapport(Path(args.sortie), args.modeles, resultats, args.num_ctx, version,
                   timeout=args.timeout, variante=args.variante)
    print(f"Rapport écrit : {args.sortie}")
    print(f"Réponses brutes (non versionnées) : {args.dossier_sorties}")
    return 0


def auto_test() -> int:
    """Vérifie le script sans modèle, avec des sorties simulées."""
    cvs, attendus = charger_cvs()
    assert len(cvs) >= 5, "il faut au moins 5 CV fictifs"
    assert set(cvs) == {k for k in attendus if not k.startswith("_")}, "attendus.json incomplet"
    texte1 = cvs["cv1_etudiant_fr.txt"]
    reference = json.loads(FICHIER_REFERENCE.read_text(encoding="utf-8"))
    ProfilCV.model_validate(reference)

    # 1. Sortie de référence : aucune invention, aucun écart.
    inv = controle_invention(reference, texte1)
    assert inv == {"critiques": [], "competences": []}, inv
    assert controle_coherence(reference, attendus["cv1_etudiant_fr.txt"]) == []

    # 2. Entreprise et compétence inventées : détectées.
    faux = json.loads(json.dumps(reference))
    faux["experiences"][0]["entreprise"] = "Entreprise Inventée"
    faux["competences"]["techniques"].append("Spark")
    inv = controle_invention(faux, texte1)
    assert inv["critiques"] == ["entreprise: Entreprise Inventée"], inv
    assert inv["competences"] == ["Spark"], inv

    # 3. Cohérence : compte faux, en_cours faux, compétence interdite, donnée interdite.
    att = {"nb_langues": 2, "chemins_vrais": ["formations[0].en_cours"],
           "competences_interdites": ["Spark"], "valeurs_interdites": ["1988"],
           "chemins_null": ["identite.email"]}
    faux["formations"][0]["en_cours"] = False
    faux["centres_interet"].append("né en 1988")
    ecarts = controle_coherence(faux, att)
    assert len(ecarts) == 5, ecarts

    # 4. Chemin dont le parent est null : compté comme null.
    assert lire_chemin({"identite": None}, "identite.email") == (True, None)

    # 5. Pipeline complet avec un faux modèle : 1er essai invalide, 2e valide.
    reponses = iter([
        {"message": {"content": '{"experiences": [{"type_contrat": "interim"}]}'},
         "eval_count": 20, "eval_duration": 2_000_000_000, "prompt_eval_count": 900},
        {"message": {"content": json.dumps(reference, ensure_ascii=False)},
         "eval_count": 400, "eval_duration": 40_000_000_000, "prompt_eval_count": 950},
    ])
    res = evaluer_cv("cv1_etudiant_fr.txt", texte1, attendus["cv1_etudiant_fr.txt"],
                     lambda _m: next(reponses), TIMEOUT_DEFAUT, "modele-simule")
    assert not res.valide_1er and res.valide_final and len(res.essais) == 2
    assert res.essais[1].tokens_par_s == 10.0
    assert res.inventions["critiques"] == [] and res.ecarts == []

    # 6. Appel en échec (timeout réseau) : compté comme échec, sans reprise.
    def appel_timeout(_m):
        raise TimeoutError("timed out")
    res_to = evaluer_cv("cv4_presque_vide.txt", cvs["cv4_presque_vide.txt"], {},
                        appel_timeout, TIMEOUT_DEFAUT, "modele-simule")
    assert not res_to.valide_final and len(res_to.essais) == 1

    # 7. Le rapport s'écrit (dans un dossier temporaire, marqué SIMULATION).
    with tempfile.TemporaryDirectory() as tmp:
        chemin = Path(tmp) / "resultats_simulation.md"
        ecrire_rapport(chemin, ["modele-simule"], [res, res_to], NUM_CTX_DEFAUT, "simulée",
                       simulation=True)
        contenu = chemin.read_text(encoding="utf-8")
        assert "SIMULATION" in contenu and "ne passe pas" in contenu

    print("Auto-test OK : 7 vérifications passées (aucun modèle appelé).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--modeles", nargs="+", help="tags Ollama, du plus petit au plus grand")
    parser.add_argument("--hote", default=os.getenv("OLLAMA_HOST_URL", "http://localhost:11434"))
    parser.add_argument("--num-ctx", type=int, default=NUM_CTX_DEFAUT)
    parser.add_argument("--timeout", type=float, default=TIMEOUT_DEFAUT)
    parser.add_argument("--sortie", default=str(ICI / "resultats.md"))
    # Réponses brutes des modèles : hors du dépôt par défaut (jamais versionnées).
    parser.add_argument("--dossier-sorties",
                        default=str(Path(tempfile.gettempdir()) / "entretien_garanti_sorties_brutes"))
    parser.add_argument("--cvs", nargs="+", help="limiter à certains CV (noms de fichiers)")
    parser.add_argument("--variante", choices=["complet", "compact"], default="complet",
                        help="compact = sans centres_interet, certifications, realisations, lieu")
    parser.add_argument("--auto-test", action="store_true", help="tester sans modèle")
    args = parser.parse_args()
    # Console Windows : ne pas planter sur un caractère non affichable.
    sys.stdout.reconfigure(errors="replace")
    if args.auto_test:
        return auto_test()
    if not args.modeles:
        parser.error("--modeles est obligatoire (ou --auto-test)")
    return lancer(args)


if __name__ == "__main__":
    sys.exit(main())
