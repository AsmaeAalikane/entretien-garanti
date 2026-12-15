"""Moteur de benchmarks PostgreSQL Avant/Après (Phase 4 — Tâche E3)."""

from __future__ import annotations

import csv
import hashlib
import json
import statistics
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import Connection, Engine, create_engine, func, inspect, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import make_url

from app.database.base import Base
from app.database.init_db import (
    REVISION_HISTORIQUE_BASE,
    REVISION_INDEXATION_FINALE,
    detecter_revision_alembic,
    verifier_compatibilite_schema,
)
from app.database.schema_historique import HISTORICAL_METADATA_718B4BFD4FCB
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

HOTE_AUTORISE = "127.0.0.1"
PORT_AUTORISE = 5544

BASES_BENCHMARK_AUTORISEES: dict[str, tuple[str, str]] = {
    "before": ("entretien_e3_bench_before", REVISION_HISTORIQUE_BASE),
    "after": ("entretien_e3_bench_after", REVISION_INDEXATION_FINALE),
}

INDEX_HISTORIQUES_REDONDANTS = {
    ("utilisateurs", "ix_utilisateurs_email"),
    ("journal_activite", "ix_journal_activite_id"),
}
INDEX_INTERMEDIAIRE_SUPPRIME = {
    ("journal_activite", "ix_journal_activite_user_cree_le_id"),
}
INDEX_PHASE2_NOUVEAUX = {
    ("matching_resultats", "ix_matching_resultats_id_offre"),
    ("offres", "ix_offres_titre_trgm"),
    ("offres", "ix_offres_entreprise_trgm"),
}

CARDINALITES_LARGE_ATTENDUES: dict[str, int] = {
    "formules": 3,
    "utilisateurs": 500,
    "profils": 500,
    "offres": 10000,
    "matching_resultats": 100000,
    "candidatures": 25000,
    "journal_activite": 100000,
    "utilisation_formules": 1500,
}

WARMUP_DEFAUT = 3
RUNS_DEFAUT = 10
SEUIL_PRECISION_MS = 0.05


class ErreurSecuriteBenchmark(RuntimeError):
    """Levée si l'environnement cible de benchmark ne respecte pas les garde-fous."""


class ErreurEquivalenceBenchmark(RuntimeError):
    """Levée si BEFORE et AFTER retournent des résultats fonctionnels différents."""


@dataclass(frozen=True)
class ScenarioSQL:
    """Définition d'un scénario de benchmark SQL."""

    id: str
    groupe: Literal["Q1", "Q2", "Q3", "Q4"]
    exploratoire: bool
    description: str
    sql: str
    params: dict[str, Any]
    sql_count: str | None = None


def valider_url_benchmark(
    database_url: str, role: Literal["before", "after"]
) -> str:
    """Valide strictement l'URL de benchmark sans exposer les identifiants."""
    if role not in BASES_BENCHMARK_AUTORISEES:
        raise ValueError(f"Rôle inconnu : {role}")
    if not database_url or not database_url.strip():
        raise ErreurSecuriteBenchmark(f"URL PostgreSQL requise pour '{role}'.")
    url = make_url(database_url.strip())
    if not url.drivername.startswith("postgresql"):
        raise ErreurSecuriteBenchmark(
            f"Pilote non autorisé ({url.drivername}) : PostgreSQL uniquement."
        )
    if url.query:
        raise ErreurSecuriteBenchmark(
            "Les paramètres query dans l'URL ne sont pas autorisés."
        )
    if url.host != HOTE_AUTORISE or url.port != PORT_AUTORISE:
        raise ErreurSecuriteBenchmark(
            f"Hôte/port non autorisé ({url.host}:{url.port}) : "
            f"seul {HOTE_AUTORISE}:{PORT_AUTORISE} est autorisé."
        )
    db_attendue, _ = BASES_BENCHMARK_AUTORISEES[role]
    if url.database != db_attendue:
        raise ErreurSecuriteBenchmark(
            f"Base '{url.database}' refusée pour '{role}' (attendu : '{db_attendue}')."
        )
    return db_attendue


def creer_moteur_benchmark(
    database_url: str, role: Literal["before", "after"]
) -> Engine:
    """Crée un moteur SQLAlchemy dédié après validation stricte de l'URL."""
    valider_url_benchmark(database_url, role)
    return create_engine(database_url, pool_pre_ping=True)


def _verifier_moteur_public(engine: Engine, role: Literal["before", "after"]) -> None:
    if engine.dialect.name != "postgresql":
        raise ErreurSecuriteBenchmark(
            f"Dialecte non autorisé ({engine.dialect.name}) : PostgreSQL uniquement."
        )
    valider_url_benchmark(engine.url.render_as_string(hide_password=False), role)


def _verifier_index_specifiques_role(
    conn: Connection, role: Literal["before", "after"]
) -> None:
    inspecteur = inspect(conn)
    presents: set[tuple[str, str]] = set()
    for tbl in ("utilisateurs", "journal_activite", "matching_resultats", "offres"):
        for idx in inspecteur.get_indexes(tbl):
            if idx.get("name"):
                presents.add((tbl, idx["name"]))

    if role == "before":
        manquants = INDEX_HISTORIQUES_REDONDANTS - presents
        intrus = (INDEX_PHASE2_NOUVEAUX | INDEX_INTERMEDIAIRE_SUPPRIME) & presents
        if manquants or intrus:
            raise ErreurSecuriteBenchmark(
                f"Index incompatibles sur BEFORE : manquants={sorted(manquants)}, "
                f"inattendus={sorted(intrus)}"
            )
    else:
        manquants = INDEX_PHASE2_NOUVEAUX - presents
        intrus = (INDEX_HISTORIQUES_REDONDANTS | INDEX_INTERMEDIAIRE_SUPPRIME) & presents
        if manquants or intrus:
            raise ErreurSecuriteBenchmark(
                f"Index incompatibles sur AFTER : manquants={sorted(manquants)}, "
                f"inattendus={sorted(intrus)}"
            )


def verifier_base_benchmark(
    conn: Connection, role: Literal["before", "after"]
) -> dict[str, Any]:
    """Vérifie dialecte, base, révision, schéma, index spécifiques et cardinalités."""
    if conn.dialect.name != "postgresql":
        raise ErreurSecuriteBenchmark(
            f"Dialecte non autorisé ({conn.dialect.name}) : PostgreSQL uniquement."
        )
    db_attendue, rev_attendue = BASES_BENCHMARK_AUTORISEES[role]
    db_reelle = conn.execute(text("SELECT current_database()")).scalar()
    if db_reelle != db_attendue:
        raise ErreurSecuriteBenchmark(
            f"current_database()='{db_reelle}' ne correspond pas à '{db_attendue}'."
        )

    rev_reelle = detecter_revision_alembic(conn)
    if rev_reelle != rev_attendue:
        raise ErreurSecuriteBenchmark(
            f"Révision Alembic invalide pour '{role}' ({rev_reelle!r}) : "
            f"attendu '{rev_attendue}'."
        )

    if role == "before":
        problemes = verifier_compatibilite_schema(conn, HISTORICAL_METADATA_718B4BFD4FCB)
    else:
        problemes = verifier_compatibilite_schema(
            conn, Base.metadata, verifier_pg_trgm=True
        )
    if problemes:
        raise ErreurSecuriteBenchmark(
            f"Schéma '{role}' incompatible :\n - " + "\n - ".join(problemes)
        )

    _verifier_index_specifiques_role(conn, role)

    modeles = {
        "formules": Formule,
        "utilisateurs": Utilisateur,
        "profils": Profil,
        "offres": Offre,
        "matching_resultats": MatchingResultat,
        "candidatures": Candidature,
        "journal_activite": JournalActivite,
        "utilisation_formules": UtilisationFormule,
    }
    cardinalites = {
        nom: int(conn.execute(select(func.count()).select_from(mod)).scalar() or 0)
        for nom, mod in modeles.items()
    }
    if cardinalites != CARDINALITES_LARGE_ATTENDUES:
        raise ErreurSecuriteBenchmark(
            f"Cardinalités invalides sur '{role}' : {cardinalites} != {CARDINALITES_LARGE_ATTENDUES}"
        )

    version_pg = conn.execute(text("SHOW server_version")).scalar()
    return {
        "base": db_reelle,
        "revision_alembic": rev_reelle,
        "version_postgresql": str(version_pg),
        "cardinalites": cardinalites,
    }


def _verifier_et_valider_paire_moteurs(
    eng_before: Engine,
    eng_after: Engine,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Valide les deux moteurs, leurs schémas/index et l'empreinte logique complète."""
    _verifier_moteur_public(eng_before, "before")
    _verifier_moteur_public(eng_after, "after")
    with eng_before.connect() as cb, eng_after.connect() as ca:
        meta_b = verifier_base_benchmark(cb, "before")
        meta_a = verifier_base_benchmark(ca, "after")
        emp_b = empreinte_logique_base(cb)
        emp_a = empreinte_logique_base(ca)
    if emp_b != emp_a:
        raise ErreurSecuriteBenchmark(
            f"Contenu logique différent entre BEFORE et AFTER : {emp_b[:16]} != {emp_a[:16]}"
        )
    return meta_b, meta_a, emp_b


def empreinte_logique_base(conn: Connection) -> str:
    """Calcule une empreinte SHA-256 complète de toutes les colonnes ordonnées par PK."""
    hasher = hashlib.sha256()
    requetes_ordonnees = (
        (
            "formules",
            "SELECT id_formule, nom, description, limite_offres, limite_lettres, "
            "matching_ia, active FROM formules ORDER BY id_formule",
        ),
        (
            "utilisateurs",
            "SELECT id_utilisateur, id_formule, nom, prenom, email, "
            "mot_de_passe_hache, notifications_actives "
            "FROM utilisateurs ORDER BY id_utilisateur",
        ),
        (
            "utilisation_formules",
            "SELECT id_utilisation, id_utilisateur, mois, annee, "
            "nombre_offres_consultees, nombre_lettres_generees "
            "FROM utilisation_formules ORDER BY id_utilisation",
        ),
        (
            "profils",
            "SELECT id_profil, id_utilisateur, cv_id, statut_parsing, erreur, "
            "metadata_ingestion, profil, texte_brut_nettoye, date_mise_a_jour "
            "FROM profils ORDER BY id_profil",
        ),
        (
            "offres",
            "SELECT id_offre, source, reference_externe, titre, entreprise, ville, "
            "description, competences_demandees, formation_demandee, experience_demandee, "
            "type_contrat, mode_travail, date_publication, date_limite, url, date_collecte "
            "FROM offres ORDER BY id_offre",
        ),
        (
            "matching_resultats",
            "SELECT id_matching, id_profil, id_offre, score_matching, "
            "explication_score, details FROM matching_resultats ORDER BY id_matching",
        ),
        (
            "candidatures",
            "SELECT id_candidature, id_matching, statut, lettre_motivation, date_creation "
            "FROM candidatures ORDER BY id_candidature",
        ),
        (
            "journal_activite",
            "SELECT id, utilisateur_id, agent_module, type_action, statut, "
            "description, metadonnees, cree_le FROM journal_activite ORDER BY id",
        ),
    )
    for nom_tbl, sql in requetes_ordonnees:
        hasher.update(nom_tbl.encode("utf-8"))
        res = conn.execution_options(stream_results=True).execute(text(sql))
        try:
            while True:
                batch = res.fetchmany(2000)
                if not batch:
                    break
                bloc = json.dumps(
                    [tuple(r) for r in batch],
                    sort_keys=True,
                    default=str,
                    ensure_ascii=False,
                )
                hasher.update(bloc.encode("utf-8"))
        finally:
            res.close()
    return hasher.hexdigest()


def collecter_tailles_index(conn: Connection) -> dict[str, Any]:
    """Relève la taille individuelle de chaque index et le total public."""
    lignes = conn.execute(
        text(
            "SELECT "
            "    t.relname AS table_name, "
            "    i.relname AS index_name, "
            "    pg_relation_size(i.oid) AS index_bytes "
            "FROM pg_index ix "
            "JOIN pg_class t ON t.oid = ix.indrelid "
            "JOIN pg_class i ON i.oid = ix.indexrelid "
            "JOIN pg_namespace n ON n.oid = t.relnamespace "
            "WHERE n.nspname = 'public' "
            "ORDER BY t.relname, i.relname"
        )
    ).mappings()
    par_index: list[dict[str, Any]] = []
    total_bytes = 0
    for row in lignes:
        b = int(row["index_bytes"])
        total_bytes += b
        par_index.append(
            {
                "table": row["table_name"],
                "index": row["index_name"],
                "bytes": b,
            }
        )
    return {"total_bytes": total_bytes, "indexes": par_index}


def comparer_tailles_index(
    tailles_before: dict[str, Any], tailles_after: dict[str, Any]
) -> dict[str, Any]:
    """Calcule la différence totale d'espace index en octets et pourcentage."""
    b_bytes = int(tailles_before["total_bytes"])
    a_bytes = int(tailles_after["total_bytes"])
    diff_bytes = a_bytes - b_bytes
    diff_pct = round((diff_bytes / b_bytes) * 100.0, 2) if b_bytes > 0 else None
    return {
        "before_total_bytes": b_bytes,
        "after_total_bytes": a_bytes,
        "difference_bytes": diff_bytes,
        "difference_pourcent": diff_pct,
    }


def _collecter_noeuds_plan(noeud: dict[str, Any], scans: list[str], indexes: list[str]) -> bool:
    ntype = noeud.get("Node Type")
    has_sort = ntype in ("Sort", "Incremental Sort")
    if ntype and "Scan" in ntype:
        scans.append(ntype)
    idx_name = noeud.get("Index Name")
    if idx_name:
        indexes.append(idx_name)
    for enfant in noeud.get("Plans") or []:
        if _collecter_noeuds_plan(enfant, scans, indexes):
            has_sort = True
    return has_sort


def parser_explain_json(explain_payload: Any) -> dict[str, Any]:
    """Extrait métriques, scans, index, tris, buffers (sans double comptage) et triggers."""
    if isinstance(explain_payload, str):
        explain_payload = json.loads(explain_payload)
    if not isinstance(explain_payload, list) or not explain_payload:
        raise ValueError("Payload EXPLAIN JSON invalide ou vide.")

    racine = explain_payload[0]
    plan = racine.get("Plan")
    if not isinstance(plan, dict):
        raise ValueError("Nœud 'Plan' manquant dans EXPLAIN JSON.")

    scans: list[str] = []
    indexes: list[str] = []
    has_sort = _collecter_noeuds_plan(plan, scans, indexes)

    buffers = {
        "shared_hit": int(plan.get("Shared Hit Blocks", 0)),
        "shared_read": int(plan.get("Shared Read Blocks", 0)),
        "shared_dirtied": int(plan.get("Shared Dirtied Blocks", 0)),
        "shared_written": int(plan.get("Shared Written Blocks", 0)),
    }

    triggers_bruts = racine.get("Triggers") or []
    triggers = [
        {
            "name": t.get("Trigger Name"),
            "time_ms": float(t.get("Time", 0.0)),
            "calls": int(t.get("Calls", 0)),
        }
        for t in triggers_bruts
    ]

    return {
        "planning_time_ms": float(racine.get("Planning Time", 0.0)),
        "execution_time_ms": float(racine.get("Execution Time", 0.0)),
        "actual_rows": int(plan.get("Actual Rows", 0)),
        "scan_types": list(dict.fromkeys(scans)),
        "indexes_used": list(dict.fromkeys(indexes)),
        "has_sort": has_sort,
        "buffers": buffers,
        "triggers": triggers,
        "trigger_total_time_ms": round(sum(t["time_ms"] for t in triggers), 4),
        "trigger_total_calls": sum(t["calls"] for t in triggers),
        "raw_plan": racine,
    }


def calculer_statistiques(valeurs: list[float]) -> dict[str, float]:
    """Calcule médiane, moyenne, min, max, écart-type et IQR."""
    if not valeurs:
        raise ValueError("Impossible de calculer des statistiques sur une liste vide.")
    if len(valeurs) >= 2:
        q = statistics.quantiles(valeurs, n=4)
        iqr = round(q[2] - q[0], 4)
        stdev = round(statistics.stdev(valeurs), 4)
    else:
        iqr = 0.0
        stdev = 0.0
    return {
        "median": round(statistics.median(valeurs), 4),
        "mean": round(statistics.mean(valeurs), 4),
        "min": round(min(valeurs), 4),
        "max": round(max(valeurs), 4),
        "stdev": stdev,
        "iqr": iqr,
    }


def calculer_gain(median_before: float, median_after: float) -> dict[str, Any]:
    """Calcule accélération et gain (%) depuis les médianes sans masquer les régressions."""
    if median_before <= 1e-6 or median_after <= 1e-6:
        return {
            "acceleration": None,
            "gain_pourcent": None,
            "interpretable": False,
            "concluant": False,
            "note": "ratio_non_interpretable",
        }
    accel = round(median_before / median_after, 4)
    pct = round(((median_before - median_after) / median_before) * 100.0, 2)
    ecart_ms = abs(median_before - median_after)
    concluant = ecart_ms >= SEUIL_PRECISION_MS and median_before > (2 * SEUIL_PRECISION_MS)
    return {
        "acceleration": accel,
        "gain_pourcent": pct,
        "interpretable": True,
        "concluant": concluant,
        "note": None if concluant else "ecart_proche_precision_mesure",
    }


def construire_scenarios_lecture(conn: Connection) -> list[ScenarioSQL]:
    """Construit les scénarios Q1–Q4 fidèles aux requêtes réelles du backend."""
    id_profil_1 = conn.execute(
        select(Profil.id_profil).where(Profil.id_utilisateur == "USR-EVL-0001")
    ).scalar_one()

    sql_q1 = (
        "SELECT id, utilisateur_id, agent_module, type_action, statut, "
        "description, metadonnees, cree_le "
        "FROM journal_activite WHERE utilisateur_id = :uid "
        "ORDER BY cree_le DESC, id DESC LIMIT 50 OFFSET :offset"
    )
    sql_q1_mod = (
        "SELECT id, utilisateur_id, agent_module, type_action, statut, "
        "description, metadonnees, cree_le "
        "FROM journal_activite WHERE utilisateur_id = :uid AND agent_module = :module "
        "ORDER BY cree_le DESC, id DESC LIMIT 50 OFFSET :offset"
    )
    sql_q2_ilike = (
        "SELECT c.id_candidature, c.statut, c.date_creation AS date_envoi, "
        "o.id_offre, o.titre, o.entreprise, o.ville, mr.score_matching "
        "FROM candidatures c "
        "JOIN matching_resultats mr ON mr.id_matching = c.id_matching "
        "JOIN profils p ON p.id_profil = mr.id_profil "
        "JOIN offres o ON o.id_offre = mr.id_offre "
        "WHERE p.id_utilisateur = :uid "
        "AND (o.titre ILIKE :motif ESCAPE '\\' OR o.entreprise ILIKE :motif ESCAPE '\\') "
        "ORDER BY c.date_creation DESC, c.id_candidature DESC LIMIT 10 OFFSET 0"
    )
    sql_q2_ilike_count = (
        "SELECT count(*) FROM ("
        "SELECT c.id_candidature, c.statut, c.date_creation AS date_envoi, "
        "o.id_offre, o.titre, o.entreprise, o.ville, mr.score_matching "
        "FROM candidatures c "
        "JOIN matching_resultats mr ON mr.id_matching = c.id_matching "
        "JOIN profils p ON p.id_profil = mr.id_profil "
        "JOIN offres o ON o.id_offre = mr.id_offre "
        "WHERE p.id_utilisateur = :uid "
        "AND (o.titre ILIKE :motif ESCAPE '\\' OR o.entreprise ILIKE :motif ESCAPE '\\')"
        ") AS anon_1"
    )
    sql_q2_statut = (
        "SELECT c.id_candidature, c.statut, c.date_creation AS date_envoi, "
        "o.id_offre, o.titre, o.entreprise, o.ville, mr.score_matching "
        "FROM candidatures c "
        "JOIN matching_resultats mr ON mr.id_matching = c.id_matching "
        "JOIN profils p ON p.id_profil = mr.id_profil "
        "JOIN offres o ON o.id_offre = mr.id_offre "
        "WHERE p.id_utilisateur = :uid AND c.statut = :statut "
        "ORDER BY c.date_creation DESC, c.id_candidature DESC LIMIT 10 OFFSET 0"
    )
    sql_q2_statut_count = (
        "SELECT count(*) FROM ("
        "SELECT c.id_candidature, c.statut, c.date_creation AS date_envoi, "
        "o.id_offre, o.titre, o.entreprise, o.ville, mr.score_matching "
        "FROM candidatures c "
        "JOIN matching_resultats mr ON mr.id_matching = c.id_matching "
        "JOIN profils p ON p.id_profil = mr.id_profil "
        "JOIN offres o ON o.id_offre = mr.id_offre "
        "WHERE p.id_utilisateur = :uid AND c.statut = :statut"
        ") AS anon_1"
    )
    sql_q3_pagine = (
        "SELECT id_offre, titre, entreprise, ville, date_publication "
        "FROM offres "
        "WHERE titre ILIKE :motif ESCAPE '\\' OR entreprise ILIKE :motif ESCAPE '\\' "
        "ORDER BY id_offre ASC LIMIT 20"
    )
    sql_q3_complet = (
        "SELECT id_offre, titre, entreprise, ville, date_publication "
        "FROM offres "
        "WHERE titre ILIKE :motif ESCAPE '\\' OR entreprise ILIKE :motif ESCAPE '\\' "
        "ORDER BY id_offre ASC"
    )
    sql_q4 = (
        "WITH recommandations_plafonnees AS ("
        "SELECT mr.id_matching, mr.id_offre, o.titre, o.entreprise, o.ville, "
        "o.type_contrat, o.mode_travail, o.date_limite, o.url, "
        "mr.score_matching, mr.explication_score, mr.details, "
        "(c.id_candidature IS NOT NULL) AS deja_candidat "
        "FROM matching_resultats mr "
        "JOIN offres o ON o.id_offre = mr.id_offre "
        "LEFT JOIN candidatures c ON c.id_matching = mr.id_matching "
        "WHERE mr.id_profil = :id_profil AND mr.score_matching >= 50.0 "
        "ORDER BY mr.score_matching DESC, mr.id_matching ASC LIMIT 50"
        ") "
        "SELECT id_matching, id_offre, titre, entreprise, ville, "
        "type_contrat, mode_travail, date_limite, url, "
        "score_matching, explication_score, details, deja_candidat "
        "FROM recommandations_plafonnees "
        "ORDER BY score_matching DESC, id_matching ASC LIMIT 20 OFFSET 0"
    )

    return [
        ScenarioSQL(
            id="Q1_actif_offset_0",
            groupe="Q1",
            exploratoire=False,
            description="Journal utilisateur très actif (OFFSET 0)",
            sql=sql_q1,
            params={"uid": "USR-EVL-0001", "offset": 0},
        ),
        ScenarioSQL(
            id="Q1_actif_offset_100",
            groupe="Q1",
            exploratoire=False,
            description="Journal utilisateur très actif (OFFSET 100)",
            sql=sql_q1,
            params={"uid": "USR-EVL-0001", "offset": 100},
        ),
        ScenarioSQL(
            id="Q1_peu_actif_offset_0",
            groupe="Q1",
            exploratoire=False,
            description="Journal utilisateur peu actif (OFFSET 0)",
            sql=sql_q1,
            params={"uid": "USR-EVL-0500", "offset": 0},
        ),
        ScenarioSQL(
            id="Q1_actif_filtre_module",
            groupe="Q1",
            exploratoire=False,
            description="Journal utilisateur très actif filtré par agent_module",
            sql=sql_q1_mod,
            params={"uid": "USR-EVL-0001", "module": "application_manager", "offset": 0},
        ),
        ScenarioSQL(
            id="Q2_actif_ilike_frequent",
            groupe="Q2",
            exploratoire=False,
            description="Dashboard candidatures utilisateur très actif + ILIKE fréquent (%Python%)",
            sql=sql_q2_ilike,
            sql_count=sql_q2_ilike_count,
            params={"uid": "USR-EVL-0001", "motif": "%Python%"},
        ),
        ScenarioSQL(
            id="Q2_actif_ilike_rare",
            groupe="Q2",
            exploratoire=False,
            description="Dashboard candidatures utilisateur très actif + ILIKE rare (%Rust%)",
            sql=sql_q2_ilike,
            sql_count=sql_q2_ilike_count,
            params={"uid": "USR-EVL-0001", "motif": "%Rust%"},
        ),
        ScenarioSQL(
            id="Q2_actif_ilike_absent",
            groupe="Q2",
            exploratoire=False,
            description="Dashboard candidatures utilisateur très actif + ILIKE absent",
            sql=sql_q2_ilike,
            sql_count=sql_q2_ilike_count,
            params={"uid": "USR-EVL-0001", "motif": "%CobolMainframeXyz%"},
        ),
        ScenarioSQL(
            id="Q2_peu_actif_ilike_frequent",
            groupe="Q2",
            exploratoire=False,
            description="Dashboard candidatures utilisateur peu actif + ILIKE fréquent",
            sql=sql_q2_ilike,
            sql_count=sql_q2_ilike_count,
            params={"uid": "USR-EVL-0500", "motif": "%Python%"},
        ),
        ScenarioSQL(
            id="Q2_actif_filtre_statut",
            groupe="Q2",
            exploratoire=False,
            description="Dashboard candidatures utilisateur très actif filtré par statut POSTULEE",
            sql=sql_q2_statut,
            sql_count=sql_q2_statut_count,
            params={"uid": "USR-EVL-0001", "statut": "POSTULEE"},
        ),
        ScenarioSQL(
            id="Q3_explo_pagine_frequent",
            groupe="Q3",
            exploratoire=True,
            description="[Exploratoire] Recherche globale offres paginée (%Python%)",
            sql=sql_q3_pagine,
            params={"motif": "%Python%"},
        ),
        ScenarioSQL(
            id="Q3_explo_pagine_rare",
            groupe="Q3",
            exploratoire=True,
            description="[Exploratoire] Recherche globale offres paginée (%Rust%)",
            sql=sql_q3_pagine,
            params={"motif": "%Rust%"},
        ),
        ScenarioSQL(
            id="Q3_explo_pagine_absent",
            groupe="Q3",
            exploratoire=True,
            description="[Exploratoire] Recherche globale offres paginée (terme absent)",
            sql=sql_q3_pagine,
            params={"motif": "%CobolMainframeXyz%"},
        ),
        ScenarioSQL(
            id="Q3_explo_complet_frequent",
            groupe="Q3",
            exploratoire=True,
            description="[Exploratoire] Recherche globale offres sans LIMIT (%Python%)",
            sql=sql_q3_complet,
            params={"motif": "%Python%"},
        ),
        ScenarioSQL(
            id="Q3_explo_complet_rare",
            groupe="Q3",
            exploratoire=True,
            description="[Exploratoire] Recherche globale offres sans LIMIT (%Rust%)",
            sql=sql_q3_complet,
            params={"motif": "%Rust%"},
        ),
        ScenarioSQL(
            id="Q4_recommandations_non_regression",
            groupe="Q4",
            exploratoire=False,
            description="[Non-régression] Recommandations plafonnées avec égalités de score",
            sql=sql_q4,
            params={"id_profil": id_profil_1},
        ),
    ]


def _executer_explain(conn: Connection, sql: str, params: dict[str, Any]) -> dict[str, Any]:
    explain_sql = f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql}"
    payload = conn.execute(text(explain_sql), params).scalar_one()
    return parser_explain_json(payload)


def verifier_equivalence_resultats(
    lignes_before: list[tuple[Any, ...]],
    lignes_after: list[tuple[Any, ...]],
    scenario_id: str,
) -> None:
    """Vérifie que BEFORE et AFTER retournent exactement les mêmes lignes dans le même ordre."""
    if lignes_before != lignes_after:
        raise ErreurEquivalenceBenchmark(
            f"Divergence fonctionnelle sur {scenario_id} : "
            f"{len(lignes_before)} lignes (before) vs {len(lignes_after)} lignes (after)."
        )


def _agreger_mesures(mesures: list[dict[str, Any]]) -> dict[str, Any]:
    exec_times = [m["execution_time_ms"] for m in mesures]
    plan_times = [m["planning_time_ms"] for m in mesures]
    hit_blocks = [float(m["buffers"]["shared_hit"]) for m in mesures]
    read_blocks = [float(m["buffers"]["shared_read"]) for m in mesures]
    return {
        "repetitions": len(mesures),
        "execution_time_ms": calculer_statistiques(exec_times),
        "planning_time_ms": calculer_statistiques(plan_times),
        "shared_hit_blocks": calculer_statistiques(hit_blocks),
        "shared_read_blocks": calculer_statistiques(read_blocks),
        "actual_rows": mesures[-1]["actual_rows"],
        "scan_types": sorted({s for m in mesures for s in m["scan_types"]}),
        "indexes_used": sorted({i for m in mesures for i in m["indexes_used"]}),
        "has_sort": any(m["has_sort"] for m in mesures),
        "trigger_total_time_ms": mesures[-1]["trigger_total_time_ms"],
        "trigger_total_calls": mesures[-1]["trigger_total_calls"],
        "runs": mesures,
    }


def _mesurer_requete_alternee(
    conn_b: Connection,
    conn_a: Connection,
    sql: str,
    params: dict[str, Any],
    *,
    warmup: int,
    runs: int,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    for _ in range(warmup):
        _executer_explain(conn_b, sql, params)
        _executer_explain(conn_a, sql, params)

    mesures_b: list[dict[str, Any]] = []
    mesures_a: list[dict[str, Any]] = []
    for idx in range(runs):
        if idx % 2 == 0:
            mesures_b.append(_executer_explain(conn_b, sql, params))
            mesures_a.append(_executer_explain(conn_a, sql, params))
        else:
            mesures_a.append(_executer_explain(conn_a, sql, params))
            mesures_b.append(_executer_explain(conn_b, sql, params))

    ag_b = _agreger_mesures(mesures_b)
    ag_a = _agreger_mesures(mesures_a)
    gain = calculer_gain(
        ag_b["execution_time_ms"]["median"],
        ag_a["execution_time_ms"]["median"],
    )
    return ag_b, ag_a, gain


def executer_campagne_lecture(
    eng_before: Engine,
    eng_after: Engine,
    scenarios: list[ScenarioSQL],
    *,
    warmup: int = WARMUP_DEFAUT,
    runs: int = RUNS_DEFAUT,
) -> list[dict[str, Any]]:
    """Valide cibles et empreintes, exécute VACUUM ANALYZE, puis mesure Q1–Q4."""
    if warmup < 0 or runs <= 0:
        raise ValueError("Paramètres invalides : warmup >= 0 et runs > 0 requis.")
    _verifier_et_valider_paire_moteurs(eng_before, eng_after)

    for eng in (eng_before, eng_after):
        with eng.connect().execution_options(isolation_level="AUTOCOMMIT") as ac_conn:
            ac_conn.execute(text("VACUUM (ANALYZE)"))

    resultats: list[dict[str, Any]] = []
    with eng_before.connect() as conn_b, eng_after.connect() as conn_a:
        for sc in scenarios:
            res_b = [tuple(r) for r in conn_b.execute(text(sc.sql), sc.params).all()]
            res_a = [tuple(r) for r in conn_a.execute(text(sc.sql), sc.params).all()]
            verifier_equivalence_resultats(res_b, res_a, sc.id)

            count_val: int | None = None
            count_metrics: dict[str, Any] | None = None
            if sc.sql_count:
                c_b = int(conn_b.execute(text(sc.sql_count), sc.params).scalar_one())
                c_a = int(conn_a.execute(text(sc.sql_count), sc.params).scalar_one())
                if c_b != c_a:
                    raise ErreurEquivalenceBenchmark(
                        f"Divergence de comptage sur {sc.id} : {c_b} != {c_a}"
                    )
                count_val = c_b
                cb_ag, ca_ag, c_gain = _mesurer_requete_alternee(
                    conn_b,
                    conn_a,
                    sc.sql_count,
                    sc.params,
                    warmup=warmup,
                    runs=runs,
                )
                count_metrics = {
                    "before": cb_ag,
                    "after": ca_ag,
                    "gain": c_gain,
                }

            ag_b, ag_a, gain = _mesurer_requete_alternee(
                conn_b,
                conn_a,
                sc.sql,
                sc.params,
                warmup=warmup,
                runs=runs,
            )
            resultats.append(
                {
                    "id": sc.id,
                    "groupe": sc.groupe,
                    "exploratoire": sc.exploratoire,
                    "description": sc.description,
                    "repetitions": runs,
                    "result_count": len(res_b),
                    "pagination_total_count": count_val,
                    "before": ag_b,
                    "after": ag_a,
                    "gain": gain,
                    "count_query": count_metrics,
                }
            )
    return resultats


def executer_benchmark_q5_cascade(
    eng_before: Engine,
    eng_after: Engine,
) -> dict[str, Any]:
    """Mesure exploratoire unique Q5 (DELETE CASCADE) avec vérification post-rollback."""
    _verifier_et_valider_paire_moteurs(eng_before, eng_after)

    sql_cible = (
        "SELECT o.id_offre, o.reference_externe, "
        "COUNT(DISTINCT mr.id_matching) AS nb_matchings, "
        "COUNT(DISTINCT c.id_candidature) AS nb_candidatures "
        "FROM offres o "
        "JOIN matching_resultats mr ON mr.id_offre = o.id_offre "
        "LEFT JOIN candidatures c ON c.id_matching = mr.id_matching "
        "GROUP BY o.id_offre, o.reference_externe "
        "ORDER BY nb_candidatures DESC, nb_matchings DESC, o.id_offre ASC LIMIT 1"
    )
    with eng_before.connect() as cb, eng_after.connect() as ca:
        cible_b = cb.execute(text(sql_cible)).mappings().one()
        cible_a = ca.execute(text(sql_cible)).mappings().one()
        if (
            cible_b["id_offre"] != cible_a["id_offre"]
            or cible_b["nb_matchings"] != cible_a["nb_matchings"]
            or cible_b["nb_candidatures"] != cible_a["nb_candidatures"]
        ):
            raise ErreurEquivalenceBenchmark("Offres cibles Q5 incohérentes entre BEFORE et AFTER.")

        id_offre = int(cible_b["id_offre"])
        matching_ids_b = sorted(
            int(r)
            for r in cb.execute(
                text("SELECT id_matching FROM matching_resultats WHERE id_offre = :oid"),
                {"oid": id_offre},
            ).scalars().all()
        )
        matching_ids_a = sorted(
            int(r)
            for r in ca.execute(
                text("SELECT id_matching FROM matching_resultats WHERE id_offre = :oid"),
                {"oid": id_offre},
            ).scalars().all()
        )
        if matching_ids_b != matching_ids_a:
            raise ErreurEquivalenceBenchmark("Matchings cibles Q5 différents entre BEFORE et AFTER.")

        cand_ids_b = sorted(
            int(r)
            for r in cb.execute(
                text(
                    "SELECT c.id_candidature FROM candidatures c "
                    "JOIN matching_resultats mr ON mr.id_matching = c.id_matching "
                    "WHERE mr.id_offre = :oid"
                ),
                {"oid": id_offre},
            ).scalars().all()
        )
        cand_ids_a = sorted(
            int(r)
            for r in ca.execute(
                text(
                    "SELECT c.id_candidature FROM candidatures c "
                    "JOIN matching_resultats mr ON mr.id_matching = c.id_matching "
                    "WHERE mr.id_offre = :oid"
                ),
                {"oid": id_offre},
            ).scalars().all()
        )
        if cand_ids_b != cand_ids_a:
            raise ErreurEquivalenceBenchmark("Candidatures cibles Q5 différentes entre BEFORE et AFTER.")

    sql_del = "DELETE FROM offres WHERE id_offre = :id_offre"

    def _mesurer_une(eng: Engine) -> dict[str, Any]:
        with eng.connect() as conn:
            trans = conn.begin()
            try:
                plan = _executer_explain(conn, sql_del, {"id_offre": id_offre})
                rest_o = int(
                    conn.execute(
                        text("SELECT COUNT(*) FROM offres WHERE id_offre = :oid"),
                        {"oid": id_offre},
                    ).scalar_one()
                )
                rest_m = int(
                    conn.execute(
                        text("SELECT COUNT(*) FROM matching_resultats WHERE id_offre = :oid"),
                        {"oid": id_offre},
                    ).scalar_one()
                )
                rest_c = (
                    int(
                        conn.execute(
                            text("SELECT COUNT(*) FROM candidatures WHERE id_matching = ANY(:mids)"),
                            {"mids": matching_ids_b},
                        ).scalar_one()
                    )
                    if matching_ids_b
                    else 0
                )
                if rest_o != 0 or rest_m != 0 or rest_c != 0:
                    raise ErreurEquivalenceBenchmark(
                        f"Cascade DELETE incomplète : offres={rest_o}, matchings={rest_m}, cands={rest_c}"
                    )
            finally:
                trans.rollback()

            # Vérification post-rollback : toutes les lignes et relations sont restaurées
            apres_o = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM offres WHERE id_offre = :oid"),
                    {"oid": id_offre},
                ).scalar_one()
            )
            apres_m = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM matching_resultats WHERE id_offre = :oid"),
                    {"oid": id_offre},
                ).scalar_one()
            )
            apres_c = (
                int(
                    conn.execute(
                        text("SELECT COUNT(*) FROM candidatures WHERE id_matching = ANY(:mids)"),
                        {"mids": matching_ids_b},
                    ).scalar_one()
                )
                if matching_ids_b
                else 0
            )
            if (apres_o, apres_m, apres_c) != (1, len(matching_ids_b), len(cand_ids_b)):
                raise RuntimeError("Échec restauration post-rollback Q5.")
        return plan

    plan_b = _mesurer_une(eng_before)
    plan_a = _mesurer_une(eng_after)
    return {
        "id": "Q5_delete_offre_cascade",
        "groupe": "Q5",
        "type_mesure": "exploratoire_unique",
        "repetitions": 1,
        "cible": {
            "id_offre": id_offre,
            "reference_externe": cible_b["reference_externe"],
            "nb_matchings": len(matching_ids_b),
            "nb_candidatures": len(cand_ids_b),
        },
        "limite_methodologique": (
            "Mesure exploratoire unique exécutée dans une transaction annulée (ROLLBACK). "
            "Non présentée comme une médiane de 10 répétitions ; le rollback ne restaure pas "
            "l'état physique exact des pages."
        ),
        "before": plan_b,
        "after": plan_a,
        "gain": calculer_gain(plan_b["execution_time_ms"], plan_a["execution_time_ms"]),
    }


def executer_benchmark_q6_insertions(
    eng_before: Engine,
    eng_after: Engine,
    *,
    nb_lignes: int = 1000,
) -> dict[str, Any]:
    """Mesure exploratoire unique Q6 (1 000 offres + 1 000 matchings) avec rollback vérifié."""
    if nb_lignes <= 0:
        raise ValueError("nb_lignes doit être strictement positif.")
    _verifier_et_valider_paire_moteurs(eng_before, eng_after)

    now_naive = datetime(2026, 12, 15, 12, 0, 0)
    offres_batch = [
        {
            "source": "BenchWrite",
            "reference_externe": f"BENCH-INS-OFF-{i:05d}",
            "titre": f"Benchmark Data Engineer Python #{i}",
            "entreprise": "Kestrova Benchmark Labs",
            "ville": "Casablanca",
            "description": "Offre synthétique pour benchmark coût insertion.",
            "competences_demandees": {"exigees": ["Python", "PostgreSQL"], "souhaitees": ["Docker"]},
            "formation_demandee": "Bac+5",
            "experience_demandee": "2 ans",
            "type_contrat": "CDI",
            "mode_travail": "hybride",
            "date_publication": date(2026, 11, 1),
            "date_limite": date(2026, 11, 30),
            "url": f"https://bench.exemple.test/offres/{i}",
            "date_collecte": now_naive,
        }
        for i in range(1, nb_lignes + 1)
    ]

    def _mesurer_une(eng: Engine) -> dict[str, float]:
        with eng.connect() as conn:
            trans = conn.begin()
            try:
                profil_ids = [
                    int(r[0])
                    for r in conn.execute(
                        select(Profil.id_profil).order_by(Profil.id_profil).limit(5)
                    ).all()
                ]
                t0 = time.perf_counter()
                ret_offres = conn.execute(
                    pg_insert(Offre.__table__)
                    .values(offres_batch)
                    .returning(Offre.id_offre)
                ).scalars().all()
                t1 = time.perf_counter()

                if len(ret_offres) != nb_lignes:
                    raise RuntimeError("Nombre d'offres insérées inattendu dans Q6.")

                matchings_batch = [
                    {
                        "id_profil": profil_ids[idx % len(profil_ids)],
                        "id_offre": id_o,
                        "score_matching": 72.5,
                        "explication_score": "Benchmark écriture.",
                        "details": {"methode": "benchmark"},
                    }
                    for idx, id_o in enumerate(ret_offres)
                ]
                t2 = time.perf_counter()
                ret_match = conn.execute(
                    pg_insert(MatchingResultat.__table__)
                    .values(matchings_batch)
                    .returning(MatchingResultat.id_matching)
                ).scalars().all()
                t3 = time.perf_counter()

                if len(ret_match) != nb_lignes:
                    raise RuntimeError("Nombre de matchings insérés inattendu dans Q6.")
            finally:
                trans.rollback()

            rest_o = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM offres WHERE source = 'BenchWrite'")
                ).scalar_one()
            )
            rest_m = int(
                conn.execute(
                    text(
                        "SELECT COUNT(*) FROM matching_resultats "
                        "WHERE explication_score = 'Benchmark écriture.'"
                    )
                ).scalar_one()
            )
            if rest_o != 0 or rest_m != 0:
                raise RuntimeError("Échec nettoyage post-rollback Q6.")

        duree_offres_ms = round((t1 - t0) * 1000.0, 4)
        duree_matchings_ms = round((t3 - t2) * 1000.0, 4)
        return {
            "offres_ms": duree_offres_ms,
            "matchings_ms": duree_matchings_ms,
            "total_ms": round(duree_offres_ms + duree_matchings_ms, 4),
        }

    m_b = _mesurer_une(eng_before)
    m_a = _mesurer_une(eng_after)
    return {
        "id": "Q6_insertion_lots_offres_matchings",
        "groupe": "Q6",
        "type_mesure": "exploratoire_unique",
        "repetitions": 1,
        "nb_offres": nb_lignes,
        "nb_matchings": nb_lignes,
        "portee_mesure": (
            "Mesure exploratoire unique côté client Python (inclut surcoût SQLAlchemy et réseau) "
            "sur offres et matching_resultats uniquement. Les index GIN utilisent fastupdate=on "
            "(pending lists) par défaut ; les séquences et pages physiques ne sont pas restaurées "
            "par ROLLBACK."
        ),
        "before": m_b,
        "after": m_a,
        "gain_total": calculer_gain(m_b["total_ms"], m_a["total_ms"]),
    }


def exporter_csv_benchmarks(resultats_lecture: list[dict[str, Any]], chemin: Path) -> None:
    """Exporte la synthèse tabulaire CSV des benchmarks de lecture (sans secrets)."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    champs = [
        "id",
        "groupe",
        "exploratoire",
        "repetitions",
        "result_count",
        "pagination_total_count",
        "before_median_ms",
        "after_median_ms",
        "acceleration",
        "gain_pourcent",
        "concluant",
        "before_scans",
        "after_scans",
        "before_indexes",
        "after_indexes",
        "before_shared_hit_median",
        "after_shared_hit_median",
    ]
    with chemin.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=champs)
        writer.writeheader()
        for item in resultats_lecture:
            writer.writerow(
                {
                    "id": item["id"],
                    "groupe": item["groupe"],
                    "exploratoire": item["exploratoire"],
                    "repetitions": item.get("repetitions"),
                    "result_count": item["result_count"],
                    "pagination_total_count": item.get("pagination_total_count"),
                    "before_median_ms": item["before"]["execution_time_ms"]["median"],
                    "after_median_ms": item["after"]["execution_time_ms"]["median"],
                    "acceleration": item["gain"]["acceleration"],
                    "gain_pourcent": item["gain"]["gain_pourcent"],
                    "concluant": item["gain"].get("concluant"),
                    "before_scans": ",".join(item["before"]["scan_types"]),
                    "after_scans": ",".join(item["after"]["scan_types"]),
                    "before_indexes": ",".join(item["before"]["indexes_used"]),
                    "after_indexes": ",".join(item["after"]["indexes_used"]),
                    "before_shared_hit_median": item["before"]["shared_hit_blocks"]["median"],
                    "after_shared_hit_median": item["after"]["shared_hit_blocks"]["median"],
                }
            )


def exporter_json_benchmarks(rapport: dict[str, Any], chemin: Path) -> None:
    """Exporte le rapport complet JSON (sans identifiants sensibles)."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(
        json.dumps(rapport, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
