"""Tests d'intégration PostgreSQL des contraintes et règles métier."""

from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.base import Base
from app.database.connection import engine
from app.database.session import get_db
from app.models import (
    Candidature,
    Formule,
    MatchingResultat,
    Offre,
    Profil,
    Utilisateur,
    UtilisationFormule,
)
from app.routers import matching as matching_module
from app.routers.auth import router as auth_router
from app.routers.matching import router as matching_router
from app.routers.offres import router as offres_router
from app.schemas.matching import ResultatMatching
from app.services.application_manager import mettre_a_jour_statut
from app.services.matching_persistence import (
    enregistrer_collecte_et_matchings,
    sauvegarder_offres_collectees,
)
from app.services.plan_manager import incrementer_lettres, incrementer_offres

FORMULES_TEST = (
    {
        "nom": "GRATUITE",
        "description": "À compléter",
        "limite_offres": 10,
        "limite_lettres": 2,
        "matching_ia": True,
        "active": True,
    },
    {
        "nom": "STANDARD",
        "description": "À compléter",
        "limite_offres": 50,
        "limite_lettres": 20,
        "matching_ia": True,
        "active": True,
    },
    {
        "nom": "PREMIUM",
        "description": "À compléter",
        "limite_offres": -1,
        "limite_lettres": -1,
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


def _utilisateur(
    db: Session, email: str = "personne@example.com", formule: str = "GRATUITE"
) -> Utilisateur:
    abonnement = db.scalar(select(Formule).where(Formule.nom == formule))
    user = Utilisateur(
        id_formule=abonnement.id_formule,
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


def _offre(db: Session, suffixe: str = "1") -> Offre:
    offre = Offre(
        source="source",
        reference_externe=suffixe,
        titre="Ingénieur Python",
        entreprise="Entreprise",
        url="https://example.test/offre",
    )
    db.add(offre)
    db.flush()
    return offre


def _matching(
    db: Session, profil: Profil, offre: Offre, score: float = 75.0
) -> MatchingResultat:
    matching = MatchingResultat(
        id_profil=profil.id_profil,
        id_offre=offre.id_offre,
        score_matching=score,
    )
    db.add(matching)
    db.flush()
    return matching


def _refuser_contrainte(db: Session, objet: object) -> None:
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.add(objet)
            db.flush()


def test_email_duplique_refuse(db: Session) -> None:
    _utilisateur(db)
    formule = db.scalar(select(Formule.id_formule).where(Formule.nom == "GRATUITE"))
    _refuser_contrainte(
        db,
        Utilisateur(
            id_formule=formule,
            nom="Autre",
            prenom="Personne",
            email="personne@example.com",
            mot_de_passe_hache="hachage",
        ),
    )


def test_un_seul_profil_par_utilisateur(db: Session) -> None:
    user = _utilisateur(db)
    _profil(db, user)
    _refuser_contrainte(db, Profil(id_utilisateur=user.id_utilisateur))


def test_un_compteur_par_utilisateur_et_par_mois(db: Session) -> None:
    user = _utilisateur(db)
    db.add(UtilisationFormule(id_utilisateur=user.id_utilisateur, mois=1, annee=2026))
    db.flush()
    _refuser_contrainte(
        db,
        UtilisationFormule(id_utilisateur=user.id_utilisateur, mois=1, annee=2026),
    )


def test_reference_externe_unique_par_source(db: Session) -> None:
    _offre(db, "reference")
    _refuser_contrainte(db, _offre_objet("reference"))


def _offre_objet(reference: str) -> Offre:
    return Offre(
        source="source",
        reference_externe=reference,
        titre="Ingénieur Python",
        entreprise="Entreprise",
        url="https://example.test/offre",
    )


def test_un_matching_par_profil_et_offre(db: Session) -> None:
    profil = _profil(db, _utilisateur(db))
    offre = _offre(db)
    _matching(db, profil, offre)
    _refuser_contrainte(
        db,
        MatchingResultat(
            id_profil=profil.id_profil,
            id_offre=offre.id_offre,
            score_matching=80,
        ),
    )


def test_une_candidature_par_matching(db: Session) -> None:
    matching = _matching(db, _profil(db, _utilisateur(db)), _offre(db))
    db.add(Candidature(id_matching=matching.id_matching))
    db.flush()
    _refuser_contrainte(db, Candidature(id_matching=matching.id_matching))


@pytest.mark.parametrize("cas", ["score", "mois", "statut"])
def test_check_constraints_refusent_les_valeurs_invalides(db: Session, cas: str) -> None:
    user = _utilisateur(db)
    if cas == "score":
        matching = MatchingResultat(
            id_profil=_profil(db, user).id_profil,
            id_offre=_offre(db).id_offre,
            score_matching=101,
        )
        _refuser_contrainte(db, matching)
    elif cas == "mois":
        _refuser_contrainte(
            db,
            UtilisationFormule(id_utilisateur=user.id_utilisateur, mois=13, annee=2026),
        )
    else:
        matching = _matching(db, _profil(db, user), _offre(db))
        _refuser_contrainte(
            db, Candidature(id_matching=matching.id_matching, statut="INCONNU")
        )


def test_suppression_utilisateur_cascade_sur_toutes_les_donnees(db: Session) -> None:
    user = _utilisateur(db)
    profil = _profil(db, user)
    matching = _matching(db, profil, _offre(db))
    candidature = Candidature(id_matching=matching.id_matching)
    utilisation = UtilisationFormule(
        id_utilisateur=user.id_utilisateur, mois=1, annee=2026
    )
    db.add_all([candidature, utilisation])
    db.flush()
    ids = (
        profil.id_profil,
        matching.id_matching,
        candidature.id_candidature,
        utilisation.id_utilisation,
    )

    db.delete(user)
    db.flush()

    assert db.scalar(
        select(func.count()).select_from(Profil).where(Profil.id_profil == ids[0])
    ) == 0
    assert db.scalar(
        select(func.count())
        .select_from(MatchingResultat)
        .where(MatchingResultat.id_matching == ids[1])
    ) == 0
    assert db.scalar(
        select(func.count())
        .select_from(Candidature)
        .where(Candidature.id_candidature == ids[2])
    ) == 0
    assert db.scalar(
        select(func.count())
        .select_from(UtilisationFormule)
        .where(UtilisationFormule.id_utilisation == ids[3])
    ) == 0


def test_quotas_gratuits_bloquent_la_troisieme_lettre_et_onzieme_offre(
    db: Session,
) -> None:
    user = _utilisateur(db)
    incrementer_lettres(db, user)
    incrementer_lettres(db, user)
    with pytest.raises(HTTPException) as lettre_refusee:
        incrementer_lettres(db, user)
    assert lettre_refusee.value.status_code == 403

    for _ in range(10):
        incrementer_offres(db, user)
    with pytest.raises(HTTPException) as offre_refusee:
        incrementer_offres(db, user)
    assert offre_refusee.value.status_code == 403


def test_quota_premium_est_illimite(db: Session) -> None:
    user = _utilisateur(db, formule="PREMIUM")
    for _ in range(30):
        incrementer_lettres(db, user)
        incrementer_offres(db, user)


def test_auth_utilise_la_table_utilisateurs(db: Session) -> None:
    app = FastAPI()
    app.include_router(auth_router)
    app.dependency_overrides[get_db] = lambda: db

    with TestClient(app) as client:
        inscription = client.post(
            "/auth/register",
            json={
                "email": "auth@example.com",
                "password": "motdepasse123",
                "full_name": "Salma El Mansouri",
            },
        )
        assert inscription.status_code == 201
        utilisateur = inscription.json()
        assert utilisateur["id"].startswith("USR-")
        assert utilisateur["full_name"] == "Salma El Mansouri"
        assert db.scalar(
            select(Utilisateur).where(Utilisateur.email == "auth@example.com")
        )

        connexion = client.post(
            "/auth/login",
            data={"username": "auth@example.com", "password": "motdepasse123"},
        )
        assert connexion.status_code == 200
        token = connexion.json()["access_token"]

        profil = client.get(
            "/auth/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert profil.status_code == 200
        assert profil.json()["id"] == utilisateur["id"]


def test_routes_offres_et_matching_persistent_les_donnees(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = _utilisateur(db, "e3@example.com")
    profil = _profil(db, user)
    app = FastAPI()
    app.include_router(offres_router)
    app.include_router(matching_router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user

    def calcul_matching(
        profil_recu: Profil, offres: list[Offre]
    ) -> list[ResultatMatching]:
        assert profil_recu.id_profil == profil.id_profil
        return [
            ResultatMatching(
                offre_id=offres[0].id_offre,
                score=82,
                cosinus=0.63,
                explication="Compatibilité élevée.",
            )
        ]

    monkeypatch.setattr(matching_module, "calculer_matching", calcul_matching)

    with TestClient(app) as client:
        collecte = client.post(
            "/offres/collecte",
            json=[
                {
                    "source": "emploi.ma",
                    "reference_externe": "OFF-E3-001",
                    "url": "https://example.test/offre/001",
                    "titre": "Ingénieur Python",
                    "entreprise": "Entreprise Test",
                    "description": "Développement Python et API FastAPI.",
                    "competences_demandees": ["Python", "FastAPI"],
                    "date_collecte": "2026-11-25T20:08:22Z",
                }
            ],
        )
        assert collecte.status_code == 200
        assert collecte.json()["offres_enregistrees"] == 1

        matching = client.post("/matching/lancer")
        assert matching.status_code == 200
        assert matching.json()[0]["score"] == 82

    offre = db.scalar(
        select(Offre).where(Offre.reference_externe == "OFF-E3-001")
    )
    assert offre is not None
    assert offre.date_collecte == datetime(2026, 11, 25, 20, 8, 22)
    score = db.scalar(
        select(MatchingResultat).where(
            MatchingResultat.id_profil == profil.id_profil
        )
    )
    assert score is not None
    assert score.score_matching == 82


def test_collecte_est_dedoublonnee_et_scores_sont_persistes(db: Session) -> None:
    user = _utilisateur(db)
    profil = _profil(db, user)
    offre_collectee = {
        "id_offre": "OFF-001",
        "source": "emploi.ma",
        "titre_poste": "Ingénieur Python",
        "nom_entreprise": "Entreprise Test",
        "description_texte": "Développement Python et API FastAPI.",
        "competences_exigees": ["Python", "FastAPI"],
        "ville": "Casablanca",
        "url_source": "https://example.test/offre/001",
    }

    pipeline = enregistrer_collecte_et_matchings(
        db,
        profil,
        [offre_collectee, offre_collectee],
        [
            ResultatMatching(
                offre_id="OFF-001",
                score=82,
                cosinus=0.63,
                explication="Compatibilité élevée : 82/100.",
                competences_communes=["Python"],
                competences_manquantes=["FastAPI"],
            )
        ],
        creer_candidatures=True,
    )

    assert len(pipeline["offres"]) == 2
    assert len({offre.id_offre for offre in pipeline["offres"]}) == 1
    assert len(pipeline["matchings"]) == 1
    assert pipeline["matchings"][0].score_matching == 82
    assert pipeline["matchings"][0].details["competences_manquantes"] == ["FastAPI"]
    assert len(pipeline["candidatures"]) == 1


@pytest.mark.parametrize(
    ("statut", "notifications_attendues"),
    [("ACCEPTE", False), ("REFUS", True)],
)
def test_statut_candidature_met_a_jour_les_notifications(
    db: Session, statut: str, notifications_attendues: bool
) -> None:
    user = _utilisateur(db)
    profil = _profil(db, user)
    matching = _matching(db, profil, _offre(db))
    candidature = Candidature(id_matching=matching.id_matching)
    db.add(candidature)
    db.flush()

    mettre_a_jour_statut(db, candidature, statut)

    assert user.notifications_actives is notifications_attendues
