"""Tests unitaires de la Phase 2 (index ORM, migration Alembic, vérification multi-révisions)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import UniqueConstraint, create_engine, text

import app.models  # noqa: F401
from app.database.base import Base
from app.database.init_db import (
    ALEMBIC_INI_PATH,
    ALEMBIC_SCRIPT_LOCATION,
    REVISION_INDEXATION_FINALE,
    REVISION_INDEXATION_PHASE2,
    SchemaIncompatibleError,
    _index_correspond,
    _signature_index_attendu,
    adopter_base_existante,
    verifier_schema_selon_etat,
)
from app.database.schema_historique import (
    HISTORICAL_METADATA_718B4BFD4FCB,
    HISTORICAL_METADATA_A8F3C2D1E904,
    REVISION_HISTORIQUE_BASE,
)


def test_orm_suppression_index_redondants_et_conservation_contraintes() -> None:
    t_users = Base.metadata.tables["utilisateurs"]
    noms_idx_users = {idx.name for idx in t_users.indexes}
    assert "ix_utilisateurs_email" not in noms_idx_users
    assert "ix_utilisateurs_id_formule" in noms_idx_users
    uniques_users = {
        c.name for c in t_users.constraints if isinstance(c, UniqueConstraint)
    }
    assert "uq_utilisateurs_email" in uniques_users

    t_journal = Base.metadata.tables["journal_activite"]
    noms_idx_journal = {idx.name for idx in t_journal.indexes}
    assert "ix_journal_activite_id" not in noms_idx_journal
    assert "ix_journal_activite_user_cree_le_id" not in noms_idx_journal
    assert "ix_journal_activite_utilisateur_id" in noms_idx_journal
    assert [c.name for c in t_journal.primary_key.columns] == ["id"]


def test_orm_trois_nouveaux_index_conserves_et_options_pg() -> None:
    t_match = Base.metadata.tables["matching_resultats"]
    idx_match = {idx.name: idx for idx in t_match.indexes}
    assert "ix_matching_resultats_id_offre" in idx_match
    assert "ix_matching_resultats_profil_score" in idx_match
    sig_score = _signature_index_attendu(idx_match["ix_matching_resultats_profil_score"])
    assert sig_score[0] == (("id_profil", "asc"), ("score_matching", "desc"))

    t_offres = Base.metadata.tables["offres"]
    idx_offres = {idx.name: idx for idx in t_offres.indexes}
    for nom_idx, col in (
        ("ix_offres_titre_trgm", "titre"),
        ("ix_offres_entreprise_trgm", "entreprise"),
    ):
        assert nom_idx in idx_offres
        sig = _signature_index_attendu(idx_offres[nom_idx])
        assert sig[0] == ((col, "asc"),)
        assert sig[1] is False
        assert sig[2] == "gin"
        assert sig[4] == ((col, "gin_trgm_ops"),)


def test_chaine_migrations_alembic_coherente() -> None:
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(ALEMBIC_SCRIPT_LOCATION))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert heads == [REVISION_INDEXATION_FINALE]
    rev_finale = script.get_revision(REVISION_INDEXATION_FINALE)
    assert rev_finale is not None
    assert rev_finale.down_revision == REVISION_INDEXATION_PHASE2
    rev_phase2 = script.get_revision(REVISION_INDEXATION_PHASE2)
    assert rev_phase2 is not None
    assert rev_phase2.down_revision == REVISION_HISTORIQUE_BASE


def test_verifier_schema_selon_etat_trois_revisions(tmp_path: Path) -> None:
    eng_vierge = create_engine(f"sqlite:///{tmp_path / 'vierge.db'}")
    with eng_vierge.connect() as conn:
        etat, rev, problemes = verifier_schema_selon_etat(conn)
    assert etat == "vierge"
    assert rev is None
    assert problemes

    # 1. Révision historique 718b4bfd4fcb (24 index)
    eng_hist = create_engine(f"sqlite:///{tmp_path / 'hist.db'}")
    HISTORICAL_METADATA_718B4BFD4FCB.create_all(bind=eng_hist)
    with eng_hist.begin() as conn:
        conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:rev)"),
            {"rev": REVISION_HISTORIQUE_BASE},
        )
    with eng_hist.connect() as conn:
        etat, rev, problemes = verifier_schema_selon_etat(conn)
    assert etat == "alembic"
    assert rev == REVISION_HISTORIQUE_BASE
    assert problemes == []

    # 2. Révision intermédiaire a8f3c2d1e904 (26 index)
    eng_p2 = create_engine(f"sqlite:///{tmp_path / 'phase2.db'}")
    HISTORICAL_METADATA_A8F3C2D1E904.create_all(bind=eng_p2)
    with eng_p2.begin() as conn:
        conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:rev)"),
            {"rev": REVISION_INDEXATION_PHASE2},
        )
    with eng_p2.connect() as conn:
        etat, rev, problemes = verifier_schema_selon_etat(conn)
    assert etat == "alembic"
    assert rev == REVISION_INDEXATION_PHASE2
    assert problemes == []

    # 3. Révision finale c4e9b2a7d103 (25 index)
    eng_fin = create_engine(f"sqlite:///{tmp_path / 'finale.db'}")
    Base.metadata.create_all(bind=eng_fin)
    with eng_fin.begin() as conn:
        conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:rev)"),
            {"rev": REVISION_INDEXATION_FINALE},
        )
    with eng_fin.connect() as conn:
        etat, rev, problemes = verifier_schema_selon_etat(conn)
    assert etat == "alembic"
    assert rev == REVISION_INDEXATION_FINALE
    assert problemes == []


def test_rejet_revision_inconnue_ou_non_prise_en_charge(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'rev_inconnue.db'}")
    Base.metadata.create_all(bind=eng)
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("INSERT INTO alembic_version (version_num) VALUES ('d55a5d5b58b4')"))
    with eng.connect() as conn:
        with pytest.raises(SchemaIncompatibleError, match="non prise en charge"):
            verifier_schema_selon_etat(conn)

    with eng.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num = 'cafebabe1234'"))
    with eng.connect() as conn:
        with pytest.raises(SchemaIncompatibleError, match="Révision Alembic inconnue"):
            verifier_schema_selon_etat(conn)


def test_rejet_index_gin_ou_opclass_incorrect_en_mode_pg() -> None:
    t_offres = Base.metadata.tables["offres"]
    idx_titre = {idx.name: idx for idx in t_offres.indexes}["ix_offres_titre_trgm"]
    sig_attendue = _signature_index_attendu(idx_titre)

    sig_btree_sans_trgm = ((("titre", "asc"),), False, "btree", None, (("titre", "text_ops"),))
    sig_gin_mauvaise_opclass = ((("titre", "asc"),), False, "gin", None, (("titre", "text_ops"),))
    sig_gin_valide = ((("titre", "asc"),), False, "gin", None, (("titre", "gin_trgm_ops"),))

    assert _index_correspond(sig_attendue, sig_btree_sans_trgm, dialect_name="postgresql") is False
    assert _index_correspond(sig_attendue, sig_gin_mauvaise_opclass, dialect_name="postgresql") is False
    assert _index_correspond(sig_attendue, sig_gin_valide, dialect_name="postgresql") is True


def test_adoption_historique_preservee_vers_phase2(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'adopt_p2.db'}")
    HISTORICAL_METADATA_718B4BFD4FCB.create_all(bind=eng)
    appels: list[tuple[str, str]] = []

    with (
        patch(
            "app.database.init_db.command.stamp",
            side_effect=lambda _cfg, rev: appels.append(("stamp", rev)),
        ),
        patch(
            "app.database.init_db.command.upgrade",
            side_effect=lambda _cfg, rev: appels.append(("upgrade", rev)),
        ),
    ):
        statut = adopter_base_existante(eng)

    assert statut == "schema_adopte"
    assert appels == [("stamp", REVISION_HISTORIQUE_BASE), ("upgrade", "head")]
