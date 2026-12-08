"""Tests d'intégration PostgreSQL des quotas mensuels et des endpoints d'abonnement."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.base import Base
from app.database.connection import engine
from app.database.session import get_db
from app.models import Formule, Utilisateur
from app.routers.abonnement import router as abonnement_router
from app.services import plan_manager
from app.services.quotas import (
    enregistrer_usage,
    premier_jour_mois_suivant,
    verifier_matching_autorise,
    verifier_quota,
)

FORMULES_TEST = (
    {
        "nom": "GRATUITE",
        "description": "Formule gratuite de test",
        "limite_offres": 10,
        "limite_lettres": 2,
        "matching_ia": True,
        "active": True,
    },
    {
        "nom": "STANDARD",
        "description": "Formule standard de test",
        "limite_offres": 50,
        "limite_lettres": 20,
        "matching_ia": True,
        "active": True,
    },
    {
        "nom": "PREMIUM",
        "description": "Formule premium de test",
        "limite_offres": -1,
        "limite_lettres": -1,
        "matching_ia": True,
        "active": True,
    },
    {
        "nom": "TEST_SANS_MATCHING",
        "description": "Formule de test sans matching",
        "limite_offres": 10,
        "limite_lettres": 2,
        "matching_ia": False,
        "active": True,
    },
    {
        "nom": "TEST_INACTIVE",
        "description": "Formule de test inactive",
        "limite_offres": 5,
        "limite_lettres": 1,
        "matching_ia": True,
        "active": False,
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


def _fixer_aujourd_hui(monkeypatch: pytest.MonkeyPatch, jour: date) -> None:
    class DateFixe(date):
        @classmethod
        def today(cls) -> date:
            return jour

    monkeypatch.setattr(plan_manager, "date", DateFixe)


@pytest.fixture(autouse=True)
def decembre(monkeypatch: pytest.MonkeyPatch) -> None:
    _fixer_aujourd_hui(monkeypatch, date(2026, 12, 10))


def _formule(db: Session, nom: str) -> Formule:
    return db.scalar(select(Formule).where(Formule.nom == nom))


def _utilisateur(
    db: Session, email: str = "personne@example.com", formule: str = "GRATUITE"
) -> Utilisateur:
    user = Utilisateur(
        id_formule=_formule(db, formule).id_formule,
        nom="Nom",
        prenom="Prénom",
        email=email,
        mot_de_passe_hache="hachage",
    )
    db.add(user)
    db.flush()
    return user


def _routeur_actions() -> APIRouter:
    routeur = APIRouter()

    @routeur.post("/lettres")
    def generer_lettre(
        echec: bool = False,
        db: Session = Depends(get_db),
        utilisateur: Utilisateur = Depends(verifier_quota("lettres")),
    ):
        if echec:
            raise HTTPException(status_code=502, detail="Génération impossible")
        utilisation = enregistrer_usage(db, utilisateur, "lettres")
        db.commit()
        return utilisation

    @routeur.post("/offres")
    def consulter_offre(
        db: Session = Depends(get_db),
        utilisateur: Utilisateur = Depends(verifier_quota("offres")),
    ):
        utilisation = enregistrer_usage(db, utilisateur, "offres")
        db.commit()
        return utilisation

    @routeur.post("/matching")
    def lancer_matching(
        utilisateur: Utilisateur = Depends(verifier_matching_autorise),
    ):
        return {"id_utilisateur": utilisateur.id_utilisateur}

    return routeur


def _app_test(db: Session, user: Utilisateur | None = None) -> FastAPI:
    app = FastAPI()
    app.include_router(abonnement_router)
    app.include_router(_routeur_actions())
    app.dependency_overrides[get_db] = lambda: db
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    return app


def test_premier_jour_mois_suivant() -> None:
    assert premier_jour_mois_suivant(date(2026, 11, 30)) == date(2026, 12, 1)
    assert premier_jour_mois_suivant(date(2026, 12, 10)) == date(2027, 1, 1)


def test_action_inconnue_refusee() -> None:
    with pytest.raises(ValueError):
        verifier_quota("export")


def test_sous_la_limite_compte_et_renvoie_le_reste(db: Session) -> None:
    user = _utilisateur(db)
    with TestClient(_app_test(db, user)) as client:
        reponse = client.post("/lettres")

    assert reponse.status_code == 200
    assert reponse.json() == {
        "action": "lettres",
        "limite": 2,
        "utilise": 1,
        "restant": 1,
        "renouvellement": "2027-01-01",
    }


def test_limite_atteinte_renvoie_403_detaille(db: Session) -> None:
    user = _utilisateur(db)
    with TestClient(_app_test(db, user)) as client:
        assert client.post("/lettres").status_code == 200
        assert client.post("/lettres").status_code == 200
        reponse = client.post("/lettres")

    assert reponse.status_code == 403
    detail = reponse.json()["detail"]
    assert detail == {
        "code": "QUOTA_DEPASSE",
        "action": "lettres",
        "message": detail["message"],
        "formule": "GRATUITE",
        "limite": 2,
        "utilise": 2,
        "restant": 0,
        "renouvellement": "2027-01-01",
    }
    assert "GRATUITE" in detail["message"]
    assert "01/01/2027" in detail["message"]


def test_limite_des_offres_atteinte(db: Session) -> None:
    user = _utilisateur(db)
    with TestClient(_app_test(db, user)) as client:
        for _ in range(10):
            assert client.post("/offres").status_code == 200
        reponse = client.post("/offres")

    assert reponse.status_code == 403
    assert reponse.json()["detail"]["action"] == "offres"
    assert reponse.json()["detail"]["limite"] == 10


def test_enregistrer_usage_convertit_l_erreur_du_compteur(db: Session) -> None:
    user = _utilisateur(db)
    enregistrer_usage(db, user, "lettres")
    enregistrer_usage(db, user, "lettres")
    with pytest.raises(HTTPException) as erreur:
        enregistrer_usage(db, user, "lettres")

    assert erreur.value.status_code == 403
    assert erreur.value.detail["code"] == "QUOTA_DEPASSE"
    assert erreur.value.detail["utilise"] == 2


def test_premium_est_illimite(db: Session) -> None:
    user = _utilisateur(db, formule="PREMIUM")
    with TestClient(_app_test(db, user)) as client:
        for _ in range(25):
            assert client.post("/lettres").status_code == 200
        reponse = client.get("/abonnement")

    lettres = reponse.json()["lettres"]
    assert lettres["limite"] is None
    assert lettres["restant"] is None
    assert lettres["utilise"] == 25


def test_nouveau_mois_remet_le_compteur_a_zero(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = _utilisateur(db)
    with TestClient(_app_test(db, user)) as client:
        client.post("/lettres")
        client.post("/lettres")
        assert client.post("/lettres").status_code == 403

        _fixer_aujourd_hui(monkeypatch, date(2027, 1, 3))
        avant = client.get("/abonnement").json()
        reponse = client.post("/lettres")

    assert avant["lettres"]["utilise"] == 0
    assert avant["renouvellement"] == "2027-02-01"
    assert reponse.status_code == 200
    assert reponse.json()["utilise"] == 1


def test_fonctionnalite_non_incluse(db: Session) -> None:
    user = _utilisateur(db, formule="TEST_SANS_MATCHING")
    with TestClient(_app_test(db, user)) as client:
        reponse = client.post("/matching")

    assert reponse.status_code == 403
    detail = reponse.json()["detail"]
    assert detail["code"] == "FONCTIONNALITE_NON_INCLUSE"
    assert detail["action"] == "matching"
    assert detail["formule"] == "TEST_SANS_MATCHING"
    assert detail["message"]


def test_matching_autorise(db: Session) -> None:
    user = _utilisateur(db)
    with TestClient(_app_test(db, user)) as client:
        reponse = client.post("/matching")

    assert reponse.status_code == 200


@pytest.mark.parametrize(
    ("methode", "route"),
    [("get", "/formules"), ("get", "/abonnement"), ("put", "/abonnement"), ("post", "/lettres")],
)
def test_sans_jeton_refuse(db: Session, methode: str, route: str) -> None:
    with TestClient(_app_test(db)) as client:
        reponse = client.request(methode, route, json={"id_formule": 1})

    assert reponse.status_code == 401


def test_deux_utilisateurs_ont_des_compteurs_separes(db: Session) -> None:
    premier = _utilisateur(db, email="premier@example.com")
    second = _utilisateur(db, email="second@example.com")
    with TestClient(_app_test(db, premier)) as client:
        client.post("/lettres")
        client.post("/lettres")
        assert client.post("/lettres").status_code == 403
    with TestClient(_app_test(db, second)) as client:
        reponse = client.post("/lettres")

    assert reponse.status_code == 200
    assert reponse.json()["utilise"] == 1


def test_action_echouee_ne_consomme_pas_le_quota(db: Session) -> None:
    user = _utilisateur(db)
    with TestClient(_app_test(db, user)) as client:
        assert client.post("/lettres", params={"echec": True}).status_code == 502
        reponse = client.get("/abonnement")

    assert reponse.json()["lettres"]["utilise"] == 0
    assert reponse.json()["lettres"]["restant"] == 2


def test_get_formules_liste_les_formules_actives(db: Session) -> None:
    user = _utilisateur(db)
    with TestClient(_app_test(db, user)) as client:
        reponse = client.get("/formules")

    assert reponse.status_code == 200
    formules = {formule["nom"]: formule for formule in reponse.json()}
    assert {"GRATUITE", "STANDARD", "PREMIUM"} <= set(formules)
    assert "TEST_INACTIVE" not in formules
    assert formules["GRATUITE"]["limite_offres"] == 10
    assert formules["GRATUITE"]["limite_lettres"] == 2
    assert formules["PREMIUM"]["limite_offres"] is None
    assert formules["PREMIUM"]["limite_lettres"] is None


def test_get_abonnement(db: Session) -> None:
    user = _utilisateur(db)
    with TestClient(_app_test(db, user)) as client:
        client.post("/offres")
        reponse = client.get("/abonnement")

    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["formule"]["nom"] == "GRATUITE"
    assert corps["offres"] == {
        "action": "offres",
        "limite": 10,
        "utilise": 1,
        "restant": 9,
        "renouvellement": "2027-01-01",
    }
    assert corps["lettres"]["utilise"] == 0
    assert corps["renouvellement"] == "2027-01-01"


def test_put_abonnement_formule_inconnue(db: Session) -> None:
    user = _utilisateur(db)
    with TestClient(_app_test(db, user)) as client:
        reponse = client.put("/abonnement", json={"id_formule": 999_999})

    assert reponse.status_code == 404


def test_put_abonnement_formule_inactive(db: Session) -> None:
    user = _utilisateur(db)
    inactive = _formule(db, "TEST_INACTIVE")
    with TestClient(_app_test(db, user)) as client:
        reponse = client.put("/abonnement", json={"id_formule": inactive.id_formule})

    assert reponse.status_code == 400
    assert user.formule.nom == "GRATUITE"


def test_put_abonnement_change_de_formule_et_garde_les_compteurs(db: Session) -> None:
    user = _utilisateur(db)
    standard = _formule(db, "STANDARD")
    with TestClient(_app_test(db, user)) as client:
        client.post("/lettres")
        client.post("/lettres")
        assert client.post("/lettres").status_code == 403
        reponse = client.put("/abonnement", json={"id_formule": standard.id_formule})
        apres = client.post("/lettres")

    assert reponse.status_code == 200
    assert reponse.json()["formule"]["nom"] == "STANDARD"
    assert reponse.json()["lettres"] == {
        "action": "lettres",
        "limite": 20,
        "utilise": 2,
        "restant": 18,
        "renouvellement": "2027-01-01",
    }
    assert apres.status_code == 200
    assert apres.json()["utilise"] == 3
    assert user.id_formule == standard.id_formule
