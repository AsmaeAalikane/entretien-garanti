"""Tests d'intégration PostgreSQL : import du CV (POST /cv/upload) et lettre (POST /documents/generate)."""

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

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
from app.models import Formule, Offre, Profil, Utilisateur
from app.routers import cv as cv_router
from app.routers import generation as generation_router
from app.schemas.cv import Competences, Identite, ProfilCV
from app.services.controles_documents import ErreurHallucinationDocument, competence_equivalente
from app.services.llm_client import ErreurFournisseur
from app.services.quotas import lire_utilisation

CV_DOCX = Path(__file__).parent / "sample_cv.docx"


@pytest.fixture
def db() -> Iterator[Session]:
    """Chaque test tourne dans une transaction PostgreSQL annulée ensuite."""
    connection = engine.connect()
    transaction = connection.begin()
    Base.metadata.create_all(bind=connection)
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    session.execute(
        insert(Formule)
        .values(nom="GRATUITE", description="Formule de test", limite_offres=10,
                limite_lettres=2, matching_ia=True, active=True)
        .on_conflict_do_nothing(index_elements=[Formule.nom])
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def utilisateur(db: Session) -> Utilisateur:
    formule = db.scalar(select(Formule).where(Formule.nom == "GRATUITE"))
    user = Utilisateur(id_formule=formule.id_formule, nom="Fictive", prenom="Sara",
                       email="sara.fictive@exemple-demo.com", mot_de_passe_hache="hachage")
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def client(db: Session, utilisateur: Utilisateur) -> TestClient:
    app = FastAPI()
    app.include_router(cv_router.router)
    app.include_router(generation_router.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: utilisateur
    return TestClient(app)


def _profil_fictif() -> ProfilCV:
    return ProfilCV(
        langue_cv="fr",
        identite=Identite(nom_complet="Sara Fictive", ville="Casablanca"),
        titre_profil="Data Engineer Junior",
        competences=Competences(techniques=["Python", "SQL"]),
    )


def _faux_llm(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    appels: list[str] = []

    def generer_json(_instructions, texte, _modele, **_options):
        appels.append(texte)
        return SimpleNamespace(objet=_profil_fictif())

    monkeypatch.setattr(cv_router, "generer_json", generer_json)
    return appels


def _offre(db: Session) -> Offre:
    offre = Offre(source="Demo", reference_externe="DEMO-1", titre="Data Engineer",
                  entreprise="Entreprise Fictive", url="https://exemple-demo.com/offre-1",
                  competences_demandees=["Python", "SQL"])
    db.add(offre)
    db.flush()
    return offre


def _profil_en_base(db: Session, utilisateur: Utilisateur) -> Profil:
    profil = Profil(id_utilisateur=utilisateur.id_utilisateur, statut_parsing="SUCCES",
                    profil=_profil_fictif().model_dump(mode="json"))
    db.add(profil)
    db.flush()
    return profil


# --- Import du CV ---

def test_import_docx_cree_le_profil(client, db, utilisateur, monkeypatch):
    appels = _faux_llm(monkeypatch)
    with CV_DOCX.open("rb") as fichier:
        reponse = client.post("/cv/upload", files={"fichier": ("cv.docx", fichier)})

    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps["statut_parsing"] == "SUCCES"
    assert corps["profil"]["titre_profil"] == "Data Engineer Junior"
    assert len(appels) == 1 and appels[0].strip()
    profil = db.scalar(select(Profil).where(Profil.id_utilisateur == utilisateur.id_utilisateur))
    assert profil.cv_id == corps["cv_id"]
    assert profil.metadata_ingestion["extension_fichier"] == ".docx"


def test_second_import_remplace_le_profil(client, db, utilisateur, monkeypatch):
    _faux_llm(monkeypatch)
    for _ in range(2):
        with CV_DOCX.open("rb") as fichier:
            assert client.post("/cv/upload", files={"fichier": ("cv.docx", fichier)}).status_code == 200
    profils = db.scalars(select(Profil).where(Profil.id_utilisateur == utilisateur.id_utilisateur)).all()
    assert len(profils) == 1


def test_format_non_supporte(client, monkeypatch):
    _faux_llm(monkeypatch)
    reponse = client.post("/cv/upload", files={"fichier": ("cv.txt", b"texte")})
    assert reponse.status_code == 415


def test_fichier_illisible(client, monkeypatch):
    _faux_llm(monkeypatch)
    reponse = client.post("/cv/upload", files={"fichier": ("cv.pdf", b"pas un pdf")})
    assert reponse.status_code == 422


def test_fournisseur_indisponible(client, monkeypatch):
    def en_panne(*_args, **_kwargs):
        raise ErreurFournisseur("Service indisponible.")

    monkeypatch.setattr(cv_router, "generer_json", en_panne)
    with CV_DOCX.open("rb") as fichier:
        reponse = client.post("/cv/upload", files={"fichier": ("cv.docx", fichier)})
    assert reponse.status_code == 503


def test_lire_profil_absent_puis_present(client, db, utilisateur):
    assert client.get("/cv/profil").status_code == 404
    _profil_en_base(db, utilisateur)
    assert client.get("/cv/profil").json()["profil"]["titre_profil"] == "Data Engineer Junior"


# --- Lettre de motivation ---

def _fausse_lettre(monkeypatch, erreur: Exception | None = None):
    def generer(_profil, _offre, **_options):
        if erreur:
            raise erreur
        return SimpleNamespace(texte_final="Madame, Monsieur, ...", avertissements=[])

    monkeypatch.setattr(generation_router, "generer_lettre_motivation", generer)


def test_lettre_sans_profil(client, db):
    offre = _offre(db)
    assert client.post("/documents/generate", json={"id_offre": offre.id_offre}).status_code == 404


def test_lettre_compte_une_lettre(client, db, utilisateur, monkeypatch):
    _fausse_lettre(monkeypatch)
    _profil_en_base(db, utilisateur)
    offre = _offre(db)

    reponse = client.post("/documents/generate", json={"id_offre": offre.id_offre})

    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["texte"].startswith("Madame")
    assert reponse.json()["lettres_restantes"] == 1
    assert lire_utilisation(db, utilisateur).nombre_lettres_generees == 1


def test_lettre_rejetee_ne_compte_rien(client, db, utilisateur, monkeypatch):
    _fausse_lettre(monkeypatch, ErreurHallucinationDocument("refus"))
    _profil_en_base(db, utilisateur)
    offre = _offre(db)

    reponse = client.post("/documents/generate", json={"id_offre": offre.id_offre})

    assert reponse.status_code == 422
    assert lire_utilisation(db, utilisateur).nombre_lettres_generees == 0


def test_lettre_quota_atteint(client, db, utilisateur, monkeypatch):
    _fausse_lettre(monkeypatch)
    _profil_en_base(db, utilisateur)
    offre = _offre(db)
    for _ in range(2):
        assert client.post("/documents/generate", json={"id_offre": offre.id_offre}).status_code == 200

    assert client.post("/documents/generate", json={"id_offre": offre.id_offre}).status_code == 403


# --- Contrôle des compétences ---

@pytest.mark.parametrize("court, long", [("spark", "Apache Spark"), ("airflow", "Apache Airflow")])
def test_alias_apache(court, long):
    assert competence_equivalente(court, long)
