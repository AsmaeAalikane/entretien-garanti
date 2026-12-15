"""CLI d'exécution des benchmarks PostgreSQL Avant/Après (Phase 4 — Tâche E3)."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.database.benchmarks_e3 import (  # noqa: E402
    RUNS_DEFAUT,
    WARMUP_DEFAUT,
    ErreurEquivalenceBenchmark,
    ErreurSecuriteBenchmark,
    collecter_tailles_index,
    comparer_tailles_index,
    construire_scenarios_lecture,
    creer_moteur_benchmark,
    empreinte_logique_base,
    executer_benchmark_q5_cascade,
    executer_benchmark_q6_insertions,
    executer_campagne_lecture,
    exporter_csv_benchmarks,
    exporter_json_benchmarks,
    verifier_base_benchmark,
)

_BENCHMARKS_LECTURE = {"Q1", "Q2", "Q3", "Q4"}
_BENCHMARKS_ECRITURE = {"Q5", "Q6"}


def _parser_selection(valeur: str | None, mode: str) -> set[str]:
    if not valeur:
        if mode == "read":
            return set(_BENCHMARKS_LECTURE)
        if mode == "write":
            return set(_BENCHMARKS_ECRITURE)
        return _BENCHMARKS_LECTURE | _BENCHMARKS_ECRITURE

    autorises = _BENCHMARKS_LECTURE | _BENCHMARKS_ECRITURE
    choisis = {item.strip().upper() for item in valeur.split(",") if item.strip()}
    inconnus = choisis - autorises
    if inconnus:
        raise ValueError(f"Benchmarks inconnus : {sorted(inconnus)}")
    if not choisis:
        raise ValueError("Aucun benchmark sélectionné.")
    if mode == "read" and (choisis & _BENCHMARKS_ECRITURE):
        raise ValueError(
            "Sélection incompatible avec --mode read : Q5/Q6 requièrent --mode write ou all."
        )
    if mode == "write" and (choisis & _BENCHMARKS_LECTURE):
        raise ValueError(
            "Sélection incompatible avec --mode write : Q1-Q4 requièrent --mode read ou all."
        )
    return choisis


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Exécute les benchmarks PostgreSQL Avant (718b4bfd4fcb) / Après (c4e9b2a7d103)."
    )
    parser.add_argument("--before-url", default=None, help="URL PostgreSQL BEFORE.")
    parser.add_argument("--after-url", default=None, help="URL PostgreSQL AFTER.")
    parser.add_argument(
        "--mode",
        choices=["read", "write", "all"],
        default="read",
        help="Sépare benchmarks de lecture (Q1-Q4) et écriture (Q5-Q6).",
    )
    parser.add_argument(
        "--benchmarks",
        default=None,
        help="Liste séparée par virgules (ex: Q1,Q2,Q3,Q4).",
    )
    parser.add_argument("--warmup", type=int, default=WARMUP_DEFAUT)
    parser.add_argument("--runs", type=int, default=RUNS_DEFAUT)
    parser.add_argument("--json-out", default=None, help="Fichier JSON de sortie.")
    parser.add_argument("--csv-out", default=None, help="Fichier CSV de sortie (lectures).")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Valide les options et génère une structure sans connexion PostgreSQL.",
    )
    args = parser.parse_args(argv)

    if args.warmup < 0 or args.runs <= 0:
        print("Paramètres invalides : --warmup >= 0 et --runs > 0 requis.", file=sys.stderr)
        return 2

    try:
        selection = _parser_selection(args.benchmarks, args.mode)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.dry_run:
        rapport_dry = {
            "mode": "dry-run",
            "type_campagne": args.mode,
            "benchmarks_selectionnes": sorted(selection),
            "parametres_experimentaux": {
                "warmup": args.warmup,
                "runs": args.runs,
                "horodatage_utc": datetime.now(timezone.utc).isoformat(),
            },
            "lectures": [],
            "ecritures": {},
        }
        if args.json_out:
            exporter_json_benchmarks(rapport_dry, Path(args.json_out))
        if args.csv_out:
            exporter_csv_benchmarks([], Path(args.csv_out))
        print(f"[dry-run] Benchmarks sélectionnés={sorted(selection)} | mode={args.mode}")
        return 0

    before_url = args.before_url or os.getenv("BENCH_BEFORE_URL") or ""
    after_url = args.after_url or os.getenv("BENCH_AFTER_URL") or ""

    try:
        eng_before = creer_moteur_benchmark(before_url, "before")
        eng_after = creer_moteur_benchmark(after_url, "after")

        with eng_before.connect() as cb, eng_after.connect() as ca:
            meta_before = verifier_base_benchmark(cb, "before")
            meta_after = verifier_base_benchmark(ca, "after")
            emp_before = empreinte_logique_base(cb)
            emp_after = empreinte_logique_base(ca)
            if emp_before != emp_after:
                raise ErreurSecuriteBenchmark(
                    "Contenu logique différent entre BEFORE et AFTER : "
                    f"{emp_before[:16]} != {emp_after[:16]}"
                )
            tailles_before = collecter_tailles_index(cb)
            tailles_after = collecter_tailles_index(ca)
            comparaison_tailles = comparer_tailles_index(tailles_before, tailles_after)
            scenarios_all = construire_scenarios_lecture(cb)

        resultats_lecture: list[dict[str, Any]] = []
        if args.mode in ("read", "all"):
            scenarios_filtres = [s for s in scenarios_all if s.groupe in selection]
            if scenarios_filtres:
                resultats_lecture = executer_campagne_lecture(
                    eng_before,
                    eng_after,
                    scenarios_filtres,
                    warmup=args.warmup,
                    runs=args.runs,
                )

        resultats_ecriture: dict[str, Any] = {}
        if args.mode in ("write", "all"):
            if "Q5" in selection:
                resultats_ecriture["Q5"] = executer_benchmark_q5_cascade(eng_before, eng_after)
            if "Q6" in selection:
                resultats_ecriture["Q6"] = executer_benchmark_q6_insertions(eng_before, eng_after)

            # Contrôle post-campagne écriture : cardinalités et empreinte logique inchangées
            with eng_before.connect() as cb_post, eng_after.connect() as ca_post:
                verifier_base_benchmark(cb_post, "before")
                verifier_base_benchmark(ca_post, "after")
                emp_b_post = empreinte_logique_base(cb_post)
                emp_a_post = empreinte_logique_base(ca_post)
                if emp_b_post != emp_before or emp_a_post != emp_after:
                    raise ErreurSecuriteBenchmark(
                        "Altération détectée après les benchmarks d'écriture."
                    )

    except (ErreurSecuriteBenchmark, ErreurEquivalenceBenchmark, ValueError) as exc:
        print(f"Benchmark interrompu : {exc}", file=sys.stderr)
        return 2

    rapport = {
        "mode": "postgresql",
        "type_campagne": args.mode,
        "horodatage_utc": datetime.now(timezone.utc).isoformat(),
        "parametres_experimentaux": {
            "warmup": args.warmup,
            "runs": args.runs,
            "benchmarks_selectionnes": sorted(selection),
        },
        "empreinte_logique_commune_sha256": emp_before,
        "before": meta_before,
        "after": meta_after,
        "tailles_index": {
            "comparaison": comparaison_tailles,
            "before": tailles_before,
            "after": tailles_after,
        },
        "lectures": resultats_lecture,
        "ecritures": resultats_ecriture,
    }

    if args.json_out:
        exporter_json_benchmarks(rapport, Path(args.json_out))
    if args.csv_out and args.mode in ("read", "all"):
        exporter_csv_benchmarks(resultats_lecture, Path(args.csv_out))

    print(
        f"[postgresql] Campagne '{args.mode}' terminée | "
        f"lectures={len(resultats_lecture)} | ecritures={len(resultats_ecriture)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
