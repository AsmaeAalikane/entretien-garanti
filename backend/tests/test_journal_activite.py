"""Tests unitaires et d'intégration PostgreSQL pour la table journal_activite."""

from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.journal import router as journal_router
from app.core.deps import get_current_user
from app.database.base import Base
from app.database.connection import engine
from app.database.session import get_db
from app.models import Formule, JournalActivite, Utilisateur
from app.schemas.journal_activite import (
    JournalActiviteCreate,
    JournalActiviteListResponse,
    JournalActiviteResponse,
)
from app.services.journal_service import enregistrer_activite, lister_activites

FORMULES_TEST = (
    {
        "nom": "GRATUITE",
        "description": "Formule gratuite de test",
        "limite_offres": 10,
        "limite_lettres": 2,
        "matching_ia": True,
        "active": True,
    },
)


@pytest.fixture
def db() -> Iterator[Session]:
    """Exécute chaque test dans une transaction PostgreSQL annulée ensuite."""
    connection = engine.connect()
    transaction = connection.begin()
    Base.metadata.create_all(bind=connection)
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    session.execute(
        insert(Formule)
        .values(FORMULES_TEST)
        .on_conflict_do_nothing(index_elements=[Formule.nom])
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


def _utilisateur(db: Session, email: str = "journal@example.com") -> Utilisateur:
    formule = db.scalar(select(Formule).where(Formule.nom == "GRATUITE"))
    user = Utilisateur(
        id_formule=formule.id_formule,
        nom="Test",
        prenom="Journal",
        email=email,
        mot_de_passe_hache="hachage",
    )
    db.add(user)
    db.flush()
    return user


def _app_journal(db: Session, user: Utilisateur | None = None) -> FastAPI:
    app = FastAPI()
    app.include_router(journal_router)
    app.dependency_overrides[get_db] = lambda: db
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    return app


def test_creation_entree_utilisateur_et_entree_systeme(db: Session) -> None:
    user = _utilisateur(db)

    entree_user = enregistrer_activite(
        db=db,
        utilisateur_id=user.id_utilisateur,
        agent_module="matching_ia",
        type_action="MATCHING_LANCE",
        statut="SUCCES",
        description="Calcul des scores terminé pour l'utilisateur.",
        commit=False,
    )
    entree_sys = enregistrer_activite(
        db=db,
        utilisateur_id=None,
        agent_module="collecteur_offres",
        type_action="SCRAPING_LANCE",
        statut="EN_COURS",
        description="Collecte planifiée Rekrute et Emploi.ma.",
        commit=False,
    )

    assert entree_user is not None
    assert entree_user.id is not None
    assert entree_user.utilisateur_id == user.id_utilisateur
    assert entree_user.statut == "SUCCES"
    assert entree_user.cree_le is not None

    assert entree_sys is not None
    assert entree_sys.id is not None
    assert entree_sys.utilisateur_id is None
    assert entree_sys.statut == "EN_COURS"


def test_suppression_utilisateur_passe_utilisateur_id_a_null(db: Session) -> None:
    user = _utilisateur(db, "cascade_null@example.com")
    entree = enregistrer_activite(
        db=db,
        utilisateur_id=user.id_utilisateur,
        agent_module="coach_entretien",
        type_action="SIMULATION_DEMARREE",
        description="Simulation entretien lancée.",
        commit=False,
    )
    assert entree is not None
    entree_id = entree.id

    db.delete(user)
    db.flush()
    db.expire_all()

    rechargee = db.get(JournalActivite, entree_id)
    assert rechargee is not None
    assert rechargee.utilisateur_id is None


def test_stockage_et_lecture_metadonnees_jsonb(db: Session) -> None:
    meta = {
        "source": "Rekrute",
        "nombre_offres": 34,
        "duree_ms": 1842.5,
        "fallback_active": False,
        "villes": ["Casablanca", "Rabat"],
        "erreurs": [],
    }
    entree = enregistrer_activite(
        db=db,
        agent_module="collecteur_offres",
        type_action="OFFRE_ENREGISTREE",
        statut="SUCCES",
        description="34 offres enregistrées dans PostgreSQL.",
        metadonnees=meta,
        commit=False,
    )
    assert entree is not None

    db.expire_all()
    rechargee = db.get(JournalActivite, entree.id)
    assert rechargee is not None
    assert rechargee.metadonnees == meta
    assert rechargee.metadonnees["nombre_offres"] == 34
    assert rechargee.metadonnees["villes"] == ["Casablanca", "Rabat"]


def test_enregistrer_activite_est_non_bloquant_en_cas_d_erreur(db: Session) -> None:
    user = _utilisateur(db, "resilient@example.com")

    # Statut invalide violant la CheckConstraint : ne doit pas lever d'exception
    # ni corrompre la transaction métier en cours.
    echec = enregistrer_activite(
        db=db,
        utilisateur_id=user.id_utilisateur,
        agent_module="collecteur_offres",
        type_action="TEST_ERREUR",
        statut="STATUT_INVALIDE",
        description="Doit échouer proprement.",
        commit=False,
    )
    assert echec is None

    # La session utilisateur reste utilisable après le rollback du savepoint
    assert db.get(Utilisateur, user.id_utilisateur) is not None


def test_lister_activites_filtrage_et_tri_chronologique(db: Session) -> None:
    user_a = _utilisateur(db, "a@example.com")
    user_b = _utilisateur(db, "b@example.com")
    base_time = datetime(2026, 12, 8, 10, 0, 0, tzinfo=timezone.utc)

    e1 = JournalActivite(
        utilisateur_id=user_a.id_utilisateur,
        agent_module="collecteur_offres",
        type_action="SCRAPING_LANCE",
        statut="SUCCES",
        description="Collecte 1",
        cree_le=base_time,
    )
    e2 = JournalActivite(
        utilisateur_id=user_b.id_utilisateur,
        agent_module="matching_ia",
        type_action="ANALYSE_CV",
        statut="ECHEC",
        description="Erreur parsing",
        cree_le=base_time + timedelta(minutes=5),
    )
    e3 = JournalActivite(
        utilisateur_id=user_a.id_utilisateur,
        agent_module="collecteur_offres",
        type_action="OFFRE_ENREGISTREE",
        statut="AVERTISSEMENT",
        description="Collecte 2 avec avertissement",
        cree_le=base_time + timedelta(minutes=10),
    )
    db.add_all([e1, e2, e3])
    db.flush()

    tous = lister_activites(db)
    assert tous["total"] == 3
    assert [item.description for item in tous["items"]] == [
        "Collecte 2 avec avertissement",
        "Erreur parsing",
        "Collecte 1",
    ]

    par_module = lister_activites(db, agent_module="collecteur_offres")
    assert par_module["total"] == 2
    assert [item.id for item in par_module["items"]] == [e3.id, e1.id]

    par_statut = lister_activites(db, statut="ECHEC")
    assert par_statut["total"] == 1
    assert par_statut["items"][0].id == e2.id

    par_user_page = lister_activites(
        db, utilisateur_id=user_a.id_utilisateur, limit=1, offset=1
    )
    assert par_user_page["total"] == 2
    assert len(par_user_page["items"]) == 1
    assert par_user_page["items"][0].id == e1.id


def test_route_get_api_journal_requiert_auth(db: Session) -> None:
    with TestClient(_app_journal(db)) as client:
        reponse = client.get("/api/journal")
    assert reponse.status_code == 401


def test_route_get_api_journal_filtres_tri_et_app_principale(db: Session) -> None:
    user = _utilisateur(db, "api@example.com")
    base_time = datetime(2026, 12, 8, 12, 0, 0, tzinfo=timezone.utc)

    ancien = JournalActivite(
        utilisateur_id=user.id_utilisateur,
        agent_module="coach_entretien",
        type_action="SESSION_LANCEE",
        statut="SUCCES",
        description="Session 1",
        metadonnees={"score": 78},
        cree_le=base_time,
    )
    recent = JournalActivite(
        utilisateur_id=None,
        agent_module="collecteur_offres",
        type_action="SCRAPING_LANCE",
        statut="AVERTISSEMENT",
        description="Fallback activé sur Emploi.ma",
        metadonnees={"source": "Emploi.ma", "fallback": True},
        cree_le=base_time + timedelta(minutes=15),
    )
    db.add_all([ancien, recent])
    db.flush()

    with TestClient(_app_journal(db, user)) as client:
        resp_all = client.get("/api/journal")
        assert resp_all.status_code == 200
        donnees = JournalActiviteListResponse.model_validate(resp_all.json())
        assert donnees.total == 2
        assert [item.description for item in donnees.items] == [
            "Fallback activé sur Emploi.ma",
            "Session 1",
        ]

        resp_filtre = client.get(
            "/api/journal",
            params={"agent_module": "collecteur_offres", "statut": "AVERTISSEMENT"},
        )
        assert resp_filtre.status_code == 200
        filtre_json = resp_filtre.json()
        assert filtre_json["total"] == 1
        assert filtre_json["items"][0]["metadonnees"] == {
            "source": "Emploi.ma",
            "fallback": True,
        }


def test_application_principale_expose_route_journal() -> None:
    from app.main import app

    connection = engine.connect()
    transaction = connection.begin()
    Base.metadata.create_all(bind=connection)
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    session.execute(
        insert(Formule)
        .values(FORMULES_TEST)
        .on_conflict_do_nothing(index_elements=[Formule.nom])
    )
    user = _utilisateur(session, "main_app@example.com")
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        with TestClient(app) as client:
            resp_main = client.get("/api/journal")
            resp_v1 = client.get("/api/v1/journal")
        assert resp_main.status_code == 200
        assert resp_v1.status_code == 200
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        session.close()
        transaction.rollback()
        connection.close()


def test_schemas_pydantic_journal() -> None:
    payload = JournalActiviteCreate(
        agent_module="lettre_motivation",
        type_action="GENERATION_LETTRE",
        description="Lettre générée en français.",
        metadonnees={"mots": 240},
    )
    assert payload.statut == "SUCCES"

    with pytest.raises(ValidationError):
        JournalActiviteCreate(
            agent_module="lettre_motivation",
            type_action="GENERATION_LETTRE",
            statut="INVALIDE",  # type: ignore[arg-type]
            description="Doit échouer.",
        )

    assert "from_attributes" in JournalActiviteResponse.model_config
