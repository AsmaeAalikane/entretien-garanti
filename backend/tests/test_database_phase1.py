"""Tests unitaires et de consolidation pour la Phase 1 (connexion, init_db, Alembic, seed)."""

from __future__ import annotations

import importlib
import inspect as py_inspect
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    create_engine,
    event,
    select,
    text,
)
from sqlalchemy.orm import Session

from app.database import connection, init_db as init_db_module, session
from app.database.init_db import (
    FORMULES_PAR_DEFAUT,
    AlembicAdoptionRequiseError,
    SchemaIncompatibleError,
    adopter_base_existante,
    detecter_etat_schema,
    init_db,
    seed_formules,
    verifier_compatibilite_schema,
)
from app.database.schema_historique import (
    HISTORICAL_METADATA_718B4BFD4FCB,
    REVISION_HISTORIQUE_BASE,
    construire_metadata_historique,
)
from app.models import Formule, Utilisateur


def _activer_fk_sqlite(eng) -> None:
    @event.listens_for(eng, "connect")
    def _pragma_fk(dbapi_conn, _record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def _sqlite_engine_historique(tmp_path: Path, nom: str = "test.db"):
    eng = create_engine(f"sqlite:///{tmp_path / nom}")
    _activer_fk_sqlite(eng)
    HISTORICAL_METADATA_718B4BFD4FCB.create_all(bind=eng)
    return eng


def test_unicite_connexion_et_compatibilite_imports() -> None:
    assert connection.engine is session.engine
    assert connection.SessionLocal is session.SessionLocal
    assert connection.get_db is session.get_db
    assert connection.DATABASE_URL == session.DATABASE_URL
    assert set(connection.__all__) == {"DATABASE_URL", "SessionLocal", "engine", "get_db"}


def test_import_main_ne_declenche_aucune_operation_db() -> None:
    import app.main as main_module

    with patch("app.database.init_db.init_db") as mock_init:
        importlib.reload(main_module)
        mock_init.assert_not_called()


def test_init_db_sans_instruction_destructive() -> None:
    source = py_inspect.getsource(init_db_module)
    assert "DROP TABLE" not in source.upper()
    assert "Base.metadata.create_all" not in source


def test_detecter_etat_base_vierge_et_alembic(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'vierge.db'}")
    with eng.connect() as conn:
        assert detecter_etat_schema(conn) == "vierge"

    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("INSERT INTO alembic_version (version_num) VALUES ('718b4bfd4fcb')"))
    with eng.connect() as conn:
        assert detecter_etat_schema(conn) == "alembic"


def test_revision_alembic_inconnue_est_rejetee(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'rev_inconnue.db'}")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("INSERT INTO alembic_version (version_num) VALUES ('deadbeef1234')"))

    with eng.connect() as conn:
        with pytest.raises(SchemaIncompatibleError, match="Révision Alembic inconnue"):
            detecter_etat_schema(conn)


def test_init_db_base_vierge_transmet_connexion_et_appelle_upgrade(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'alembic_vierge.db'}")
    connexions_vues: list[object] = []

    def faux_upgrade(cfg, revision: str) -> None:
        assert revision == "head"
        conn = cfg.attributes.get("connection")
        assert conn is not None
        connexions_vues.append(conn)
        HISTORICAL_METADATA_718B4BFD4FCB.create_all(bind=conn)
        conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        conn.execute(text("INSERT INTO alembic_version (version_num) VALUES ('718b4bfd4fcb')"))

    with patch("app.database.init_db.command.upgrade", side_effect=faux_upgrade) as mock_up:
        statut = init_db(eng)

    assert statut == "alembic_initialise"
    mock_up.assert_called_once()
    assert len(connexions_vues) == 1
    with Session(eng) as db:
        noms = set(db.scalars(select(Formule.nom)).all())
        assert noms == {"GRATUITE", "STANDARD", "PREMIUM"}


def test_seed_formules_idempotent_et_preserve_existant(tmp_path: Path) -> None:
    eng = _sqlite_engine_historique(tmp_path, "seed.db")
    seed_formules(eng)
    with Session(eng) as db:
        with db.begin():
            gratuite = db.scalar(select(Formule).where(Formule.nom == "GRATUITE"))
            assert gratuite is not None
            gratuite.description = "Description personnalisée existante"

    seed_formules(eng)
    with Session(eng) as db:
        formules = db.scalars(select(Formule).order_by(Formule.id_formule)).all()
        assert len(formules) == len(FORMULES_PAR_DEFAUT)
        gratuite = db.scalar(select(Formule).where(Formule.nom == "GRATUITE"))
        assert gratuite is not None
        assert gratuite.description == "Description personnalisée existante"


def test_listener_utilisateur_compatible_avec_seed_formules(tmp_path: Path) -> None:
    eng = _sqlite_engine_historique(tmp_path, "listener.db")
    seed_formules(eng)
    with Session(eng) as db:
        with db.begin():
            user = Utilisateur(
                nom="Test",
                prenom="Aimane",
                email="aimane.phase1@exemple.test",
                mot_de_passe_hache="hash",
            )
            db.add(user)
        gratuite = db.scalar(select(Formule).where(Formule.nom == "GRATUITE"))
        assert user.id_formule == gratuite.id_formule


def test_adoption_historique_explicite_puis_upgrade_head(tmp_path: Path) -> None:
    eng = _sqlite_engine_historique(tmp_path, "create_all.db")
    with eng.connect() as conn:
        assert detecter_etat_schema(conn) == "sans_alembic"
        assert verifier_compatibilite_schema(conn) == []

    ordre_appels: list[tuple[str, str]] = []

    def faux_stamp(cfg, rev: str) -> None:
        assert cfg.attributes.get("connection") is not None
        ordre_appels.append(("stamp", rev))

    def faux_upgrade(cfg, rev: str) -> None:
        assert cfg.attributes.get("connection") is not None
        ordre_appels.append(("upgrade", rev))

    with (
        patch("app.database.init_db.command.stamp", side_effect=faux_stamp) as mock_stamp,
        patch("app.database.init_db.command.upgrade", side_effect=faux_upgrade) as mock_up,
    ):
        with pytest.raises(AlembicAdoptionRequiseError):
            init_db(eng, adopter_si_compatible=False)
        mock_stamp.assert_not_called()
        mock_up.assert_not_called()

        statut = adopter_base_existante(eng)
        assert statut == "schema_adopte"
        assert ordre_appels == [
            ("stamp", REVISION_HISTORIQUE_BASE),
            ("upgrade", "head"),
        ]


def test_verifier_schema_colonne_type_varchar_nullabilite_defaut(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'types.db'}")
    meta = MetaData()
    Table(
        "exemple",
        meta,
        Column("id", Integer, primary_key=True),
        Column("code", Integer, nullable=True, server_default=text("'99'")),
        Column("nom", String(50), nullable=False),
    )
    meta.create_all(bind=eng)

    meta_ref = MetaData()
    Table(
        "exemple",
        meta_ref,
        Column("id", Integer, primary_key=True),
        Column("code", String(20), nullable=False, server_default=text("'0'")),
        Column("nom", String(100), nullable=False),
    )

    with eng.connect() as conn:
        problemes = verifier_compatibilite_schema(conn, meta_ref)

    texte = "\n".join(problemes)
    assert "Type incompatible sur exemple.code" in texte
    assert "Nullabilité incompatible sur exemple.code" in texte
    assert "Valeur par défaut incompatible sur exemple.code" in texte
    assert "Type incompatible sur exemple.nom" in texte


def test_verifier_schema_check_ondelete_et_index(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'contraintes.db'}")
    meta = MetaData()
    Table("parents", meta, Column("id", Integer, primary_key=True))
    Table(
        "enfants",
        meta,
        Column("id", Integer, primary_key=True),
        Column("parent_id", Integer, ForeignKey("parents.id", ondelete="SET NULL"), nullable=False),
        Column("score", Integer, nullable=False),
        CheckConstraint("score >= 0", name="ck_enfants_score"),
    )
    meta.create_all(bind=eng)

    meta_ref = construire_metadata_historique()
    # Utilise une référence dédiée pour tester CHECK différent, ON DELETE CASCADE et Index manquant
    ref = MetaData()
    from sqlalchemy import Index

    Table("parents", ref, Column("id", Integer, primary_key=True))
    Table(
        "enfants",
        ref,
        Column("id", Integer, primary_key=True),
        Column("parent_id", Integer, ForeignKey("parents.id", ondelete="CASCADE"), nullable=False),
        Column("score", Integer, nullable=False),
        CheckConstraint("score >= 0 AND score <= 100", name="ck_enfants_score"),
        Index("ix_enfants_parent_id", "parent_id"),
    )
    assert meta_ref is not None

    with eng.connect() as conn:
        problemes = verifier_compatibilite_schema(conn, ref)

    texte = "\n".join(problemes)
    assert "Contrainte CHECK ck_enfants_score différente" in texte
    assert "ON DELETE incompatible sur enfants.parent_id" in texte
    assert "Index manquant sur enfants : nom attendu ix_enfants_parent_id" in texte


def test_rejet_securise_schema_incompatible_refuse_adoption(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'incomplet.db'}")
    meta = MetaData()
    Table("utilisateurs", meta, Column("id_utilisateur", String(50), primary_key=True))
    meta.create_all(bind=eng)

    with (
        patch("app.database.init_db.command.stamp") as mock_stamp,
        patch("app.database.init_db.command.upgrade") as mock_up,
    ):
        with pytest.raises(SchemaIncompatibleError) as exc_info:
            init_db(eng, adopter_si_compatible=True)
        mock_stamp.assert_not_called()
        mock_up.assert_not_called()
        assert "Table manquante" in str(exc_info.value) or "Colonne manquante" in str(exc_info.value)


def test_normalisation_sql_negatifs_et_casse_chaines() -> None:
    norm_pg = init_db_module._normaliser_expr_sql("(limite_offres >= ('-1'::integer))")
    norm_ref = init_db_module._normaliser_expr_sql("limite_offres >= -1")
    assert norm_pg == "limite_offres >= -1"
    assert norm_pg == norm_ref

    norm_maj = init_db_module._normaliser_expr_sql(
        "((statut)::text = ANY ((ARRAY['POSTULEE'::character varying, 'ENTRETIEN'::character varying])::text[]))"
    )
    norm_min = init_db_module._normaliser_expr_sql("statut IN ('postulee', 'entretien')")
    assert norm_maj == "statut in ('POSTULEE', 'ENTRETIEN')"
    assert norm_maj != norm_min


def test_difference_integer_bigint_et_float_numeric(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'types_numeriques.db'}")
    meta = MetaData()
    Table(
        "mesures",
        meta,
        Column("id", Integer, primary_key=True),
        Column("compteur", BigInteger, nullable=False),
        Column("score", Numeric(10, 2), nullable=False),
    )
    meta.create_all(bind=eng)

    ref = MetaData()
    Table(
        "mesures",
        ref,
        Column("id", Integer, primary_key=True),
        Column("compteur", Integer, nullable=False),
        Column("score", Float, nullable=False),
    )

    with eng.connect() as conn:
        problemes = verifier_compatibilite_schema(conn, ref)

    texte = "\n".join(problemes)
    assert "Type incompatible sur mesures.compteur" in texte
    assert "Type incompatible sur mesures.score" in texte
    assert init_db_module._type_canonique(Numeric(10, 2), "postgresql") != (
        init_db_module._type_canonique(Numeric(12, 4), "postgresql")
    )


def test_index_nom_incorrect_et_index_partiel_incompatible(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'indexes.db'}")
    meta = MetaData()
    Table(
        "elements",
        meta,
        Column("id", Integer, primary_key=True),
        Column("code", String(50), nullable=False),
        Index("ix_mauvais_nom", "code"),
    )
    meta.create_all(bind=eng)

    ref = MetaData()
    Table(
        "elements",
        ref,
        Column("id", Integer, primary_key=True),
        Column("code", String(50), nullable=False),
        Index("ix_elements_code", "code"),
    )

    with eng.connect() as conn:
        problemes = verifier_compatibilite_schema(conn, ref)
    assert any("nom attendu ix_elements_code" in p for p in problemes)

    # Index partiel ne correspond pas à un index global attendu
    sig_attendue = (
        (("code", "asc"),),
        True,
        "btree",
        None,
        (),
    )
    sig_partielle = (
        (("code", "asc"),),
        True,
        "btree",
        "code is not null",
        (),
    )
    assert init_db_module._index_correspond(sig_attendue, sig_partielle) is False


def test_contrainte_check_reellement_differente(tmp_path: Path) -> None:
    eng = create_engine(f"sqlite:///{tmp_path / 'check_diff.db'}")
    meta = MetaData()
    Table(
        "offres_test",
        meta,
        Column("id", Integer, primary_key=True),
        Column("statut", String(20), nullable=False),
        CheckConstraint("statut IN ('postulee')", name="ck_offres_test_statut"),
    )
    meta.create_all(bind=eng)

    ref = MetaData()
    Table(
        "offres_test",
        ref,
        Column("id", Integer, primary_key=True),
        Column("statut", String(20), nullable=False),
        CheckConstraint("statut IN ('POSTULEE')", name="ck_offres_test_statut"),
    )

    with eng.connect() as conn:
        problemes = verifier_compatibilite_schema(conn, ref)
    assert any("Contrainte CHECK ck_offres_test_statut différente" in p for p in problemes)
