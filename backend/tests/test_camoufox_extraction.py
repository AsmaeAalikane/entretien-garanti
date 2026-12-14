"""Tests de l'extraction fine de l'AgentCollecte — AUCUN accès réseau.

À placer dans backend/tests/ puis lancer :
    python -m pytest backend/tests/test_collecteur_extraction.py -v
(PYTHONPATH=backend, comme pour test_collecteur_offres.py)
"""

from app.services import collecteur_offres as c
from app.services.collecteur_offres import AgentCollecte


def _agent() -> AgentCollecte:
    return AgentCollecte()


# ── Type de contrat : CDI / CDD / Stage ─────────────────────────────────────

def test_titre_stage_donne_stage():
    assert c._classer_contrat("Stage PFE Data Scientist", "") == "Stage PFE"
    assert c._classer_contrat("Stagiaire Développeur Web", "") == "Stage PFE"


def test_cdi_explicite_prime_sur_un_menu_contenant_stage():
    texte = "Rejoignez-nous en CDI. Menu : Offres de stage, Emploi"
    assert c._classer_contrat("Comptable Senior", texte) == "CDI"


def test_stage_cite_en_passant_ne_suffit_pas():
    texte = "Evolution possible après un stage de formation interne."
    assert c._classer_contrat("Comptable", texte) == "CDI"


def test_formules_de_stage_sans_ambiguite():
    texte = "Nous proposons un stage de fin d'études de 6 mois."
    assert c._classer_contrat("Développeur Python", texte) == "Stage PFE"


def test_champ_contrat_explicite_prime_sur_tout():
    assert c._classer_contrat("Technicien", "", "cdd") == "CDD"


def test_alternance_freelance_et_defaut():
    assert c._classer_contrat("Alternance Data Analyst", "") == "Alternance"
    assert c._classer_contrat("Consultant", "Mission freelance de 3 mois") == "Freelance"
    assert c._classer_contrat("Infirmier", "Poste à pourvoir.") == "CDI"


# ── Champs explicites de l'annonce ──────────────────────────────────────────

def test_lire_libelles():
    lib = c._lire_libelles(
        "Contrat proposé : CDI Niveau d'études : Bac +5 "
        "Expérience requise : Entre 3 et 5 ans Télétravail : Partiel"
    )
    assert c._classer_contrat("X", "", lib["contrat"]) == "CDI"
    assert c._classer_formation(lib["etudes"]) == "Bac+5 (Master / Ingénieur)"
    assert AgentCollecte._extraire_experience(lib["experience"]) == "3 à 5 ans"
    assert c._classer_mode("", lib["mode"]) == "Hybride"


def test_liste_de_contrats_ambigue_est_ignoree():
    assert c._lire_libelles("Type de contrat : CDI, CDD, Stage") == {}


# ── Compétences ─────────────────────────────────────────────────────────────

def test_competences_techniques_avant_transversales_sans_faux_positifs():
    r = _agent()._analyser_offre_intelligente(
        "Data Engineer",
        "Vue d'ensemble du poste. Maîtrise de Python, SQL, Spark, Airflow, Docker, node, express. "
        "Travail en équipe, rigueur. 2 à 4 ans d'expérience. Master.",
    )
    comps = r["competences_demandees"]
    assert {"Python", "SQL", "Apache Spark", "Apache Airflow", "Docker"} <= set(comps)
    assert "Vue.js" not in comps and "Node.js" not in comps
    assert comps[-2:] == ["Rigueur", "Travail en équipe"]
    assert r["experience_demandee"] == "2 à 4 ans"
    assert r["formation_demandee"] == "Bac+5 (Master / Ingénieur)"


def test_aucune_competence_inventee_depuis_le_titre():
    r = _agent()._analyser_offre_intelligente("Ingénieur Qualité Process et Projet - Berrechid", "")
    assert r["competences_demandees"] == []


def test_valeurs_non_inventees():
    r = _agent()._analyser_offre_intelligente("Infirmier - Casablanca", "")
    assert r["formation_demandee"] == "Non spécifiée"
    assert r["experience_demandee"] == "Non spécifiée"


# ── Mode de travail ─────────────────────────────────────────────────────────

def test_mode_de_travail():
    assert c._classer_mode("Télétravail possible le vendredi") == "Hybride"
    assert c._classer_mode("Mode hybride, 2 jours de télétravail") == "Hybride"
    assert c._classer_mode("Poste en full remote") == "Remote"
    assert c._classer_mode("Avantages : télétravail") == "Présentiel"


# ── Villes ──────────────────────────────────────────────────────────────────

def test_ville_mot_entier():
    assert c._normaliser_ville("Poste professionnel") != "Fes"
    assert c._normaliser_ville("Nador") == "Nador"
    assert c._normaliser_ville("Casablanca-Settat, Maroc") == "Casablanca"


# ── Texte commun du recruteur ───────────────────────────────────────────────

TEXTE_SG = (
    "Algo Developer Société Générale GSC. Description de l'entreprise : Société Générale Global "
    "Solution Centre accompagne le groupe dans l'audit, le reporting et l'IA générative pour ses "
    "métiers de marché. Poste : Développer des algorithmes de trading en Python et C++. "
    "Profil recherché : Bac+5, 3 à 5 ans d'expérience, rigueur."
)


def test_presentation_entreprise_retiree_des_competences():
    o = {"titre": "Algo Developer", "description": "", "type_contrat": "CDI", "mode_travail": "Présentiel"}
    _agent()._appliquer_detail_offre(o, TEXTE_SG)
    assert "Audit" not in o["competences_demandees"]
    assert "IA générative" not in o["competences_demandees"]
    assert {"Python", "C++"} <= set(o["competences_demandees"])


def test_rien_retire_si_la_fin_de_section_est_inconnue():
    t = "Description de l'entreprise : nous faisons de l'audit pour nos clients depuis longtemps dans le monde."
    assert c._retirer_presentation_entreprise(t) == t


# ── Validation ──────────────────────────────────────────────────────────────

def test_offre_sans_competence_reconnue_est_conservee():
    offre = {"titre": "Infirmier", "entreprise": "Clinique", "url": "https://exemple.ma/o/1",
             "competences_demandees": []}
    assert len(_agent().nettoyerOffres([offre])) == 1


# ── Texte commun à plusieurs offres d'un même recruteur (sans dépendre du HTML) ──

BLURB = ("Société Générale Global Solution Centre accompagne le groupe dans l'audit, le reporting et "
         "l'IA générative pour ses métiers de marché et de financement partout dans le monde entier.")


def _offre(titre):
    return {"titre": titre, "description": "", "type_contrat": "CDI", "mode_travail": "Présentiel"}


def test_paragraphe_commun_ignore_meme_sans_titre_de_section():
    # Chaque offre a, en plus du paragraphe commun, sa propre description (réaliste : plusieurs lignes)
    paires = [
        (_offre("Application Support Specialist"),
         f"Application Support Specialist {BLURB} Profil : maîtrise de SQL et de JIRA, rigueur. "
         "Vous assurez le support applicatif quotidien, le suivi des incidents de production, la rédaction "
         "de la documentation d'exploitation et le dialogue avec les équipes métiers concernées par vos applications."),
        (_offre("Algo Developer"),
         f"Algo Developer {BLURB} Profil : Python et C++. "
         "Vous concevez et optimisez des algorithmes d'exécution à faible latence pour les desks de trading, "
         "vous écrivez des tests de performance et vous participez à la revue de code de l'équipe."),
        (_offre("Quant Analyst"),
         f"Quant Analyst {BLURB} Profil : Python, SQL et Excel. "
         "Vous construisez des modèles de valorisation, vous validez les hypothèses de marché avec les "
         "traders et vous documentez la méthodologie pour les équipes de contrôle des risques."),
    ]
    _agent()._appliquer_details(paires)
    for o, _ in paires:
        assert not ({"Audit", "IA générative", "Reporting"} & set(o["competences_demandees"]))
    assert {"Python", "C++"} <= set(paires[1][0]["competences_demandees"])
    assert {"SQL", "JIRA"} <= set(paires[0][0]["competences_demandees"])


def test_offres_quasi_identiques_gardent_leurs_competences():
    texte = "Développeur Python senior. Vous maîtrisez Python, Django, SQL et Docker dans un contexte agile exigeant."
    paires = [(_offre("Dev A"), texte), (_offre("Dev B"), texte)]
    _agent()._appliquer_details(paires)
    assert {"Python", "Django", "SQL", "Docker"} <= set(paires[0][0]["competences_demandees"])


def test_une_seule_offre_est_inchangee():
    paires = [(_offre("Algo Developer"), f"Algo Developer {BLURB} Profil : Python.")]
    _agent()._appliquer_details(paires)
    assert "Python" in paires[0][0]["competences_demandees"]


# ── Réseau / DNS : coupure pendant la collecte (NS_ERROR_UNKNOWN_HOST) ──────

import asyncio
from unittest.mock import patch

from app.services import camoufox_client as cc


def test_erreur_reseau_detectee():
    assert cc._erreur_reseau("Page.goto: NS_ERROR_UNKNOWN_HOST")
    assert cc._erreur_reseau("net::ERR_NAME_NOT_RESOLVED")
    assert not cc._erreur_reseau("Page.goto: NS_ERROR_NET_EMPTY_RESPONSE")  # le serveur coupe : pas le DNS
    assert not cc._erreur_reseau("")


def test_reseau_ok():
    assert c._reseau_ok("localhost", attente=2) is True
    assert c._reseau_ok("hote-inexistant.invalid", attente=0) is False


class _FauxContexte:
    async def cookies(self, *a, **k):
        return []

    async def add_cookies(self, *a, **k):
        return None


class _FausseePage:
    """Page factice : les `echecs` premières navigations échouent en NS_ERROR_UNKNOWN_HOST."""

    def __init__(self, echecs):
        self.echecs, self.appels = echecs, 0
        self.url, self._html = "about:blank", ""
        self.context, self.frames = _FauxContexte(), []

    def on(self, *a, **k):
        return None

    async def goto(self, url, **k):
        self.appels += 1
        if self.appels <= self.echecs:
            raise Exception("Page.goto: NS_ERROR_UNKNOWN_HOST")
        self.url = url
        self._html = "<html><body>" + "contenu de la page " * 80 + "</body></html>"

    async def content(self):
        return self._html

    async def wait_for_load_state(self, *a, **k):
        return None

    async def evaluate(self, *a, **k):
        return len(self._html)

    async def query_selector(self, *a, **k):
        return None


async def _vite(*a, **k):
    return None


def _naviguer(echecs):
    page = _FausseePage(echecs)
    with patch("asyncio.sleep", _vite):  # pas d'attente réelle dans les tests
        res = asyncio.run(cc._drive_and_wait(page, "http://localhost/offre", [], 5, 5))
    return page, res


def test_reseau_instable_puis_retabli():
    page, res = _naviguer(2)
    assert res.ok and res.block_reason is None and "contenu" in res.html
    assert page.appels == 3


def test_reseau_coupe_est_signale_et_non_pris_pour_une_page():
    page, res = _naviguer(10)
    assert res.block_reason == "network_error" and not res.ok and res.html == ""
    assert page.appels == 4  # 1 essai + 3 nouvelles tentatives