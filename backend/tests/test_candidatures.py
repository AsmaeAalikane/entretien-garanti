"""Tests d'intégration PostgreSQL des endpoints de suivi des candidatures."""

from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.base import Base
from app.database.connection import engine
from app.database.session import get_db
from app.models import Candidature, Formule, MatchingResultat, Offre, Profil, Utilisateur
from app.routers.candidatures import router as candidatures_router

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


def _utilisateur(db: Session, email: str = "personne@example.com") -> Utilisateur:
    gratuite = db.scalar(select(Formule).where(Formule.nom == "GRATUITE"))
    user = Utilisateur(
        id_formule=gratuite.id_formule,
        nom="Nom",
        prenom="Prénom",
        email=email,
        mot_de_passe_hache="hachage",
    )
    db.add(user)
    db.flush()
    return user


def _profil(db: Session, user: Utilisateur) -> Profil:
    profil = Profil(id_utilisateur=user.id_utilisateur, statut_parsing="SUCCES")
    db.add(profil)
    db.flush()
    return profil


def _candidature(
    db: Session,
    profil: Profil,
    reference: str,
    titre: str,
    entreprise: str,
    statut: str = "POSTULEE",
    jour: int = 1,
    score: float = 80.0,
) -> Candidature:
    offre = Offre(
        source="source",
        reference_externe=reference,
        titre=titre,
        entreprise=entreprise,
        ville="Rabat",
        url=f"https://example.test/offres/{reference}",
    )
    db.add(offre)
    db.flush()
    matching = MatchingResultat(
        id_profil=profil.id_profil, id_offre=offre.id_offre, score_matching=score
    )
    db.add(matching)
    db.flush()
    candidature = Candidature(
        id_matching=matching.id_matching,
        statut=statut,
        date_creation=datetime(2026, 11, jour, 10, 0),
    )
    db.add(candidature)
    db.flush()
    return candidature


def _jeu_de_candidatures(db: Session, user: Utilisateur) -> list[Candidature]:
    profil = _profil(db, user)
    return [
        _candidature(db, profil, "a", "Data Analyst", "Atlas Data", "POSTULEE", 3, 91),
        _candidature(db, profil, "b", "Data Engineer", "Nord Conseil", "ENTRETIEN", 5, 84),
        _candidature(db, profil, "c", "Analyste BI", "Atlas Data", "REFUS", 1, 72),
        _candidature(db, profil, "d", "Data Scientist", "Sud Tech", "ACCEPTE", 4, 88),
    ]


def _app_test(db: Session, user: Utilisateur | None = None) -> FastAPI:
    app = FastAPI()
    app.include_router(candidatures_router)
    app.dependency_overrides[get_db] = lambda: db
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    return app


def test_sans_jeton_refuse(db: Session) -> None:
    with TestClient(_app_test(db)) as client:
        assert client.get("/candidatures").status_code == 401
        assert client.patch("/candidatures/1/statut", json={"statut": "REFUS"}).status_code == 401


def test_liste_vide(db: Session) -> None:
    user = _utilisateur(db)
    with TestClient(_app_test(db, user)) as client:
        reponse = client.get("/candidatures")

    assert reponse.status_code == 200
    assert reponse.json() == {
        "total": 0,
        "limit": 10,
        "offset": 0,
        "items": [],
        "resume": {"POSTULEE": 0, "ACCEPTE": 0, "ENTRETIEN": 0, "REFUS": 0},
    }


def test_liste_triee_par_date_avec_offre_score_et_resume(db: Session) -> None:
    user = _utilisateur(db)
    _jeu_de_candidatures(db, user)
    with TestClient(_app_test(db, user)) as client:
        recentes = client.get("/candidatures").json()
        anciennes = client.get("/candidatures", params={"ordre": "ancien"}).json()

    assert [item["titre"] for item in recentes["items"]] == [
        "Data Engineer",
        "Data Scientist",
        "Data Analyst",
        "Analyste BI",
    ]
    assert anciennes["items"][0]["titre"] == "Analyste BI"
    premiere = recentes["items"][0]
    assert premiere["entreprise"] == "Nord Conseil"
    assert premiere["ville"] == "Rabat"
    assert premiere["score_matching"] == 84
    assert premiere["statut"] == "ENTRETIEN"
    assert recentes["total"] == 4
    assert recentes["resume"] == {"POSTULEE": 1, "ACCEPTE": 1, "ENTRETIEN": 1, "REFUS": 1}


def test_filtre_par_statut_garde_le_resume_complet(db: Session) -> None:
    user = _utilisateur(db)
    _jeu_de_candidatures(db, user)
    with TestClient(_app_test(db, user)) as client:
        corps = client.get("/candidatures", params={"statut": "REFUS"}).json()

    assert corps["total"] == 1
    assert corps["items"][0]["titre"] == "Analyste BI"
    assert sum(corps["resume"].values()) == 4


def test_recherche_par_titre_ou_entreprise(db: Session) -> None:
    user = _utilisateur(db)
    _jeu_de_candidatures(db, user)
    with TestClient(_app_test(db, user)) as client:
        par_entreprise = client.get("/candidatures", params={"recherche": "atlas"}).json()
        par_titre = client.get("/candidatures", params={"recherche": "scientist"}).json()
        joker = client.get("/candidatures", params={"recherche": "%"}).json()

    assert par_entreprise["total"] == 2
    assert [item["titre"] for item in par_titre["items"]] == ["Data Scientist"]
    assert joker["total"] == 0


def test_pagination(db: Session) -> None:
    user = _utilisateur(db)
    _jeu_de_candidatures(db, user)
    with TestClient(_app_test(db, user)) as client:
        page = client.get("/candidatures", params={"limit": 3, "offset": 3}).json()

    assert page["total"] == 4
    assert len(page["items"]) == 1
    assert page["items"][0]["titre"] == "Analyste BI"


def test_statut_invalide_refuse(db: Session) -> None:
    user = _utilisateur(db)
    with TestClient(_app_test(db, user)) as client:
        assert client.get("/candidatures", params={"statut": "INCONNU"}).status_code == 422
        reponse = client.patch("/candidatures/1/statut", json={"statut": "INCONNU"})

    assert reponse.status_code == 422


def test_changer_le_statut(db: Session) -> None:
    user = _utilisateur(db)
    candidature = _jeu_de_candidatures(db, user)[0]
    with TestClient(_app_test(db, user)) as client:
        reponse = client.patch(
            f"/candidatures/{candidature.id_candidature}/statut",
            json={"statut": "ENTRETIEN"},
        )
        resume = client.get("/candidatures").json()["resume"]

    assert reponse.status_code == 200
    assert reponse.json()["statut"] == "ENTRETIEN"
    assert reponse.json()["titre"] == "Data Analyst"
    assert resume["ENTRETIEN"] == 2
    assert resume["POSTULEE"] == 0


def test_statut_accepte_desactive_les_notifications(db: Session) -> None:
    user = _utilisateur(db)
    candidature = _jeu_de_candidatures(db, user)[0]
    with TestClient(_app_test(db, user)) as client:
        client.patch(
            f"/candidatures/{candidature.id_candidature}/statut",
            json={"statut": "ACCEPTE"},
        )

    assert user.notifications_actives is False


def test_un_utilisateur_ne_voit_ni_ne_modifie_les_candidatures_d_un_autre(
    db: Session,
) -> None:
    proprietaire = _utilisateur(db, "proprietaire@example.com")
    autre = _utilisateur(db, "autre@example.com")
    candidature = _jeu_de_candidatures(db, proprietaire)[0]
    with TestClient(_app_test(db, autre)) as client:
        liste = client.get("/candidatures").json()
        reponse = client.patch(
            f"/candidatures/{candidature.id_candidature}/statut",
            json={"statut": "REFUS"},
        )

    assert liste["total"] == 0
    assert reponse.status_code == 404
    assert reponse.json()["detail"] == "Candidature introuvable."
    db.refresh(candidature)
    assert candidature.statut == "POSTULEE"
