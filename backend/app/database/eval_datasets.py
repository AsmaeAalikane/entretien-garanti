"""Générateur et chargeur déterministe des jeux de données d'évaluation (SMALL / LARGE)."""

from __future__ import annotations

import hashlib
import json
import random
import time
from dataclasses import dataclass
from datetime import datetime, time as dt_time, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import Connection, Engine, create_engine, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import make_url

from app.database.base import Base
from app.database.init_db import (
    REVISION_INDEXATION_FINALE,
    detecter_revision_alembic,
    verifier_compatibilite_schema,
)
from app.models import (
    Candidature,
    Formule,
    JournalActivite,
    MatchingResultat,
    Offre,
    Profil,
    Utilisateur,
    UtilisationFormule,
)
from app.schemas.cv import ProfilCV

VERSION_GENERATEUR = "1.1.0"
SEED_DEFAUT = 20261215
DATE_REFERENCE_DEFAUT = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)
TAILLE_LOT_DEFAUT = 1000
EVAL_LOCK_KEY = 7382910452
SEUIL_MATCHING_REF = 50.0

# Empreinte fictive fixe réservée exclusivement aux jeux de données synthétiques.
# Limitation assumée : ces comptes synthétiques ne sont pas destinés à une connexion réelle.
HASH_MOT_DE_PASSE_EVAL = "$2b$12$EvalDatasetFixedTestHashOnly0000000000000000000000000"

BASES_AUTORISEES: dict[str, str] = {
    "small": "entretien_e3_eval_small",
    "large": "entretien_e3_eval_large",
}
HOTE_AUTORISE = "127.0.0.1"
PORT_AUTORISE = 5544

QUOTAS_ATTENDUS_FORMULES: dict[str, tuple[int, int]] = {
    "GRATUITE": (10, 2),
    "STANDARD": (50, 20),
    "PREMIUM": (-1, -1),
}

STATUTS_CANDIDATURE_AUTORISES = ("POSTULEE", "ENTRETIEN", "ACCEPTE", "REFUS")
STATUTS_PARSING_AUTORISES = ("SUCCES", "SUCCES_AVEC_AVERTISSEMENTS", "ECHEC")
STATUTS_JOURNAL_AUTORISES = ("SUCCES", "ECHEC", "EN_COURS", "AVERTISSEMENT")

ProfilDataset = Literal["small", "large"]

_CARDINALITES: dict[ProfilDataset, dict[str, int]] = {
    "small": {
        "formules": 3,
        "utilisateurs": 5,
        "profils": 5,
        "offres": 20,
        "matching_resultats": 40,
        "candidatures": 15,
        "journal_activite": 30,
        "utilisation_formules": 15,
    },
    "large": {
        "formules": 3,
        "utilisateurs": 500,
        "profils": 500,
        "offres": 10000,
        "matching_resultats": 100000,
        "candidatures": 25000,
        "journal_activite": 100000,
        "utilisation_formules": 1500,
    },
}

_ENTREPRISES_FICTIVES = (
    "Kestrova Analytics",
    "Virelia Cloud",
    "Orvalis Data",
    "Nexora Systems",
    "BorealTech Labs",
    "Talvanor Groupe",
    "Fidumar Conseil",
    "Solenis Biotech",
    "Mirabel FinTech",
    "Ardentis Logistique",
    "ZephiraBio",
    "Valmont Digital",
)

_VILLES = ("Casablanca", "Rabat", "Tanger", "Marrakech", "Lyon", "Paris", "Remote")
_CONTRATS = ("CDI", "CDD", "Stage", "Alternance", "Freelance")
_MODES = ("hybride", "presentiel", "teletravail")

_DOMAINES: tuple[dict[str, Any], ...] = (
    {
        "nom": "data_ia",
        "titres_fr": ("Data Engineer", "Data Analyst", "Ingénieur IA & ML", "Analytics Engineer"),
        "titres_en": ("Data Engineer", "Machine Learning Engineer", "BI Data Analyst"),
        "exigees": ["Python", "SQL", "PostgreSQL", "Pandas", "Docker", "Airflow"],
        "souhaitees": ["Spark", "dbt", "Kubernetes", "MLflow"],
        "formation": "Bac+5 Informatique / Data",
    },
    {
        "nom": "backend_web",
        "titres_fr": ("Développeur Backend Python", "Développeur Full Stack React/FastAPI", "Ingénieur Logiciel"),
        "titres_en": ("Backend Software Engineer", "Full Stack Developer", "API Engineer"),
        "exigees": ["Python", "FastAPI", "React", "TypeScript", "PostgreSQL", "Git"],
        "souhaitees": ["Redis", "Docker", "Pytest", "CI/CD"],
        "formation": "Bac+5 Génie Logiciel",
    },
    {
        "nom": "cloud_devops",
        "titres_fr": ("Ingénieur Cloud & DevOps", "Architecte Infrastructure", "SRE Plateforme"),
        "titres_en": ("Cloud DevOps Engineer", "Site Reliability Engineer", "Platform Engineer"),
        "exigees": ["Docker", "Kubernetes", "Terraform", "Linux", "AWS", "CI/CD"],
        "souhaitees": ["Prometheus", "Grafana", "Python", "Ansible"],
        "formation": "Bac+5 Systèmes & Réseaux",
    },
    {
        "nom": "fonction_support",
        "titres_fr": ("Chef de Projet Digital", "Product Owner", "Consultant SIRH"),
        "titres_en": ("Technical Product Manager", "Agile Delivery Lead"),
        "exigees": ["Agile", "Scrum", "SQL", "Excel", "Jira"],
        "souhaitees": ["Power BI", "Python", "Confluence"],
        "formation": "Bac+5 Management / SI",
    },
)

_TERMES_FREQUENTS_TITRE = ("Python", "Data")
_TERME_FREQUENT_ENTREPRISE = "Kestrova"
_TERMES_RARES_TITRE = ("Rust", "QuantumOps")
_TERME_RARE_ENTREPRISE = "ZephiraBio"
_TERMES_ABSENTS = ("CobolMainframeXyz", "EntrepriseInexistante999")

_MODULES_JOURNAL = (
    ("application_manager", "CANDIDATURE_CREEE"),
    ("application_manager", "STATUT_CANDIDATURE_MAJ"),
    ("matching", "CALCUL_MATCHING"),
    ("collecteur_offres", "COLLECTE_OFFRES"),
    ("generation_documents", "GENERATION_LETTRE"),
    ("quotas", "VERIFICATION_QUOTA"),
)


class ErreurSecuriteEvaluation(RuntimeError):
    """Levée si la cible PostgreSQL ou son état ne respecte pas les garde-fous."""


@dataclass(frozen=True)
class DatasetGenere:
    """Conteneur immuable du jeu de données logique généré en mémoire."""

    profil_dataset: ProfilDataset
    seed: int
    date_reference: datetime
    utilisateurs: list[dict[str, Any]]
    utilisation_formules: list[dict[str, Any]]
    profils: list[dict[str, Any]]
    offres: list[dict[str, Any]]
    matchings: list[dict[str, Any]]
    candidatures: list[dict[str, Any]]
    journaux: list[dict[str, Any]]
    cibles_benchmark: dict[str, Any]
    empreinte_sha256: str


def cardinalites_attendues(profil_dataset: ProfilDataset) -> dict[str, int]:
    """Retourne les cardinalités obligatoires pour ``small`` ou ``large``."""
    if profil_dataset not in _CARDINALITES:
        raise ValueError(f"Profil inconnu : {profil_dataset}")
    return dict(_CARDINALITES[profil_dataset])


def _calculer_empreinte_contenu(donnees: dict[str, Any]) -> str:
    payload = json.dumps(donnees, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _reculer_mois_aaaa_mm(ref: datetime, nb_mois: int) -> str:
    annee = ref.year
    mois = ref.month - nb_mois
    while mois <= 0:
        mois += 12
        annee -= 1
    return f"{annee:04d}-{mois:02d}"


def _construire_profil_cv(
    rng: random.Random,
    *,
    nom_complet: str,
    email: str,
    ville: str,
    domaine: dict[str, Any],
    titre: str,
    niveau_exp: int,
    date_reference: datetime,
) -> dict[str, Any]:
    techs = list(domaine["exigees"][:4])
    outils = list(domaine["souhaitees"][:3])
    if rng.random() < 0.5:
        techs.append("Git")

    mois_experience = 6 if niveau_exp == 0 else niveau_exp * 12
    date_debut_exp = _reculer_mois_aaaa_mm(date_reference, mois_experience)
    date_fin_form = _reculer_mois_aaaa_mm(date_reference, mois_experience + 3)
    date_debut_form = _reculer_mois_aaaa_mm(date_reference, mois_experience + 63)

    cv = ProfilCV(
        langue_cv="fr",
        identite={
            "nom_complet": nom_complet,
            "email": email,
            "telephone": None,
            "ville": ville,
            "pays": "Maroc",
            "liens": {"linkedin": None, "github": None, "portfolio": None},
        },
        titre_profil=titre,
        resume=f"Profil synthétique {titre} ({niveau_exp} ans d'expérience) pour évaluation.",
        competences={
            "techniques": techs,
            "outils": outils,
            "transversales": ["Rigueur", "Travail en équipe"],
        },
        experiences=[
            {
                "poste": titre,
                "entreprise": rng.choice(_ENTREPRISES_FICTIVES),
                "lieu": ville,
                "type_contrat": "cdi" if niveau_exp >= 1 else "stage",
                "date_debut": date_debut_exp,
                "date_fin": None,
                "en_cours": True,
                "missions": ["Conception et maintenance de pipelines et services logiciels."],
                "realisations": ["Automatisation des tests et suivi qualité."],
                "technologies": techs[:3],
            }
        ],
        formations=[
            {
                "diplome": domaine["formation"],
                "niveau": "Bac+5",
                "etablissement": "Université Synthétique d'Évaluation",
                "domaine": domaine["nom"],
                "lieu": ville,
                "date_debut": date_debut_form,
                "date_fin": date_fin_form,
                "en_cours": False,
                "mention": "Bien",
            }
        ],
        projets=[],
        langues=[
            {"langue": "Français", "niveau": "C1"},
            {"langue": "Anglais", "niveau": "B2"},
        ],
        certifications=[],
        centres_interet=[],
    )
    return cv.model_dump(mode="json")


def _compter_offres_termes(offres: list[dict[str, Any]]) -> dict[str, int]:
    comptes: dict[str, int] = {}
    for terme in _TERMES_FREQUENTS_TITRE + _TERMES_RARES_TITRE + _TERMES_ABSENTS:
        t_low = terme.lower()
        comptes[f"titre:{terme}"] = sum(1 for o in offres if t_low in o["titre"].lower())
    for terme in (_TERME_FREQUENT_ENTREPRISE, _TERME_RARE_ENTREPRISE) + _TERMES_ABSENTS:
        t_low = terme.lower()
        comptes[f"entreprise:{terme}"] = sum(
            1 for o in offres if t_low in o["entreprise"].lower()
        )
    return comptes


def generer_dataset(
    profil_dataset: ProfilDataset,
    *,
    seed: int = SEED_DEFAUT,
    date_reference: datetime = DATE_REFERENCE_DEFAUT,
) -> DatasetGenere:
    """Génère de façon 100 % déterministe le jeu de données complet en mémoire."""
    if date_reference.tzinfo is None:
        date_reference = date_reference.replace(tzinfo=timezone.utc)
    else:
        date_reference = date_reference.astimezone(timezone.utc)

    ref_naive = date_reference.replace(tzinfo=None)
    cibles = cardinalites_attendues(profil_dataset)
    rng = random.Random(seed)
    prefixe = "EVS" if profil_dataset == "small" else "EVL"
    domaine_mail = f"eval-{profil_dataset}.exemple.test"
    noms_formules = ("GRATUITE", "STANDARD", "PREMIUM")

    # 1. Utilisateurs (répartition sur les 3 formules)
    utilisateurs: list[dict[str, Any]] = []
    for idx in range(cibles["utilisateurs"]):
        num = idx + 1
        uid = f"USR-{prefixe}-{num:04d}"
        formule_nom = noms_formules[idx % 3]
        utilisateurs.append(
            {
                "id_utilisateur": uid,
                "formule_nom": formule_nom,
                "nom": f"Evaluateur{num:04d}",
                "prenom": f"Profil{num:04d}",
                "email": f"candidat.{num:04d}@{domaine_mail}",
                "mot_de_passe_hache": HASH_MOT_DE_PASSE_EVAL,
                "notifications_actives": True,
                "domaine_idx": idx % len(_DOMAINES),
                "ville": _VILLES[idx % len(_VILLES)],
                "niveau_exp": (idx % 6),
            }
        )

    # 2. Compteurs d'utilisation mensuels (3 mois par utilisateur)
    mois_refs: list[tuple[int, int]] = []
    ref_d = date_reference.date()
    for delta_m in (2, 1, 0):
        m = ref_d.month - delta_m
        a = ref_d.year
        while m <= 0:
            m += 12
            a -= 1
        mois_refs.append((m, a))

    utilisation_formules: list[dict[str, Any]] = []
    for idx, user in enumerate(utilisateurs):
        lim_offres, lim_lettres = QUOTAS_ATTENDUS_FORMULES[user["formule_nom"]]
        for pos_m, (mois, annee) in enumerate(mois_refs):
            if pos_m == 2 and idx % 5 == 0:
                nb_offres, nb_lettres = 0, 0
            elif pos_m == 2 and idx % 5 == 1 and lim_offres > 0:
                nb_offres, nb_lettres = lim_offres, lim_lettres
            elif lim_offres == -1:
                nb_offres = rng.randint(25, 180)
                nb_lettres = rng.randint(5, 45)
            else:
                nb_offres = rng.randint(0, max(1, lim_offres - 1))
                nb_lettres = rng.randint(0, max(1, lim_lettres - 1))

            utilisation_formules.append(
                {
                    "id_utilisateur": user["id_utilisateur"],
                    "mois": mois,
                    "annee": annee,
                    "nombre_offres_consultees": nb_offres,
                    "nombre_lettres_generees": nb_lettres,
                }
            )

    # 3. Profils (1-à-1 avec utilisateurs, validés par ProfilCV)
    profils: list[dict[str, Any]] = []
    for idx, user in enumerate(utilisateurs):
        domaine = _DOMAINES[user["domaine_idx"]]
        titre = domaine["titres_fr"][idx % len(domaine["titres_fr"])]
        nom_complet = f"{user['prenom']} {user['nom']}"
        profil_json = _construire_profil_cv(
            rng,
            nom_complet=nom_complet,
            email=user["email"],
            ville=user["ville"],
            domaine=domaine,
            titre=titre,
            niveau_exp=user["niveau_exp"],
            date_reference=date_reference,
        )
        statut_parsing = "SUCCES" if idx % 7 != 6 else "SUCCES_AVEC_AVERTISSEMENTS"
        profils.append(
            {
                "id_utilisateur": user["id_utilisateur"],
                "cv_id": f"CV-{prefixe}-{idx + 1:04d}",
                "statut_parsing": statut_parsing,
                "erreur": None,
                "metadata_ingestion": {
                    "source": "eval_synthetique",
                    "version": VERSION_GENERATEUR,
                    "langue": "fr",
                },
                "profil": profil_json,
                "texte_brut_nettoye": (
                    f"{titre} - {', '.join(domaine['exigees'][:4])} - {user['ville']}"
                ),
                "date_mise_a_jour": ref_naive - timedelta(days=rng.randint(1, 30)),
            }
        )

    # 4. Offres : publiées 30 à 89 jours avant date_reference, date_limite <= date_reference
    n_offres = cibles["offres"]
    offres: list[dict[str, Any]] = []
    nb_rares = 1 if profil_dataset == "small" else 25
    indices_rares_titre = set(range(0, nb_rares))
    indices_rares_ent = set(range(nb_rares, min(n_offres, 2 * nb_rares)))

    for idx in range(n_offres):
        num = idx + 1
        domaine = _DOMAINES[idx % len(_DOMAINES)]
        est_en = (idx % 10) >= 7
        base_titre = rng.choice(domaine["titres_en"] if est_en else domaine["titres_fr"])

        if idx in indices_rares_titre:
            mot_rare = _TERMES_RARES_TITRE[idx % len(_TERMES_RARES_TITRE)]
            titre = f"{base_titre} - {mot_rare} #{num}"
        elif idx % 5 == 0:
            mot_freq = _TERMES_FREQUENTS_TITRE[idx % len(_TERMES_FREQUENTS_TITRE)]
            titre = f"{base_titre} {mot_freq} ({domaine['nom']})"
        else:
            titre = f"{base_titre} ({domaine['nom']})"

        if idx in indices_rares_ent:
            entreprise = _TERME_RARE_ENTREPRISE
        elif idx % 6 == 0:
            entreprise = _TERME_FREQUENT_ENTREPRISE + " Analytics"
        else:
            entreprise = _ENTREPRISES_FICTIVES[idx % (len(_ENTREPRISES_FICTIVES) - 2)]

        date_pub = (ref_naive - timedelta(days=30 + (idx % 60))).date()
        date_lim = date_pub + timedelta(days=29)
        date_col = min(
            ref_naive,
            datetime.combine(date_pub, dt_time(10, 0))
            + timedelta(days=(idx % 5), hours=(idx % 12)),
        )
        source = "EvalSourceEN" if est_en else "EvalSourceFR"
        ref_ext = f"{prefixe}-OFF-{num:05d}"

        offres.append(
            {
                "source": source,
                "reference_externe": ref_ext,
                "titre": titre[:255],
                "entreprise": entreprise[:200],
                "ville": _VILLES[idx % len(_VILLES)],
                "description": (
                    f"Offre synthétique {ref_ext} chez {entreprise} pour {titre}. "
                    f"Compétences clés : {', '.join(domaine['exigees'][:4])}."
                ),
                "competences_demandees": {
                    "exigees": list(domaine["exigees"][:4]),
                    "souhaitees": list(domaine["souhaitees"][:2]),
                },
                "formation_demandee": domaine["formation"],
                "experience_demandee": f"{(idx % 5) + 1} ans",
                "type_contrat": _CONTRATS[idx % len(_CONTRATS)],
                "mode_travail": _MODES[idx % len(_MODES)],
                "date_publication": date_pub,
                "date_limite": date_lim,
                "url": f"https://eval.exemple.test/offres/{ref_ext}",
                "date_collecte": date_col,
            }
        )

    # 5. Matchings : garantit les offres cascade [0, 1] partagées par plusieurs users
    # et garantit scores < 50, == 50, > 50 + égalités au sein du même profil (u_idx=0)
    n_users = cibles["utilisateurs"]
    n_matchings = cibles["matching_resultats"]
    par_user_base = n_matchings // n_users
    reste_m = n_matchings % n_users
    matchings_par_user = [
        par_user_base + (1 if i < reste_m else 0) for i in range(n_users)
    ]

    scores_profil_0 = [25.0, 49.5, SEUIL_MATCHING_REF, 50.0, 75.0, 75.0, 82.5, 95.0]
    matchings: list[dict[str, Any]] = []
    matchings_indexes_par_user: list[list[int]] = [[] for _ in range(n_users)]
    offre_indices_pool = list(range(n_offres))
    compteur_m = 0

    for u_idx, nb_m in enumerate(matchings_par_user):
        user = utilisateurs[u_idx]
        prof_comp = set(profils[u_idx]["profil"]["competences"]["techniques"])

        # Garantit que les offres 0 et 1 sont incluses pour les 3 premiers utilisateurs
        fixes = [0, 1] if (u_idx < min(3, n_users) and nb_m >= 2) else []
        restantes_pool = [o for o in offre_indices_pool if o not in fixes]
        choisies = fixes + rng.sample(restantes_pool, nb_m - len(fixes))

        for pos_m_u, o_idx in enumerate(choisies):
            offre = offres[o_idx]
            exig = set(offre["competences_demandees"]["exigees"])
            souh = set(offre["competences_demandees"]["souhaitees"])
            communes = sorted(prof_comp & exig)
            manquantes = sorted(exig - prof_comp)
            souh_communes = sorted(prof_comp & souh)

            if u_idx == 0 and pos_m_u < len(scores_profil_0):
                score = scores_profil_0[pos_m_u]
            elif compteur_m % 11 == 0:
                score = 50.0
            elif compteur_m % 7 == 0:
                score = round(rng.uniform(15.0, 49.0), 1)
            else:
                score = round(rng.uniform(51.0, 98.0), 1)

            matchings_indexes_par_user[u_idx].append(len(matchings))
            matchings.append(
                {
                    "id_utilisateur": user["id_utilisateur"],
                    "reference_externe": offre["reference_externe"],
                    "score_matching": score,
                    "explication_score": (
                        f"Score synthétique d'évaluation ({score}/100) — "
                        f"{len(communes)} compétence(s) commune(s)."
                    ),
                    "details": {
                        "methode": "synthetique_eval",
                        "cosinus": round(score / 100.0, 3),
                        "competences_communes": communes,
                        "competences_manquantes": manquantes,
                        "competences_souhaitees_communes": souh_communes,
                        "ville_correspond": user["ville"] == offre["ville"],
                    },
                }
            )
            compteur_m += 1

    # 6. Candidatures : toutes placées dans [ref - 25j, ref - 1h] => strictement > date_pub
    n_cands = cibles["candidatures"]
    candidatures: list[dict[str, Any]] = []
    cands_par_user = [0] * n_users
    restant_c = n_cands
    nb_tres_actifs = max(1, n_users // 10)

    for u_idx in range(n_users):
        if restant_c == 0:
            break
        plafond_u = len(matchings_indexes_par_user[u_idx])
        cible_u = (
            min(plafond_u, max(2, (n_cands * 2) // n_users))
            if u_idx < nb_tres_actifs
            else min(plafond_u, max(1, n_cands // (2 * n_users)))
        )
        prise = min(cible_u, restant_c)
        cands_par_user[u_idx] = prise
        restant_c -= prise

    u_ptr = 0
    while restant_c > 0:
        plafond_u = len(matchings_indexes_par_user[u_ptr])
        if cands_par_user[u_ptr] < plafond_u:
            cands_par_user[u_ptr] += 1
            restant_c -= 1
        u_ptr = (u_ptr + 1) % n_users

    utilisateurs_entretien: list[str] = []
    utilisateurs_acceptes: list[str] = []
    fenetre_cand_debut = ref_naive - timedelta(days=25)

    for u_idx, nb_c in enumerate(cands_par_user):
        if nb_c == 0:
            continue
        user = utilisateurs[u_idx]
        m_indices = matchings_indexes_par_user[u_idx][:nb_c]
        a_entretien = (u_idx % 5 == 1)
        a_accepte = (u_idx % 5 == 2)

        for pos_c, m_idx in enumerate(m_indices):
            m = matchings[m_idx]
            est_derniere = pos_c == (nb_c - 1)
            # Progression strictement croissante dans [ref - 25j, ref - 1h]
            pas_minutes = max(1, (24 * 24 * 60) // max(1, nb_c))
            date_cand = fenetre_cand_debut + timedelta(
                minutes=(pos_c + 1) * min(pas_minutes, 360)
            )
            if date_cand > ref_naive - timedelta(minutes=30):
                date_cand = ref_naive - timedelta(minutes=30)

            if est_derniere and a_entretien:
                statut = "ENTRETIEN"
                utilisateurs_entretien.append(user["id_utilisateur"])
            elif est_derniere and a_accepte:
                statut = "ACCEPTE"
                user["notifications_actives"] = False
                utilisateurs_acceptes.append(user["id_utilisateur"])
            else:
                statut = "REFUS" if (pos_c % 4 == 3) else "POSTULEE"

            candidatures.append(
                {
                    "id_utilisateur": user["id_utilisateur"],
                    "reference_externe": m["reference_externe"],
                    "statut": statut,
                    "lettre_motivation": (
                        f"Lettre synthétique de {user['prenom']} pour l'offre "
                        f"{m['reference_externe']}."
                    ),
                    "date_creation": date_cand,
                }
            )

    # 7. Journal d'activité (volumes asymétriques, dates <= date_reference)
    n_journaux = cibles["journal_activite"]
    journaux: list[dict[str, Any]] = []
    journaux_par_user = [0] * n_users
    restant_j = n_journaux
    for u_idx in range(n_users):
        if restant_j == 0:
            break
        cible_j = (
            max(4, (n_journaux * 3) // (10 * nb_tres_actifs))
            if u_idx < nb_tres_actifs
            else max(1, n_journaux // (2 * n_users))
        )
        prise = min(cible_j, restant_j)
        journaux_par_user[u_idx] = prise
        restant_j -= prise

    u_ptr = 0
    while restant_j > 0:
        journaux_par_user[u_ptr] += 1
        restant_j -= 1
        u_ptr = (u_ptr + 1) % n_users

    set_entretien = set(utilisateurs_entretien)
    for u_idx, nb_j in enumerate(journaux_par_user):
        user = utilisateurs[u_idx]
        uid = user["id_utilisateur"]
        for j_idx in range(nb_j):
            cree_le = date_reference - timedelta(
                days=((nb_j - j_idx) % 60) + 1,
                hours=(j_idx * 3) % 24,
                minutes=(u_idx + j_idx) % 60,
            )
            if j_idx == nb_j - 1 and uid in set_entretien:
                agent_module = "regle_arret_postulation"
                type_action = "POSTULATION_BLOQUEE"
                statut_j = "AVERTISSEMENT"
                desc = "Postulation bloquée : objectif atteint (entretien obtenu)."
                cree_le = date_reference - timedelta(minutes=5)
            else:
                agent_module, type_action = _MODULES_JOURNAL[(u_idx + j_idx) % len(_MODULES_JOURNAL)]
                statut_j = ("SUCCES", "SUCCES", "SUCCES", "ECHEC", "EN_COURS")[
                    (u_idx + j_idx) % 5
                ]
                desc = f"Action synthétique {type_action} ({agent_module}) #{j_idx + 1}."

            journaux.append(
                {
                    "utilisateur_id": uid,
                    "agent_module": agent_module,
                    "type_action": type_action,
                    "statut": statut_j,
                    "description": desc,
                    "metadonnees": {"eval": True, "seq_logique": j_idx + 1},
                    "cree_le": cree_le,
                }
            )

    compteur_cands_offre: dict[str, int] = {}
    for c in candidatures:
        compteur_cands_offre[c["reference_externe"]] = (
            compteur_cands_offre.get(c["reference_externe"], 0) + 1
        )
    offres_cascade = [
        ref
        for ref, nb in sorted(
            compteur_cands_offre.items(), key=lambda kv: (-kv[1], kv[0])
        )[:3]
    ]

    utilisateurs_ordonnes_j = sorted(
        enumerate(journaux_par_user), key=lambda kv: (-kv[1], kv[0])
    )
    cibles_benchmark = {
        "termes_frequents_titre": list(_TERMES_FREQUENTS_TITRE),
        "terme_frequent_entreprise": _TERME_FREQUENT_ENTREPRISE,
        "termes_rares_titre": list(_TERMES_RARES_TITRE),
        "terme_rare_entreprise": _TERME_RARE_ENTREPRISE,
        "termes_absents": list(_TERMES_ABSENTS),
        "comptes_termes_recherche": _compter_offres_termes(offres),
        "utilisateurs_tres_actifs": [
            utilisateurs[idx]["id_utilisateur"] for idx, _ in utilisateurs_ordonnes_j[:3]
        ],
        "utilisateurs_peu_actifs": [
            utilisateurs[idx]["id_utilisateur"] for idx, _ in utilisateurs_ordonnes_j[-3:]
        ],
        "utilisateurs_regle_arret": utilisateurs_entretien[:5],
        "offres_cascade_references": offres_cascade,
    }

    contenu_canonique = {
        "version": VERSION_GENERATEUR,
        "profil_dataset": profil_dataset,
        "seed": seed,
        "date_reference": date_reference.isoformat(),
        "utilisateurs": utilisateurs,
        "utilisation_formules": utilisation_formules,
        "profils": profils,
        "offres": offres,
        "matchings": matchings,
        "candidatures": candidatures,
        "journaux": journaux,
    }
    empreinte = _calculer_empreinte_contenu(contenu_canonique)

    return DatasetGenere(
        profil_dataset=profil_dataset,
        seed=seed,
        date_reference=date_reference,
        utilisateurs=utilisateurs,
        utilisation_formules=utilisation_formules,
        profils=profils,
        offres=offres,
        matchings=matchings,
        candidatures=candidatures,
        journaux=journaux,
        cibles_benchmark=cibles_benchmark,
        empreinte_sha256=empreinte,
    )


def valider_donnees_generees(dataset: DatasetGenere) -> None:
    """Valide cardinalités, unicités, bornes CHECK, chronologie, quotas et benchmarks."""
    attendues = cardinalites_attendues(dataset.profil_dataset)
    reelles = {
        "utilisateurs": len(dataset.utilisateurs),
        "utilisation_formules": len(dataset.utilisation_formules),
        "profils": len(dataset.profils),
        "offres": len(dataset.offres),
        "matching_resultats": len(dataset.matchings),
        "candidatures": len(dataset.candidatures),
        "journal_activite": len(dataset.journaux),
    }
    for cle, nb in reelles.items():
        if nb != attendues[cle]:
            raise ValueError(
                f"Cardinalité invalide pour {cle} : attendu {attendues[cle]}, obtenu {nb}"
            )

    ref_naive = dataset.date_reference.replace(tzinfo=None)
    ref_date = dataset.date_reference.date()

    # Utilisateurs & Profils 1-à-1
    emails = {u["email"] for u in dataset.utilisateurs}
    uids = {u["id_utilisateur"] for u in dataset.utilisateurs}
    if len(emails) != len(dataset.utilisateurs) or len(uids) != len(dataset.utilisateurs):
        raise ValueError("Doublon détecté dans les utilisateurs générés.")
    users_by_id = {u["id_utilisateur"]: u for u in dataset.utilisateurs}

    profil_uids = {p["id_utilisateur"] for p in dataset.profils}
    if profil_uids != uids or len(dataset.profils) != len(dataset.utilisateurs):
        raise ValueError("Relation 1-à-1 utilisateurs/profils invalide.")
    for p in dataset.profils:
        if p["statut_parsing"] not in STATUTS_PARSING_AUTORISES:
            raise ValueError(f"Statut parsing invalide : {p['statut_parsing']}")
        if p["date_mise_a_jour"] > ref_naive:
            raise ValueError("date_mise_a_jour postérieure à date_reference.")

    # Compteurs mensuels & bornes quotas
    paires_uf = set()
    for uf in dataset.utilisation_formules:
        cle_uf = (uf["id_utilisateur"], uf["mois"], uf["annee"])
        if cle_uf in paires_uf or uf["id_utilisateur"] not in uids:
            raise ValueError(f"Compteur utilisation_formules invalide : {cle_uf}")
        paires_uf.add(cle_uf)
        if not (1 <= uf["mois"] <= 12):
            raise ValueError(f"Mois invalide : {uf['mois']}")
        if uf["nombre_offres_consultees"] < 0 or uf["nombre_lettres_generees"] < 0:
            raise ValueError("Compteur négatif dans utilisation_formules.")
        f_nom = users_by_id[uf["id_utilisateur"]]["formule_nom"]
        lim_o, lim_l = QUOTAS_ATTENDUS_FORMULES[f_nom]
        if lim_o >= 0 and uf["nombre_offres_consultees"] > lim_o:
            raise ValueError(f"Dépassement quota offres pour {f_nom}.")
        if lim_l >= 0 and uf["nombre_lettres_generees"] > lim_l:
            raise ValueError(f"Dépassement quota lettres pour {f_nom}.")

    # Offres & chronologie
    refs = {(o["source"], o["reference_externe"]) for o in dataset.offres}
    if len(refs) != len(dataset.offres):
        raise ValueError("Doublon (source, reference_externe) détecté dans offres.")
    offres_by_ref = {o["reference_externe"]: o for o in dataset.offres}
    for o in dataset.offres:
        if o["date_publication"] > o["date_limite"] or o["date_limite"] > ref_date:
            raise ValueError(f"Dates publication/limite incohérentes sur {o['reference_externe']}.")
        if o["date_collecte"] > ref_naive:
            raise ValueError(f"date_collecte postérieure à date_reference sur {o['reference_externe']}.")

    # Matchings & scores (avec égalités sur même profil)
    paires_m = set()
    scores_par_user: dict[str, list[float]] = {}
    for m in dataset.matchings:
        paire = (m["id_utilisateur"], m["reference_externe"])
        if paire in paires_m or m["id_utilisateur"] not in uids or m["reference_externe"] not in offres_by_ref:
            raise ValueError(f"Matching invalide ou dupliqué : {paire}")
        paires_m.add(paire)
        if not (0.0 <= m["score_matching"] <= 100.0):
            raise ValueError(f"Score hors bornes [0, 100] : {m['score_matching']}")
        scores_par_user.setdefault(m["id_utilisateur"], []).append(m["score_matching"])

    if not any(len(s) != len(set(s)) for s in scores_par_user.values()):
        raise ValueError("Aucune égalité de score détectée au sein d'un même profil.")

    # Candidatures, statuts, chronologie et règle d'arrêt
    paires_c = set()
    cands_par_user: dict[str, list[dict[str, Any]]] = {}
    statuts_vus = set()
    for c in dataset.candidatures:
        paire = (c["id_utilisateur"], c["reference_externe"])
        if paire in paires_c or paire not in paires_m:
            raise ValueError(f"Candidature invalide ou orpheline : {paire}")
        paires_c.add(paire)
        if c["statut"] not in STATUTS_CANDIDATURE_AUTORISES:
            raise ValueError(f"Statut candidature invalide : {c['statut']}")
        statuts_vus.add(c["statut"])
        offre = offres_by_ref[c["reference_externe"]]
        if c["date_creation"].date() <= offre["date_publication"] or c["date_creation"] > ref_naive:
            raise ValueError(f"Chronologie candidature/offre invalide sur {paire}.")
        cands_par_user.setdefault(c["id_utilisateur"], []).append(c)

    if statuts_vus != set(STATUTS_CANDIDATURE_AUTORISES):
        raise ValueError(f"Tous les statuts doivent être présents : {statuts_vus}")

    for uid, cands in cands_par_user.items():
        if len(cands) > len(scores_par_user.get(uid, [])):
            raise ValueError(f"L'utilisateur {uid} a plus de candidatures que de matchings.")
        entretiens = [c["date_creation"] for c in cands if c["statut"] == "ENTRETIEN"]
        if entretiens:
            premiere_ent = min(entretiens)
            if any(c["date_creation"] > premiere_ent for c in cands if c["statut"] == "POSTULEE"):
                raise ValueError(f"Règle d'arrêt violée pour {uid}.")
        if any(c["statut"] == "ACCEPTE" for c in cands):
            if users_by_id[uid]["notifications_actives"] is not False:
                raise ValueError(f"notifications_actives doit être False pour ACCEPTE ({uid}).")

    # Journaux & chronologie
    for j in dataset.journaux:
        if j["utilisateur_id"] not in uids:
            raise ValueError(f"utilisateur_id journal inconnu : {j['utilisateur_id']}")
        if j["statut"] not in STATUTS_JOURNAL_AUTORISES:
            raise ValueError(f"Statut journal invalide : {j['statut']}")
        if j["cree_le"] > dataset.date_reference:
            raise ValueError("Entrée journal postérieure à date_reference.")

    # Cibles cascade
    refs_cascade = dataset.cibles_benchmark.get("offres_cascade_references") or []
    if not refs_cascade:
        raise ValueError("Aucune offre cible cascade identifiée.")


def valider_url_evaluation(database_url: str, profil_dataset: ProfilDataset) -> str:
    """Valide strictement l'URL cible sans exposer d'identifiants."""
    if not database_url or not database_url.strip():
        raise ErreurSecuriteEvaluation(
            "URL PostgreSQL explicite requise (--database-url ou EVAL_DATABASE_URL)."
        )
    url = make_url(database_url.strip())
    if not url.drivername.startswith("postgresql"):
        raise ErreurSecuriteEvaluation(
            f"Pilote non autorisé ({url.drivername}) : PostgreSQL uniquement."
        )
    if url.query:
        raise ErreurSecuriteEvaluation(
            "Les paramètres query dans l'URL de connexion ne sont pas autorisés."
        )
    if url.host != HOTE_AUTORISE or url.port != PORT_AUTORISE:
        raise ErreurSecuriteEvaluation(
            f"Hôte/port non autorisé ({url.host}:{url.port}) : "
            f"seul {HOTE_AUTORISE}:{PORT_AUTORISE} est autorisé."
        )
    db_attendue = BASES_AUTORISEES[profil_dataset]
    if url.database != db_attendue:
        raise ErreurSecuriteEvaluation(
            f"Base '{url.database}' refusée pour le profil '{profil_dataset}' "
            f"(attendu : '{db_attendue}')."
        )
    return db_attendue


def creer_moteur_evaluation(database_url: str, profil_dataset: ProfilDataset) -> Engine:
    """Crée un moteur SQLAlchemy dédié après validation stricte de l'URL."""
    valider_url_evaluation(database_url, profil_dataset)
    return create_engine(database_url, pool_pre_ping=True)


def verifier_cible_postgresql(
    conn: Connection,
    profil_dataset: ProfilDataset,
) -> dict[str, int]:
    """Vérifie la base réelle, la révision Alembic, le schéma, les formules et la vacuité."""
    if conn.dialect.name != "postgresql":
        raise ErreurSecuriteEvaluation(
            f"Dialecte non autorisé ({conn.dialect.name}) : PostgreSQL requis."
        )
    db_attendue = BASES_AUTORISEES[profil_dataset]
    db_reelle = conn.execute(text("SELECT current_database()")).scalar()
    if db_reelle != db_attendue:
        raise ErreurSecuriteEvaluation(
            f"current_database()='{db_reelle}' ne correspond pas à '{db_attendue}'."
        )

    rev = detecter_revision_alembic(conn)
    if rev != REVISION_INDEXATION_FINALE:
        raise ErreurSecuriteEvaluation(
            f"Révision Alembic invalide ({rev!r}) : "
            f"attendu '{REVISION_INDEXATION_FINALE}'."
        )

    problemes = verifier_compatibilite_schema(conn, Base.metadata, verifier_pg_trgm=True)
    if problemes:
        raise ErreurSecuriteEvaluation(
            "Schéma PostgreSQL incompatible :\n - " + "\n - ".join(problemes)
        )

    formules_rows = conn.execute(
        select(
            Formule.id_formule,
            Formule.nom,
            Formule.limite_offres,
            Formule.limite_lettres,
            Formule.matching_ia,
            Formule.active,
        )
    ).all()
    if len(formules_rows) != len(QUOTAS_ATTENDUS_FORMULES):
        raise ErreurSecuriteEvaluation(
            f"Nombre de formules invalide ({len(formules_rows)}) : "
            f"seules les {len(QUOTAS_ATTENDUS_FORMULES)} formules attendues doivent exister."
        )

    formules_map: dict[str, int] = {}
    for id_f, nom, lim_o, lim_l, matching_ia, active in formules_rows:
        if nom not in QUOTAS_ATTENDUS_FORMULES:
            raise ErreurSecuriteEvaluation(f"Formule inattendue en base : {nom}")
        att_o, att_l = QUOTAS_ATTENDUS_FORMULES[nom]
        if (lim_o, lim_l) != (att_o, att_l) or not matching_ia or not active:
            raise ErreurSecuriteEvaluation(
                f"Configuration invalide pour la formule {nom}."
            )
        formules_map[nom] = id_f

    tables_metier = (
        Utilisateur,
        UtilisationFormule,
        Profil,
        Offre,
        MatchingResultat,
        Candidature,
        JournalActivite,
    )
    for modele in tables_metier:
        nb = conn.execute(select(func.count()).select_from(modele)).scalar() or 0
        if nb > 0:
            raise ErreurSecuriteEvaluation(
                f"La table '{modele.__tablename__}' contient déjà {nb} ligne(s). "
                "Insertion refusée pour éviter toute altération."
            )

    return formules_map


def _inserer_par_lots(
    conn: Connection,
    table: Any,
    lignes: list[dict[str, Any]],
    *,
    taille_lot: int,
    colonnes_retour: tuple[Any, ...] | None = None,
) -> list[tuple[Any, ...]]:
    if taille_lot <= 0:
        raise ValueError("La taille de lot doit être strictement positive.")
    if not lignes:
        return []
    nb_cols = max(1, len(lignes[0]))
    lot_effectif = max(1, min(taille_lot, 60000 // nb_cols))
    resultats: list[tuple[Any, ...]] = []
    for debut in range(0, len(lignes), lot_effectif):
        chunk = lignes[debut : debut + lot_effectif]
        stmt = pg_insert(table).values(chunk)
        if colonnes_retour is not None:
            stmt = stmt.returning(*colonnes_retour)
            rows = conn.execute(stmt).all()
            resultats.extend(tuple(r) for r in rows)
        else:
            conn.execute(stmt)
    return resultats


def charger_dataset_postgresql(
    engine: Engine,
    dataset: DatasetGenere,
    *,
    taille_lot: int = TAILLE_LOT_DEFAUT,
) -> dict[str, Any]:
    """Insère atomiquement le dataset dans une base PostgreSQL d'évaluation vérifiée."""
    if taille_lot <= 0:
        raise ValueError("La taille de lot doit être strictement positive.")
    if engine.dialect.name != "postgresql":
        raise ErreurSecuriteEvaluation(
            f"Dialecte non autorisé ({engine.dialect.name}) : PostgreSQL uniquement."
        )
    valider_url_evaluation(
        engine.url.render_as_string(hide_password=False),
        dataset.profil_dataset,
    )
    valider_donnees_generees(dataset)
    debut_perf = time.perf_counter()

    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": EVAL_LOCK_KEY})
        formules_map = verifier_cible_postgresql(conn, dataset.profil_dataset)

        lignes_users = [
            {
                "id_utilisateur": u["id_utilisateur"],
                "id_formule": formules_map[u["formule_nom"]],
                "nom": u["nom"],
                "prenom": u["prenom"],
                "email": u["email"],
                "mot_de_passe_hache": u["mot_de_passe_hache"],
                "notifications_actives": u["notifications_actives"],
            }
            for u in dataset.utilisateurs
        ]
        _inserer_par_lots(conn, Utilisateur.__table__, lignes_users, taille_lot=taille_lot)

        _inserer_par_lots(
            conn,
            UtilisationFormule.__table__,
            dataset.utilisation_formules,
            taille_lot=taille_lot,
        )

        ret_profils = _inserer_par_lots(
            conn,
            Profil.__table__,
            dataset.profils,
            taille_lot=taille_lot,
            colonnes_retour=(Profil.id_profil, Profil.id_utilisateur),
        )
        profil_id_par_user = {uid: id_p for id_p, uid in ret_profils}

        ret_offres = _inserer_par_lots(
            conn,
            Offre.__table__,
            dataset.offres,
            taille_lot=taille_lot,
            colonnes_retour=(Offre.id_offre, Offre.reference_externe),
        )
        offre_id_par_ref = {ref: id_o for id_o, ref in ret_offres}

        lignes_matchings = [
            {
                "id_profil": profil_id_par_user[m["id_utilisateur"]],
                "id_offre": offre_id_par_ref[m["reference_externe"]],
                "score_matching": m["score_matching"],
                "explication_score": m["explication_score"],
                "details": m["details"],
            }
            for m in dataset.matchings
        ]
        ret_matchings = _inserer_par_lots(
            conn,
            MatchingResultat.__table__,
            lignes_matchings,
            taille_lot=taille_lot,
            colonnes_retour=(
                MatchingResultat.id_matching,
                MatchingResultat.id_profil,
                MatchingResultat.id_offre,
            ),
        )
        matching_id_par_paire = {
            (id_p, id_o): id_m for id_m, id_p, id_o in ret_matchings
        }

        lignes_cands = [
            {
                "id_matching": matching_id_par_paire[
                    (
                        profil_id_par_user[c["id_utilisateur"]],
                        offre_id_par_ref[c["reference_externe"]],
                    )
                ],
                "statut": c["statut"],
                "lettre_motivation": c["lettre_motivation"],
                "date_creation": c["date_creation"],
            }
            for c in dataset.candidatures
        ]
        _inserer_par_lots(conn, Candidature.__table__, lignes_cands, taille_lot=taille_lot)

        _inserer_par_lots(
            conn, JournalActivite.__table__, dataset.journaux, taille_lot=taille_lot
        )

        attendues = cardinalites_attendues(dataset.profil_dataset)
        comptes_reels = {
            "formules": conn.execute(select(func.count()).select_from(Formule)).scalar() or 0,
            "utilisateurs": conn.execute(select(func.count()).select_from(Utilisateur)).scalar() or 0,
            "profils": conn.execute(select(func.count()).select_from(Profil)).scalar() or 0,
            "offres": conn.execute(select(func.count()).select_from(Offre)).scalar() or 0,
            "matching_resultats": (
                conn.execute(select(func.count()).select_from(MatchingResultat)).scalar() or 0
            ),
            "candidatures": conn.execute(select(func.count()).select_from(Candidature)).scalar() or 0,
            "journal_activite": (
                conn.execute(select(func.count()).select_from(JournalActivite)).scalar() or 0
            ),
            "utilisation_formules": (
                conn.execute(select(func.count()).select_from(UtilisationFormule)).scalar() or 0
            ),
        }
        if comptes_reels != attendues:
            raise RuntimeError(
                f"Échec vérification cardinalités post-insertion : {comptes_reels} != {attendues}"
            )

    duree_s = round(time.perf_counter() - debut_perf, 4)
    return construire_manifeste(
        dataset,
        comptes_reels=comptes_reels,
        duree_insertion_secondes=duree_s,
        mode="postgresql",
    )


def construire_manifeste(
    dataset: DatasetGenere,
    *,
    comptes_reels: dict[str, int] | None = None,
    duree_insertion_secondes: float | None = None,
    mode: str = "dry-run",
) -> dict[str, Any]:
    """Produit le manifeste JSON sans aucune information sensible."""
    rep_formules: dict[str, int] = {}
    for u in dataset.utilisateurs:
        rep_formules[u["formule_nom"]] = rep_formules.get(u["formule_nom"], 0) + 1

    rep_statuts: dict[str, int] = {}
    for c in dataset.candidatures:
        rep_statuts[c["statut"]] = rep_statuts.get(c["statut"], 0) + 1

    scores = [m["score_matching"] for m in dataset.matchings]
    dist_scores = {
        "inferieur_seuil": sum(1 for s in scores if s < SEUIL_MATCHING_REF),
        "egal_seuil": sum(1 for s in scores if s == SEUIL_MATCHING_REF),
        "superieur_seuil": sum(1 for s in scores if s > SEUIL_MATCHING_REF),
        "min": min(scores) if scores else None,
        "max": max(scores) if scores else None,
    }

    vols_j: dict[str, int] = {u["id_utilisateur"]: 0 for u in dataset.utilisateurs}
    for j in dataset.journaux:
        vols_j[j["utilisateur_id"]] += 1
    valeurs_j = list(vols_j.values())

    vols_m: dict[str, int] = {u["id_utilisateur"]: 0 for u in dataset.utilisateurs}
    for m in dataset.matchings:
        vols_m[m["id_utilisateur"]] += 1
    valeurs_m = list(vols_m.values())

    vols_c: dict[str, int] = {u["id_utilisateur"]: 0 for u in dataset.utilisateurs}
    for c in dataset.candidatures:
        vols_c[c["id_utilisateur"]] += 1
    valeurs_c = list(vols_c.values())

    return {
        "version_generateur": VERSION_GENERATEUR,
        "mode": mode,
        "profil": dataset.profil_dataset,
        "seed": dataset.seed,
        "date_reference_utc": dataset.date_reference.isoformat(),
        "revision_alembic_attendue": REVISION_INDEXATION_FINALE,
        "cardinalites_attendues": cardinalites_attendues(dataset.profil_dataset),
        "cardinalites_reelles": comptes_reels,
        "repartition_formules": rep_formules,
        "repartition_statuts_candidatures": rep_statuts,
        "distribution_scores": dist_scores,
        "distribution_matchings_par_utilisateur": {
            "min": min(valeurs_m),
            "max": max(valeurs_m),
            "moyenne": round(sum(valeurs_m) / len(valeurs_m), 2),
        },
        "distribution_candidatures_par_utilisateur": {
            "min": min(valeurs_c),
            "max": max(valeurs_c),
            "moyenne": round(sum(valeurs_c) / len(valeurs_c), 2),
        },
        "distribution_activite_journal": {
            "min_par_utilisateur": min(valeurs_j),
            "max_par_utilisateur": max(valeurs_j),
            "moyenne": round(sum(valeurs_j) / len(valeurs_j), 2),
        },
        "cibles_benchmark": dataset.cibles_benchmark,
        "empreinte_contenu_sha256": dataset.empreinte_sha256,
        "duree_insertion_secondes": duree_insertion_secondes,
    }


def ecrire_manifeste(manifeste: dict[str, Any], chemin: Path) -> None:
    """Écrit le manifeste JSON sur disque (création du dossier parent si besoin)."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(
        json.dumps(manifeste, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
