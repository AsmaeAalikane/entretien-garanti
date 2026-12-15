"""Tests unitaires (sans PostgreSQL) et tests PG préparés pour les datasets E3."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine, func, select

from app.database.eval_datasets import (
    DATE_REFERENCE_DEFAUT,
    QUOTAS_ATTENDUS_FORMULES,
    SEED_DEFAUT,
    ErreurSecuriteEvaluation,
    cardinalites_attendues,
    charger_dataset_postgresql,
    construire_manifeste,
    generer_dataset,
    valider_donnees_generees,
    valider_url_evaluation,
    verifier_cible_postgresql,
)
from app.models import Candidature, Offre, Utilisateur
from app.schemas.cv import ProfilCV
from scripts.generer_datasets_eval import main as cli_main


def test_cardinalites_small_et_large() -> None:
    small = generer_dataset("small")
    valider_donnees_generees(small)
    att_s = cardinalites_attendues("small")
    assert len(small.utilisateurs) == att_s["utilisateurs"] == 5
    assert len(small.profils) == att_s["profils"] == 5
    assert len(small.offres) == att_s["offres"] == 20
    assert len(small.matchings) == att_s["matching_resultats"] == 40
    assert len(small.candidatures) == att_s["candidatures"] == 15
    assert len(small.journaux) == att_s["journal_activite"] == 30
    assert len(small.utilisation_formules) == att_s["utilisation_formules"] == 15

    large = generer_dataset("large")
    valider_donnees_generees(large)
    att_l = cardinalites_attendues("large")
    assert len(large.utilisateurs) == att_l["utilisateurs"] == 500
    assert len(large.profils) == att_l["profils"] == 500
    assert len(large.offres) == att_l["offres"] == 10000
    assert len(large.matchings) == att_l["matching_resultats"] == 100000
    assert len(large.candidatures) == att_l["candidatures"] == 25000
    assert len(large.journaux) == att_l["journal_activite"] == 100000
    assert len(large.utilisation_formules) == att_l["utilisation_formules"] == 1500


def test_reproductibilite_meme_seed_et_variation_seed_differente() -> None:
    d1 = generer_dataset("small", seed=SEED_DEFAUT, date_reference=DATE_REFERENCE_DEFAUT)
    d2 = generer_dataset("small", seed=SEED_DEFAUT, date_reference=DATE_REFERENCE_DEFAUT)
    d3 = generer_dataset("small", seed=999999, date_reference=DATE_REFERENCE_DEFAUT)

    assert d1.empreinte_sha256 == d2.empreinte_sha256
    assert d1.offres == d2.offres
    assert d1.matchings == d2.matchings
    assert d1.empreinte_sha256 != d3.empreinte_sha256


@pytest.mark.parametrize("profil_nom", ["small", "large"])
def test_coherence_temporelle_confidentialite_et_diversite(profil_nom: str) -> None:
    ds = generer_dataset(profil_nom)  # type: ignore[arg-type]
    valider_donnees_generees(ds)
    ref_naive = ds.date_reference.replace(tzinfo=None)
    offres_by_ref = {o["reference_externe"]: o for o in ds.offres}

    for p in ds.profils:
        cv = ProfilCV.model_validate(p["profil"])
        assert cv.identite.telephone is None
        assert cv.experiences[0].date_debut < f"{ds.date_reference.year:04d}-{ds.date_reference.month:02d}"
        assert cv.formations[0].date_fin < cv.experiences[0].date_debut

    for o in ds.offres:
        assert o["date_publication"] <= o["date_limite"] <= ds.date_reference.date()
        assert o["date_collecte"] <= ref_naive

    for c in ds.candidatures:
        o = offres_by_ref[c["reference_externe"]]
        assert c["date_creation"].date() > o["date_publication"]
        assert c["date_creation"] <= ref_naive

    statuts = {c["statut"] for c in ds.candidatures}
    assert statuts == {"POSTULEE", "ENTRETIEN", "ACCEPTE", "REFUS"}

    # Égalité de scores au sein du même profil (USR-...-0001)
    premier_uid = ds.utilisateurs[0]["id_utilisateur"]
    scores_p0 = [m["score_matching"] for m in ds.matchings if m["id_utilisateur"] == premier_uid]
    assert len(scores_p0) > len(set(scores_p0))

    manifeste = construire_manifeste(ds)
    assert manifeste["distribution_scores"]["inferieur_seuil"] > 0
    assert manifeste["distribution_scores"]["egal_seuil"] > 0
    assert manifeste["distribution_scores"]["superieur_seuil"] > 0
    assert manifeste["cibles_benchmark"]["comptes_termes_recherche"]["titre:Python"] > 0
    assert manifeste["cibles_benchmark"]["comptes_termes_recherche"]["titre:Rust"] > 0
    assert manifeste["cibles_benchmark"]["comptes_termes_recherche"]["titre:CobolMainframeXyz"] == 0
    assert "distribution_matchings_par_utilisateur" in manifeste
    assert "distribution_candidatures_par_utilisateur" in manifeste


def test_securite_url_query_et_garde_fous_engine() -> None:
    assert (
        valider_url_evaluation(
            "postgresql+psycopg2://pgtest:pgtest@127.0.0.1:5544/entretien_e3_eval_small",
            "small",
        )
        == "entretien_e3_eval_small"
    )

    urls_interdites = [
        ("", "small"),
        ("sqlite:///test.db", "small"),
        ("postgresql+psycopg2://admin:secret@127.0.0.1:5433/entretien_garanti", "small"),
        ("postgresql+psycopg2://admin:secret@localhost:5544/entretien_e3_eval_small", "small"),
        ("postgresql+psycopg2://admin:secret@127.0.0.1:5544/entretien_garanti", "small"),
        ("postgresql+psycopg2://admin:secret@127.0.0.1:5544/entretien_e3_eval_large", "small"),
        ("postgresql+psycopg2://admin:secret@127.0.0.1:5544/entretien_e3_eval_small", "large"),
        ("postgresql+psycopg2://pgtest:pgtest@127.0.0.1:5544/entretien_e3_eval_small?sslmode=disable", "small"),
    ]
    for url, profil in urls_interdites:
        with pytest.raises(ErreurSecuriteEvaluation) as exc_info:
            valider_url_evaluation(url, profil)  # type: ignore[arg-type]
        assert "secret" not in str(exc_info.value)

    ds = generer_dataset("small")
    fake_sqlite = create_engine("sqlite:///:memory:")
    with pytest.raises(ErreurSecuriteEvaluation, match="PostgreSQL uniquement"):
        charger_dataset_postgresql(fake_sqlite, ds)

    with pytest.raises(ValueError, match="strictement positive"):
        charger_dataset_postgresql(fake_sqlite, ds, taille_lot=0)
    assert cli_main(["--profile", "small", "--dry-run", "--batch-size", "-5"]) == 2


def test_refus_revision_formules_invalides_et_base_non_vide() -> None:
    conn_bad_rev = MagicMock()
    conn_bad_rev.dialect.name = "postgresql"
    conn_bad_rev.execute.return_value.scalar.return_value = "entretien_e3_eval_small"
    with patch("app.database.eval_datasets.detecter_revision_alembic", return_value="718b4bfd4fcb"):
        with pytest.raises(ErreurSecuriteEvaluation, match="Révision Alembic invalide"):
            verifier_cible_postgresql(conn_bad_rev, "small")

    conn_extra_formule = MagicMock()
    conn_extra_formule.dialect.name = "postgresql"
    conn_extra_formule.execute.return_value.scalar.return_value = "entretien_e3_eval_small"
    conn_extra_formule.execute.return_value.all.return_value = [
        (1, "GRATUITE", 10, 2, True, True),
        (2, "STANDARD", 50, 20, True, True),
        (3, "PREMIUM", -1, -1, True, True),
        (4, "EXTRA", 1, 1, True, True),
    ]
    with (
        patch("app.database.eval_datasets.detecter_revision_alembic", return_value="c4e9b2a7d103"),
        patch("app.database.eval_datasets.verifier_compatibilite_schema", return_value=[]),
    ):
        with pytest.raises(ErreurSecuriteEvaluation, match="Nombre de formules invalide"):
            verifier_cible_postgresql(conn_extra_formule, "small")

    conn_non_vide = MagicMock()
    conn_non_vide.dialect.name = "postgresql"
    conn_non_vide.execute.return_value.scalar.side_effect = ["entretien_e3_eval_small", 1]
    conn_non_vide.execute.return_value.all.return_value = [
        (1, "GRATUITE", 10, 2, True, True),
        (2, "STANDARD", 50, 20, True, True),
        (3, "PREMIUM", -1, -1, True, True),
    ]
    with (
        patch("app.database.eval_datasets.detecter_revision_alembic", return_value="c4e9b2a7d103"),
        patch("app.database.eval_datasets.verifier_compatibilite_schema", return_value=[]),
    ):
        with pytest.raises(ErreurSecuriteEvaluation, match="contient déjà 1 ligne"):
            verifier_cible_postgresql(conn_non_vide, "small")


def test_cli_dry_run_et_manifeste_sans_secrets(tmp_path: Path) -> None:
    manifest_path = tmp_path / "manifest_small.json"
    code = cli_main(
        [
            "--profile",
            "small",
            "--seed",
            "20261215",
            "--reference-date",
            datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc).isoformat(),
            "--dry-run",
            "--manifest-out",
            str(manifest_path),
        ]
    )
    assert code == 0
    contenu = manifest_path.read_text(encoding="utf-8")
    data = json.loads(contenu)
    assert data["mode"] == "dry-run"
    assert data["profil"] == "small"
    assert data["cardinalites_attendues"]["offres"] == 20
    assert data["cardinalites_reelles"] is None
    assert "pgtest" not in contenu


def test_rollback_apres_insertions_partielles_et_aucun_manifeste(tmp_path: Path) -> None:
    dataset = generer_dataset("small")
    manifest_path = tmp_path / "ne_doit_pas_exister.json"
    fake_engine = MagicMock()
    fake_engine.dialect.name = "postgresql"
    fake_engine.url.render_as_string.return_value = (
        "postgresql+psycopg2://pgtest:pgtest@127.0.0.1:5544/entretien_e3_eval_small"
    )
    ctx_mgr = fake_engine.begin.return_value
    formules_mock = {"GRATUITE": 1, "STANDARD": 2, "PREMIUM": 3}

    appels_lots = 0

    def faux_inserer(_conn, _table, _lignes, *, taille_lot, colonnes_retour=None):
        nonlocal appels_lots
        appels_lots += 1
        if appels_lots == 3:
            raise RuntimeError("echec_milieu_transaction")
        return []

    with (
        patch("app.database.eval_datasets.verifier_cible_postgresql", return_value=formules_mock),
        patch("app.database.eval_datasets._inserer_par_lots", side_effect=faux_inserer),
        pytest.raises(RuntimeError, match="echec_milieu_transaction"),
    ):
        charger_dataset_postgresql(fake_engine, dataset)

    assert appels_lots == 3
    # Vérifie que __exit__ du context manager transactionnel a reçu l'exception (rollback)
    exit_args = ctx_mgr.__exit__.call_args.args
    assert exit_args[0] is RuntimeError
    assert not manifest_path.exists()


@pytest.mark.skipif(
    not os.getenv("EVAL_TEST_PG_SMALL_URL"),
    reason="Test d'intégration PostgreSQL réel réservé à la validation manuelle sur 127.0.0.1:5544.",
)
def test_integration_postgresql_small_rollback_chargement_et_reexecution(tmp_path: Path) -> None:
    url = os.environ["EVAL_TEST_PG_SMALL_URL"]
    eng = create_engine(url)
    ds = generer_dataset("small")

    # 1. Test rollback réel après insertion partielle
    with (
        patch("app.database.eval_datasets.Candidature.__table__", new=None),
        pytest.raises(Exception),
    ):
        charger_dataset_postgresql(eng, ds)

    with eng.connect() as conn:
        assert conn.execute(select(func.count()).select_from(Utilisateur)).scalar() == 0
        assert conn.execute(select(func.count()).select_from(Offre)).scalar() == 0
        assert conn.execute(select(func.count()).select_from(Candidature)).scalar() == 0

    # 2. Chargement complet réussi + manifeste
    manifest_path = tmp_path / "pg_small_manifest.json"
    code = cli_main(
        [
            "--profile",
            "small",
            "--database-url",
            url,
            "--manifest-out",
            str(manifest_path),
        ]
    )
    assert code == 0
    assert manifest_path.exists()
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["cardinalites_reelles"] == cardinalites_attendues("small")

    # 3. Refus de réexécution sur base non vide
    code_reexec = cli_main(["--profile", "small", "--database-url", url])
    assert code_reexec == 2
