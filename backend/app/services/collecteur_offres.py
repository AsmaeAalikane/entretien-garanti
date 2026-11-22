"""Agent de collecte des offres d'emploi – rôle E5 (Ingestion).

Ce module est la porte d'entrée unique pour l'alimentation en offres d'emploi
du pipeline « Entretien Garanti ». Il tente d'abord un scraping léger sur les
portails marocains (Rekrute.com, Emploi.ma), puis bascule automatiquement sur
le jeu de données local ``data/offres_demo.json`` en cas de blocage réseau,
erreur HTTP ou changement de structure HTML.

Classe principale : ``AgentCollecte``
Méthodes UML      : ``collecterOffres``, ``nettoyerOffres``, ``verifierDoublons``

Chaque offre retournée suit le schéma de l'entité Offre du diagramme UML :
  source, reference_externe, titre, entreprise, ville, description,
  competences_demandees, formation_demandee, experience_demandee,
  type_contrat, mode_travail, date_publication, date_limite, url, date_collecte.

Usage direct :
    python -m app.services.collecteur_offres
    python backend/app/services/collecteur_offres.py
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

# ──────────────────────────────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────────────────────────────

journal = logging.getLogger(__name__)

# Répertoire racine du projet (entretien-garanti/)
_RACINE_PROJET = Path(__file__).resolve().parent.parent.parent.parent
FICHIER_DEMO = _RACINE_PROJET / "data" / "offres_demo.json"
FICHIER_COLLECTEES = _RACINE_PROJET / "data" / "offres_collectees.json"

# En-tête HTTP réaliste pour le scraping
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

TIMEOUT_S = 10

# Villes reconnues pour la normalisation
VILLES_CONNUES = {"casablanca", "rabat", "tanger", "remote", "marrakech", "fes",
                  "fès", "agadir", "meknes", "meknès", "oujda", "kenitra",
                  "kénitra", "tétouan", "tetouan", "mohammedia"}

# Normalisation du mode de travail
MAP_MODE_TRAVAIL = {
    "hybride": "Hybride",
    "hybrid": "Hybride",
    "présentiel": "Présentiel",
    "presentiel": "Présentiel",
    "on-site": "Présentiel",
    "on site": "Présentiel",
    "remote": "Remote",
    "télétravail": "Remote",
    "teletravail": "Remote",
    "full remote": "Remote",
    "100% remote": "Remote",
}

# Normalisation du type de contrat
MAP_TYPE_CONTRAT = {
    "cdi": "CDI",
    "cdd": "CDD",
    "stage": "Stage PFE",
    "stage pfe": "Stage PFE",
    "pfe": "Stage PFE",
    "freelance": "Freelance",
    "mission": "Freelance",
}

# Champs obligatoires pour qu'une offre soit valide
CHAMPS_OBLIGATOIRES = ("titre", "entreprise", "url", "competences_demandees")

# Tous les champs de l'entité Offre (UML)
CHAMPS_OFFRE = (
    "source", "reference_externe", "titre", "entreprise", "ville",
    "description", "competences_demandees", "formation_demandee",
    "experience_demandee", "type_contrat", "mode_travail",
    "date_publication", "date_limite", "url", "date_collecte",
)


# ──────────────────────────────────────────────────────────────────────
# Utilitaires internes
# ──────────────────────────────────────────────────────────────────────

def _strip(texte: Any) -> str:
    """Nettoie un texte : supprime les espaces superflus."""
    if texte is None:
        return ""
    return re.sub(r"\s+", " ", str(texte)).strip()


def _normaliser_ville(ville: str) -> str:
    """Normalise le nom d'une ville vers le format Titlecase attendu."""
    brut = _strip(ville).lower()
    # Correspondances prioritaires
    if "remote" in brut or "télétravail" in brut or "teletravail" in brut:
        return "Remote"
    for connue in ("casablanca", "rabat", "tanger", "marrakech", "agadir",
                   "fès", "fes", "meknes", "meknès", "oujda", "kenitra",
                   "kénitra", "tétouan", "tetouan", "mohammedia"):
        if connue in brut:
            return connue.title()
    # Par défaut : Titlecase
    return ville.strip().title() if ville.strip() else "Casablanca"


def _normaliser_date(date_str: str | None) -> str | None:
    """Essaie de formater une date en ISO YYYY-MM-DD. Renvoie None si impossible."""
    if not date_str or not str(date_str).strip():
        return None
    brut = str(date_str).strip()

    # Déjà au format ISO
    if re.match(r"^\d{4}-\d{2}-\d{2}", brut):
        return brut[:10]

    # Format DD/MM/YYYY ou DD-MM-YYYY
    m = re.match(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", brut)
    if m:
        jour, mois, annee = m.group(1), m.group(2), m.group(3)
        return f"{annee}-{mois.zfill(2)}-{jour.zfill(2)}"

    # Mois en texte français : « 15 novembre 2026 »
    MOIS_FR = {
        "janvier": "01", "février": "02", "fevrier": "02", "mars": "03",
        "avril": "04", "mai": "05", "juin": "06", "juillet": "07",
        "août": "08", "aout": "08", "septembre": "09", "octobre": "10",
        "novembre": "11", "décembre": "12", "decembre": "12",
    }
    m = re.match(r"(\d{1,2})\s+(\w+)\s+(\d{4})", brut, re.IGNORECASE)
    if m:
        mois_texte = m.group(2).lower()
        mois_num = MOIS_FR.get(mois_texte)
        if mois_num:
            return f"{m.group(3)}-{mois_num}-{m.group(1).zfill(2)}"

    return None


def _generer_reference(source: str, url: str) -> str:
    """Génère une référence externe basée sur le hash SHA-256 de l'URL."""
    prefixe = source[:3].upper() if source else "WEB"
    h = hashlib.sha256(url.encode("utf-8")).hexdigest()[:8]
    return f"{prefixe}-{h}"


def _offre_vide() -> dict:
    """Retourne un dict avec tous les champs de l'entité Offre initialisés."""
    return {
        "source": "",
        "reference_externe": "",
        "titre": "",
        "entreprise": "",
        "ville": "Casablanca",
        "description": "",
        "competences_demandees": [],
        "formation_demandee": "",
        "experience_demandee": "",
        "type_contrat": "CDI",
        "mode_travail": "Présentiel",
        "date_publication": None,
        "date_limite": None,
        "url": "",
        "date_collecte": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


# ──────────────────────────────────────────────────────────────────────
# Classe principale : AgentCollecte
# ──────────────────────────────────────────────────────────────────────

class AgentCollecte:
    """Agent de collecte des offres d'emploi (rôle E5 – Ingestion).

    Responsable de la collecte, du nettoyage et de la déduplication des
    offres d'emploi depuis des sources en ligne ou le jeu de données local.

    Méthodes UML
    -------------
    - ``collecterOffres(mot_cle, ville)`` → scraping + fallback local
    - ``nettoyerOffres(offres)`` → normalisation des champs
    - ``verifierDoublons(offres)`` → déduplication
    """

    # ----------------------------------------------------------------
    # collecterOffres
    # ----------------------------------------------------------------

    def collecterOffres(
        self,
        mot_cle: str = "Data",
        ville: str = "Casablanca",
    ) -> list[dict]:
        """Collecte les offres récentes correspondant au mot-clé et à la ville.

        Stratégie :
        1. Tente le scraping sur Rekrute.com
        2. Tente le scraping sur Emploi.ma
        3. En cas d'échec (réseau, HTTP, HTML), bascule sur le jeu local

        Parameters
        ----------
        mot_cle : str
            Mot-clé de recherche (ex. « Data », « Python », « DevOps »).
        ville : str
            Ville cible (ex. « Casablanca », « Rabat »).

        Returns
        -------
        list[dict]
            Liste d'offres brutes au format de l'entité Offre UML.
        """
        offres: list[dict] = []

        # --- Tentative 1 : Rekrute.com ---
        try:
            offres_rek = self._scraper_rekrute(mot_cle, ville)
            if offres_rek:
                offres.extend(offres_rek)
                journal.info(
                    "Rekrute.com : %d offre(s) collectée(s) pour '%s' à '%s'",
                    len(offres_rek), mot_cle, ville,
                )
        except Exception as exc:
            journal.warning("Rekrute.com inaccessible ou HTML modifié : %s", exc)

        # --- Tentative 2 : Emploi.ma ---
        try:
            offres_emp = self._scraper_emploi_ma(mot_cle, ville)
            if offres_emp:
                offres.extend(offres_emp)
                journal.info(
                    "Emploi.ma : %d offre(s) collectée(s) pour '%s' à '%s'",
                    len(offres_emp), mot_cle, ville,
                )
        except Exception as exc:
            journal.warning("Emploi.ma inaccessible ou HTML modifié : %s", exc)

        # --- Filtrage préliminaire silencieux des éléments parasites (pubs, etc.) ---
        offres_pertinentes = []
        for o in offres:
            titre_low = (o.get("titre") or "").lower()
            # Ignorer les bannières publicitaires et éléments non pertinents
            if not titre_low or len(titre_low) < 4:
                continue
            if any(parasite in titre_low for parasite in ("lancer 4k", "sponsorisé", "sponsor", "publicite", "banniere")):
                continue
            if not o.get("url") or not o.get("entreprise"):
                continue
            offres_pertinentes.append(o)

        # --- Fallback : jeu de données local si aucune offre réelle n'a été récupérée ---
        if not offres_pertinentes:
            journal.info(
                "Aucune offre valide issue du web → chargement du fallback local : %s",
                FICHIER_DEMO.name,
            )
            return self._charger_fallback(mot_cle, ville)

        return offres_pertinentes

    # ----------------------------------------------------------------
    # nettoyerOffres
    # ----------------------------------------------------------------

    def nettoyerOffres(self, offres: list[dict]) -> list[dict]:
        """Nettoie et normalise une liste d'offres brutes.

        Traitements appliqués :
        - Espaces superflus supprimés (titre, entreprise, description…)
        - Ville normalisée (Casablanca, Rabat, Tanger, Remote…)
        - Dates formatées en ISO ``YYYY-MM-DD``
        - Type de contrat et mode de travail normalisés
        - Champs obligatoires vérifiés (titre, entreprise, url, competences_demandees)
        - Champs manquants de l'entité Offre complétés avec des valeurs par défaut

        Parameters
        ----------
        offres : list[dict]
            Liste d'offres brutes à nettoyer.

        Returns
        -------
        list[dict]
            Liste d'offres valides, conformes au schéma UML de l'entité Offre.
        """
        propres: list[dict] = []

        for offre in offres:
            nettoyee = _offre_vide()

            # Recopier et nettoyer chaque champ
            nettoyee["source"] = _strip(offre.get("source", ""))
            nettoyee["reference_externe"] = _strip(offre.get("reference_externe", ""))
            nettoyee["titre"] = _strip(offre.get("titre", ""))
            nettoyee["entreprise"] = _strip(offre.get("entreprise", ""))
            nettoyee["description"] = _strip(offre.get("description", ""))
            nettoyee["formation_demandee"] = _strip(offre.get("formation_demandee", ""))
            nettoyee["experience_demandee"] = _strip(offre.get("experience_demandee", ""))
            nettoyee["url"] = _strip(offre.get("url", ""))
            nettoyee["date_collecte"] = (
                _strip(offre.get("date_collecte", ""))
                or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            )

            # Ville normalisée
            nettoyee["ville"] = _normaliser_ville(offre.get("ville", "Casablanca"))

            # Dates ISO
            nettoyee["date_publication"] = _normaliser_date(offre.get("date_publication"))
            nettoyee["date_limite"] = _normaliser_date(offre.get("date_limite"))

            # Type de contrat normalisé
            type_brut = _strip(offre.get("type_contrat", "")).lower()
            nettoyee["type_contrat"] = MAP_TYPE_CONTRAT.get(type_brut, offre.get("type_contrat", "CDI"))

            # Mode de travail normalisé
            mode_brut = _strip(offre.get("mode_travail", "")).lower()
            nettoyee["mode_travail"] = MAP_MODE_TRAVAIL.get(mode_brut, offre.get("mode_travail", "Présentiel"))

            # Compétences demandées (toujours une liste de strings)
            comps = offre.get("competences_demandees", [])
            if isinstance(comps, str):
                comps = [c.strip() for c in comps.split(",") if c.strip()]
            elif isinstance(comps, list):
                comps = [_strip(c) for c in comps if _strip(c)]
            else:
                comps = []
            nettoyee["competences_demandees"] = comps

            # Référence externe (générée si absente)
            if not nettoyee["reference_externe"] and nettoyee["url"]:
                nettoyee["reference_externe"] = _generer_reference(
                    nettoyee["source"], nettoyee["url"]
                )

            # Validation des champs obligatoires
            if all(nettoyee.get(champ) for champ in CHAMPS_OBLIGATOIRES):
                propres.append(nettoyee)
            else:
                manquants = [c for c in CHAMPS_OBLIGATOIRES if not nettoyee.get(c)]
                journal.debug(
                    "Offre ignorée (champs manquants : %s) : %s",
                    ", ".join(manquants),
                    nettoyee.get("titre", "???")[:60],
                )

        return propres

    # ----------------------------------------------------------------
    # verifierDoublons
    # ----------------------------------------------------------------

    def verifierDoublons(self, offres: list[dict]) -> list[dict]:
        """Élimine les doublons en se basant sur ``reference_externe`` ou ``url``.

        L'ordre de priorité pour l'identification :
        1. ``reference_externe`` (si présente et non vide)
        2. ``url`` (en fallback)

        La première occurrence est conservée, les suivantes sont ignorées.

        Parameters
        ----------
        offres : list[dict]
            Liste d'offres potentiellement avec doublons.

        Returns
        -------
        list[dict]
            Liste dédupliquée, en conservant l'ordre d'origine.
        """
        vus: set[str] = set()
        uniques: list[dict] = []

        for offre in offres:
            # Clé de déduplication : reference_externe > url
            cle = offre.get("reference_externe", "").strip()
            if not cle:
                cle = offre.get("url", "").strip()
            if not cle:
                # Pas de clé identifiable → on garde par prudence
                uniques.append(offre)
                continue

            if cle not in vus:
                vus.add(cle)
                uniques.append(offre)
            else:
                journal.debug("Doublon ignoré : %s", cle)

        nb_doublons = len(offres) - len(uniques)
        if nb_doublons:
            journal.info("%d doublon(s) supprimé(s)", nb_doublons)

        return uniques

    # ----------------------------------------------------------------
    # Scraping : Rekrute.com
    # ----------------------------------------------------------------

    def _scraper_rekrute(self, mot_cle: str, ville: str) -> list[dict]:
        """Scrape les offres récentes depuis Rekrute.com.

        Renvoie une liste de dicts bruts ou lève une exception en cas de
        problème réseau, HTTP ou de changement de structure HTML.
        """
        url = (
            f"https://www.rekrute.com/offres.html"
            f"?s=3&p=1&o=1"
            f"&keyword={requests.utils.quote(mot_cle)}"
            f"&city={requests.utils.quote(ville)}"
        )
        journal.debug("Scraping Rekrute : %s", url)

        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT_S)
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")
        blocs = soup.select("li.post-id")
        if not blocs:
            # Sélecteur alternatif (Rekrute change parfois de structure)
            blocs = soup.select("div.post-id") or soup.select("div.section-content li")
        if not blocs:
            raise ValueError("Aucun bloc d'offre trouvé sur Rekrute (HTML modifié ?)")

        offres: list[dict] = []
        maintenant = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        for bloc in blocs:
            offre = _offre_vide()
            offre["source"] = "Rekrute"
            offre["date_collecte"] = maintenant

            # Titre et lien
            lien = bloc.select_one("a[href*='/offre']") or bloc.select_one("a")
            if not lien:
                continue
            titre = _strip(lien.get_text())
            href = lien.get("href", "")

            # Ignorer silencieusement les éléments publicitaires ou non pertinents
            titre_lower = titre.lower()
            if not titre or len(titre) < 4 or any(p in titre_lower for p in ("lancer 4k", "sponsor", "pub", "banniere")):
                continue
            if not href or ("offre" not in href and "emploi" not in href):
                continue

            offre["titre"] = titre
            offre["url"] = href if href.startswith("http") else f"https://www.rekrute.com{href}"

            # Entreprise
            entreprise_el = (
                bloc.select_one("img.photo") or
                bloc.select_one("span.company") or
                bloc.select_one(".info a")
            )
            if entreprise_el:
                offre["entreprise"] = _strip(
                    entreprise_el.get("alt", "") or entreprise_el.get_text()
                )
            if not offre["entreprise"]:
                continue

            # Ville
            ville_el = bloc.select_one("span.city") or bloc.select_one(".location")
            if ville_el:
                offre["ville"] = _strip(ville_el.get_text())

            # Description courte
            desc_el = bloc.select_one("p") or bloc.select_one(".description")
            if desc_el:
                offre["description"] = _strip(desc_el.get_text())

            # Référence (depuis l'URL)
            if offre["url"]:
                offre["reference_externe"] = _generer_reference("Rekrute", offre["url"])

            if offre["titre"] and offre["url"]:
                offres.append(offre)

        return offres

    # ----------------------------------------------------------------
    # Scraping : Emploi.ma
    # ----------------------------------------------------------------

    def _scraper_emploi_ma(self, mot_cle: str, ville: str) -> list[dict]:
        """Scrape les offres récentes depuis Emploi.ma.

        Renvoie une liste de dicts bruts ou lève une exception en cas de
        problème réseau, HTTP ou de changement de structure HTML.
        """
        url = (
            f"https://www.emploi.ma/recherche-jobs-maroc"
            f"?keyword={requests.utils.quote(mot_cle)}"
            f"&city={requests.utils.quote(ville)}"
        )
        journal.debug("Scraping Emploi.ma : %s", url)

        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT_S)
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")
        blocs = soup.select("div.views-row")
        if not blocs:
            blocs = soup.select("article.job-row") or soup.select("div.job-item")
        if not blocs:
            raise ValueError("Aucun bloc d'offre trouvé sur Emploi.ma (HTML modifié ?)")

        offres: list[dict] = []
        maintenant = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        for bloc in blocs:
            offre = _offre_vide()
            offre["source"] = "Emploi.ma"
            offre["date_collecte"] = maintenant

            # Titre et lien
            lien = bloc.select_one("h2 a") or bloc.select_one("a.job-title") or bloc.select_one("a")
            if lien:
                offre["titre"] = _strip(lien.get_text())
                href = lien.get("href", "")
                offre["url"] = href if href.startswith("http") else f"https://www.emploi.ma{href}"

            # Entreprise
            entreprise_el = bloc.select_one("span.company-name") or bloc.select_one(".company")
            if entreprise_el:
                offre["entreprise"] = _strip(entreprise_el.get_text())

            # Ville
            ville_el = bloc.select_one("span.location") or bloc.select_one(".city")
            if ville_el:
                offre["ville"] = _strip(ville_el.get_text())

            # Référence
            if offre["url"]:
                offre["reference_externe"] = _generer_reference("Emploi.ma", offre["url"])

            if offre["titre"] and offre["url"]:
                offres.append(offre)

        return offres

    # ----------------------------------------------------------------
    # Fallback : jeu de données local
    # ----------------------------------------------------------------

    def _charger_fallback(self, mot_cle: str, ville: str) -> list[dict]:
        """Charge le jeu de données local ``data/offres_demo.json``.

        Filtre optionnellement par mot-clé (dans le titre ou les compétences)
        et par ville. Si le fichier n'existe pas, retourne une liste vide.
        """
        if not FICHIER_DEMO.is_file():
            journal.error("Fichier fallback introuvable : %s", FICHIER_DEMO)
            return []

        with open(FICHIER_DEMO, "r", encoding="utf-8") as f:
            toutes: list[dict] = json.load(f)

        journal.info(
            "Fallback local : %d offre(s) chargée(s) depuis %s",
            len(toutes), FICHIER_DEMO.name,
        )

        # Filtrage léger par mot-clé et ville
        mot_cle_low = mot_cle.lower()
        ville_low = ville.lower()
        filtrees = []
        for offre in toutes:
            # Vérification mot-clé dans titre ou compétences
            titre = (offre.get("titre") or "").lower()
            comps = " ".join(offre.get("competences_demandees") or []).lower()
            desc = (offre.get("description") or "").lower()
            correspond_mc = mot_cle_low in titre or mot_cle_low in comps or mot_cle_low in desc

            # Vérification ville
            ville_offre = (offre.get("ville") or "").lower()
            correspond_ville = (
                not ville_low
                or ville_low in ville_offre
                or ville_offre == "remote"
            )

            if correspond_mc and correspond_ville:
                filtrees.append(offre)

        # Si aucun filtre ne correspond, retourner toutes les offres
        if not filtrees:
            journal.info(
                "Aucune offre ne correspond aux filtres ('%s', '%s') → "
                "retour de l'ensemble du jeu (%d offres)",
                mot_cle, ville, len(toutes),
            )
            return toutes

        return filtrees


# ──────────────────────────────────────────────────────────────────────
# Point d'entrée : exécution directe
# ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s │ %(levelname)-7s │ %(name)s │ %(message)s",
        datefmt="%H:%M:%S",
    )

    agent = AgentCollecte()

    print("\n" + "═" * 70)
    print("  🔍  AGENT DE COLLECTE — Entretien Garanti (E5 Ingestion)")
    print("═" * 70)

    # Étape 1 : Collecte (scraping avec fallback automatique)
    print("\n📡  Étape 1 — Collecte des offres (scraping + fallback automatique)…")
    offres_brutes = agent.collecterOffres(mot_cle="Data", ville="Casablanca")
    print(f"   → {len(offres_brutes)} offre(s) collectée(s)")

    # Étape 2 : Nettoyage et normalisation
    print("\n🧹  Étape 2 — Nettoyage et normalisation des offres…")
    offres_propres = agent.nettoyerOffres(offres_brutes)
    print(f"   → {len(offres_propres)} offre(s) valide(s) après nettoyage")

    # Étape 3 : Déduplication
    print("\n🔎  Étape 3 — Vérification des doublons…")
    offres_finales = agent.verifierDoublons(offres_propres)
    nb_doublons = len(offres_propres) - len(offres_finales)
    print(f"   → {len(offres_finales)} offre(s) unique(s) ({nb_doublons} doublon(s) retiré(s))")

    # Résumé
    print("\n" + "─" * 70)
    print("  📊  RÉSUMÉ DES OFFRES COLLECTÉES")
    print("─" * 70)

    for i, offre in enumerate(offres_finales, 1):
        print(f"\n  [{i:02d}] {offre['titre']}")
        print(f"       🏢 {offre['entreprise']}  │  📍 {offre['ville']}  │  📋 {offre['type_contrat']}")
        print(f"       🔗 {offre['url'][:70]}…" if len(offre.get('url', '')) > 70 else f"       🔗 {offre.get('url', 'N/A')}")
        comps = offre.get("competences_demandees", [])
        if comps:
            print(f"       🛠️  {', '.join(comps[:6])}{'…' if len(comps) > 6 else ''}")

    # Sauvegarde dans offres_collectees.json (préserve la base complète offres_demo.json)
    print("\n" + "─" * 70)
    fichier_sortie = FICHIER_COLLECTEES
    fichier_sortie.parent.mkdir(parents=True, exist_ok=True)
    with open(fichier_sortie, "w", encoding="utf-8") as f:
        json.dump(offres_finales, f, ensure_ascii=False, indent=2)
    print(f"  💾  Résultat de collecte sauvegardé dans : {fichier_sortie.name}")
    print(f"  🔒  Dataset de référence intact : {FICHIER_DEMO.name}")

    print("\n" + "═" * 70)
    print(f"  ✅  Collecte terminée : {len(offres_finales)} offre(s) prête(s) pour le pipeline")
    print("═" * 70 + "\n")
