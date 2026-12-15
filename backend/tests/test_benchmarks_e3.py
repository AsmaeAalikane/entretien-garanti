"""Tests unitaires (sans PostgreSQL) et intégration optionnelle pour les benchmarks E3."""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine, text

from app.database.base import Base
from app.database.benchmarks_e3 import (
    ErreurEquivalenceBenchmark,
    ErreurSecuriteBenchmark,
    _verifier_index_specifiques_role,
    calculer_gain,
    calculer_statistiques,
    comparer_tailles_index,
    construire_scenarios_lecture,
    empreinte_logique_base,
    executer_benchmark_q5_cascade,
    executer_benchmark_q6_insertions,
    executer_campagne_lecture,
    exporter_csv_benchmarks,
    exporter_json_benchmarks,
    parser_explain_json,
    valider_url_benchmark,
    verifier_base_benchmark,
    verifier_equivalence_resultats,
)
from scripts.executer_benchmarks_e3 import main as cli_bench_main


def test_validation_urls_et_bases_benchmark() -> None:
    assert (
        valider_url_benchmark(
            "postgresql+psycopg2://pgtest:pgtest@127.0.0.1:5544/entretien_e3_bench_before",
            "before",
        )
        == "entretien_e3_bench_before"
    )
    assert (
        valider_url_benchmark(
            "postgresql+psycopg2://pgtest:pgtest@127.0.0.1:5544/entretien_e3_bench_after",
            "after",
        )
        == "entretien_e3_bench_after"
    )

    invalides = [
        ("", "before"),
        ("sqlite:///bench.db", "before"),
        ("postgresql+psycopg2://u:s@127.0.0.1:5433/entretien_garanti", "before"),
        ("postgresql+psycopg2://u:s@127.0.0.1:5544/entretien_e3_eval_small", "before"),
        ("postgresql+psycopg2://u:s@127.0.0.1:5544/entretien_e3_eval_large", "after"),
        ("postgresql+psycopg2://u:s@127.0.0.1:5544/entretien_e3_bench_after", "before"),
        ("postgresql+psycopg2://u:s@localhost:5544/entretien_e3_bench_before", "before"),
        ("postgresql+psycopg2://u:s@127.0.0.1:5544/entretien_e3_bench_before?sslmode=disable", "before"),
    ]
    for url, role in invalides:
        with pytest.raises(ErreurSecuriteBenchmark):
            valider_url_benchmark(url, role)  # type: ignore[arg-type]


def test_empreinte_logique_detecte_changement_jsonb_et_texte(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'emp.db'}")
    Base.metadata.create_all(bind=eng)
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO formules (id_formule, nom, description, limite_offres, limite_lettres) "
                "VALUES (1, 'GRATUITE', 'Desc A', 10, 2)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO offres (id_offre, source, reference_externe, titre, entreprise, "
                "competences_demandees, url) "
                "VALUES (1, 'Src', 'REF-1', 'Dev', 'Kestrova', '{\"exigees\": [\"Python\"]}', 'https://e.test')"
            )
        )
    with eng.connect() as conn:
        emp1 = empreinte_logique_base(conn)

    # Changement d'un champ texte
    with eng.begin() as conn:
        conn.execute(text("UPDATE formules SET description = 'Desc B' WHERE id_formule = 1"))
    with eng.connect() as conn:
        emp2 = empreinte_logique_base(conn)
    assert emp1 != emp2

    # Changement d'un champ JSONB
    with eng.begin() as conn:
        conn.execute(
            text(
                "UPDATE offres SET competences_demandees = '{\"exigees\": [\"Rust\"]}' "
                "WHERE id_offre = 1"
            )
        )
    with eng.connect() as conn:
        emp3 = empreinte_logique_base(conn)
    assert emp2 != emp3


def test_refus_moteur_non_autorise_dans_fonctions_publiques() -> None:
    eng_invalide = create_engine("sqlite:///:memory:")
    with pytest.raises(ErreurSecuriteBenchmark, match="PostgreSQL uniquement"):
        executer_campagne_lecture(eng_invalide, eng_invalide, [])
    with pytest.raises(ErreurSecuriteBenchmark, match="PostgreSQL uniquement"):
        executer_benchmark_q5_cascade(eng_invalide, eng_invalide)
    with pytest.raises(ErreurSecuriteBenchmark, match="PostgreSQL uniquement"):
        executer_benchmark_q6_insertions(eng_invalide, eng_invalide)


def test_detection_index_incompatibles_avec_revision() -> None:
    fake_insp = MagicMock()
    # Simule une base BEFORE qui aurait déjà un index AFTER
    fake_insp.get_indexes.side_effect = lambda tbl: (
        [{"name": "ix_utilisateurs_email"}]
        if tbl == "utilisateurs"
        else [{"name": "ix_journal_activite_id"}, {"name": "ix_journal_activite_user_cree_le_id"}]
        if tbl == "journal_activite"
        else []
    )
    with patch("app.database.benchmarks_e3.inspect", return_value=fake_insp):
        with pytest.raises(ErreurSecuriteBenchmark, match="Index incompatibles sur BEFORE"):
            _verifier_index_specifiques_role(MagicMock(), "before")
        with pytest.raises(ErreurSecuriteBenchmark, match="Index incompatibles sur AFTER"):
            _verifier_index_specifiques_role(MagicMock(), "after")


def test_parsing_explain_json_incremental_sort_triggers_et_buffers() -> None:
    payload = [
        {
            "Plan": {
                "Node Type": "Limit",
                "Actual Rows": 20,
                "Shared Hit Blocks": 120,
                "Shared Read Blocks": 5,
                "Shared Dirtied Blocks": 2,
                "Shared Written Blocks": 0,
                "Plans": [
                    {
                        "Node Type": "Incremental Sort",
                        "Shared Hit Blocks": 90,
                        "Plans": [
                            {
                                "Node Type": "Index Scan",
                                "Index Name": "ix_offres_titre_trgm",
                                "Shared Hit Blocks": 15,
                            }
                        ],
                    }
                ],
            },
            "Planning Time": 0.42,
            "Execution Time": 3.85,
            "Triggers": [
                {"Trigger Name": "RI_ConstraintTrigger_a_1", "Time": 1.25, "Calls": 10},
                {"Trigger Name": "RI_ConstraintTrigger_a_2", "Time": 0.35, "Calls": 2},
            ],
        }
    ]
    parsed = parser_explain_json(payload)
    assert parsed["has_sort"] is True
    assert parsed["indexes_used"] == ["ix_offres_titre_trgm"]
    assert parsed["buffers"] == {
        "shared_hit": 120,
        "shared_read": 5,
        "shared_dirtied": 2,
        "shared_written": 0,
    }
    assert parsed["trigger_total_time_ms"] == 1.6
    assert parsed["trigger_total_calls"] == 12


def test_calcul_statistiques_gains_et_comparaison_tailles() -> None:
    stats = calculer_statistiques([10.0, 12.0, 14.0, 16.0])
    assert stats["median"] == 13.0

    gain_pos = calculer_gain(20.0, 5.0)
    assert gain_pos["concluant"] is True
    assert gain_pos["acceleration"] == 4.0
    assert gain_pos["gain_pourcent"] == 75.0

    gain_neg = calculer_gain(10.0, 15.0)
    assert gain_neg["concluant"] is True
    assert gain_neg["gain_pourcent"] == -50.0

    gain_proche = calculer_gain(0.08, 0.06)
    assert gain_proche["concluant"] is False
    assert gain_proche["note"] == "ecart_proche_precision_mesure"

    diff = comparer_tailles_index({"total_bytes": 1000}, {"total_bytes": 1250})
    assert diff["difference_bytes"] == 250
    assert diff["difference_pourcent"] == 25.0


def test_scenarios_q2_incluent_count_et_colonnes_completes() -> None:
    fake_conn = MagicMock()
    fake_conn.execute.return_value.scalar_one.return_value = 1
    scenarios = construire_scenarios_lecture(fake_conn)
    q2_list = [s for s in scenarios if s.groupe == "Q2"]
    assert len(q2_list) == 5
    assert all(s.sql_count is not None for s in q2_list)
    q1 = next(s for s in scenarios if s.groupe == "Q1")
    assert "metadonnees" in q1.sql
    q4 = next(s for s in scenarios if s.groupe == "Q4")
    assert "explication_score" in q4.sql and "details" in q4.sql


def test_detection_divergences_fonctionnelles_et_erreurs() -> None:
    verifier_equivalence_resultats([(1, "a"), (2, "b")], [(1, "a"), (2, "b")], "Q1")
    with pytest.raises(ErreurEquivalenceBenchmark, match="Divergence fonctionnelle"):
        verifier_equivalence_resultats([(1, "a"), (2, "b")], [(2, "b"), (1, "a")], "Q1")
    with pytest.raises(ValueError):
        parser_explain_json([])
    with pytest.raises(ValueError):
        calculer_statistiques([])


def test_verifier_base_benchmark_refuse_mauvaise_revision() -> None:
    conn = MagicMock()
    conn.dialect.name = "postgresql"
    conn.execute.return_value.scalar.return_value = "entretien_e3_bench_before"
    with patch("app.database.benchmarks_e3.detecter_revision_alembic", return_value="c4e9b2a7d103"):
        with pytest.raises(ErreurSecuriteBenchmark, match="Révision Alembic invalide"):
            verifier_base_benchmark(conn, "before")


def test_q5_et_q6_verification_rollback_complet() -> None:
    eng_b = MagicMock()
    eng_a = MagicMock()
    for eng, db_name in (
        (eng_b, "entretien_e3_bench_before"),
        (eng_a, "entretien_e3_bench_after"),
    ):
        eng.dialect.name = "postgresql"
        eng.url.render_as_string.return_value = (
            f"postgresql+psycopg2://pgtest:pgtest@127.0.0.1:5544/{db_name}"
        )

    conn_b = eng_b.connect.return_value.__enter__.return_value
    conn_a = eng_a.connect.return_value.__enter__.return_value

    # Vérifie que Q6 appelle bien rollback même en cas d'exception
    conn_b.execute.return_value.scalars.return_value.all.side_effect = RuntimeError("insert_err")
    with (
        patch("app.database.benchmarks_e3._verifier_et_valider_paire_moteurs"),
        pytest.raises(RuntimeError, match="insert_err"),
    ):
        executer_benchmark_q6_insertions(eng_b, eng_a, nb_lignes=10)
    conn_b.begin.return_value.rollback.assert_called_once()
    conn_a.begin.return_value.rollback.assert_not_called()


def test_cli_validation_modes_et_dry_run_sans_secrets(tmp_path: Path) -> None:
    assert cli_bench_main(["--dry-run", "--mode", "read", "--benchmarks", "Q5"]) == 2
    assert cli_bench_main(["--dry-run", "--mode", "write", "--benchmarks", "Q1"]) == 2
    assert cli_bench_main(["--dry-run", "--runs", "0"]) == 2

    json_path = tmp_path / "bench.json"
    csv_path = tmp_path / "bench.csv"
    code = cli_bench_main(
        [
            "--dry-run",
            "--mode",
            "read",
            "--benchmarks",
            "Q1,Q2",
            "--json-out",
            str(json_path),
            "--csv-out",
            str(csv_path),
        ]
    )
    assert code == 0
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["benchmarks_selectionnes"] == ["Q1", "Q2"]

    item_simule = {
        "id": "Q1_actif_offset_0",
        "groupe": "Q1",
        "exploratoire": False,
        "repetitions": 10,
        "result_count": 50,
        "pagination_total_count": None,
        "before": {
            "execution_time_ms": {"median": 4.0},
            "scan_types": ["Index Scan"],
            "indexes_used": ["ix_journal_activite_utilisateur_id"],
            "shared_hit_blocks": {"median": 40.0},
        },
        "after": {
            "execution_time_ms": {"median": 1.0},
            "scan_types": ["Index Scan"],
            "indexes_used": ["ix_journal_activite_utilisateur_id"],
            "shared_hit_blocks": {"median": 12.0},
        },
        "gain": {"acceleration": 4.0, "gain_pourcent": 75.0, "concluant": True},
    }
    exporter_csv_benchmarks([item_simule], csv_path)
    exporter_json_benchmarks({"lectures": [item_simule]}, json_path)
    assert "pgtest" not in json_path.read_text(encoding="utf-8")


@pytest.mark.skipif(
    not (os.getenv("BENCH_BEFORE_URL") and os.getenv("BENCH_AFTER_URL")),
    reason="Tests d'intégration benchmark réservés à l'exécution manuelle sur 127.0.0.1:5544.",
)
def test_integration_benchmarks_postgresql_lecture_et_ecriture(tmp_path: Path) -> None:
    json_r = tmp_path / "bench_read.json"
    csv_r = tmp_path / "bench_read.csv"
    assert cli_bench_main(
        ["--mode", "read", "--warmup", "3", "--runs", "10", "--json-out", str(json_r), "--csv-out", str(csv_r)]
    ) == 0
    json_w = tmp_path / "bench_write.json"
    assert cli_bench_main(["--mode", "write", "--json-out", str(json_w)]) == 0
