"""Tests d'intégration PostgreSQL des endpoints de matching."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.base import Base
from app.database.connection import engine
from app.database.session import get_db
from app.models import Candidature, Formule, MatchingResultat, Offre, Profil, Utilisateur
from app.routers import matching as matching_module
from app.routers.matching import router as matching_router
from app.schemas.matching import ResultatMatching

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
    db: Session,
    email: str = "personne@example.com",
    formule: str = "GRATUITE",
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


def _offre(db: Session, suffixe: str) -> Offre:
    offre = Offre(
        source="source",
        reference_externe=suffixe,
        titre=f"Offre {suffixe}",
        entreprise="Entreprise",
        ville="Casablanca",
        type_contrat="CDI",
        mode_travail="hybride",
        url=f"https://example.test/offres/{suffixe}",
    )
    db.add(offre)
    db.flush()
    return offre


def _matching(
    db: Session, profil: Profil, offre: Offre, score: float
) -> MatchingResultat:
    matching = MatchingResultat(
        id_profil=profil.id_profil,
        id_offre=offre.id_offre,
        score_matching=score,
        explication_score=f"Compatibilité : {score}.",
        details={"cosinus": 0.75, "competences_communes": ["Python"]},
    )
    db.add(matching)
    db.flush()
    return matching


def _app_test(db: Session, user: Utilisateur | None = None) -> FastAPI:
    app = FastAPI()
    app.include_router(matching_router)
    app.dependency_overrides[get_db] = lambda: db
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    return app


def _ajouter_recommandations(
    db: Session, profil: Profil, nombre: int
) -> list[MatchingResultat]:
    return [
        _matching(db, profil, _offre(db, f"offre-{index:02}"), 100 - index)
        for index in range(nombre)
    ]


def test_recommandations_sans_jeton_refuse(db: Session) -> None:
    with TestClient(_app_test(db)) as client:
        reponse = client.get("/matching/recommandations")

    assert reponse.status_code == 401


def test_application_complete_expose_recommandations_sous_prefixe_api(db: Session) -> None:
    from app.main import app

    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as client:
            reponse = client.get("/api/v1/matching/recommandations")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert reponse.status_code == 401


def test_recommandations_sans_profil_retourne_404(db: Session) -> None:
    user = _utilisateur(db)
    with TestClient(_app_test(db, user)) as client:
        reponse = client.get("/matching/recommandations")

    assert reponse.status_code == 404
    assert reponse.json()["detail"] == (
        "Aucun profil CV n'est enregistré pour cet utilisateur."
    )


def test_recommandations_sans_matching_retourne_liste_vide(db: Session) -> None:
    user = _utilisateur(db)
    _profil(db, user)
    with TestClient(_app_test(db, user)) as client:
        reponse = client.get("/matching/recommandations")

    assert reponse.status_code == 200
    assert reponse.json()["total"] == 0
    assert reponse.json()["items"] == []
    assert "POST /api/v1/matching/lancer" in reponse.json()["message"]


def test_lancer_persiste_et_recommandations_filtrent_et_trient(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = _utilisateur(db)
    profil = _profil(db, user)
    offres = [_offre(db, f"score-{score}") for score in (49, 82, 50)]

    def calcul_matching(
        profil_recu: Profil, offres_recues: list[Offre]
    ) -> list[ResultatMatching]:
        assert profil_recu.id_profil == profil.id_profil
        return [
            ResultatMatching(offre_id=offre.id_offre, score=score, explication="Test.")
            for offre, score in zip(offres_recues, (49, 82, 50))
        ]

    monkeypatch.setattr(matching_module, "calculer_matching", calcul_matching)
    with TestClient(_app_test(db, user)) as client:
        lancement = client.post("/matching/lancer")
        reponse = client.get("/matching/recommandations")

    assert lancement.status_code == 200
    assert isinstance(lancement.json(), list)
    assert reponse.status_code == 200
    scores = [item["score_matching"] for item in reponse.json()["items"]]
    assert scores == [82, 50]
    assert all(score >= 50 for score in scores)
    assert len(offres) == 3


def test_relancer_met_a_jour_sans_doublon(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    user = _utilisateur(db)
    profil = _profil(db, user)
    offre = _offre(db, "relance")
    scores = iter((61, 93))

    def calcul_matching(
        profil_recu: Profil, offres_recues: list[Offre]
    ) -> list[ResultatMatching]:
        return [
            ResultatMatching(
                offre_id=offre.id_offre,
                score=next(scores),
                explication="Score actualisé.",
            )
        ]

    monkeypatch.setattr(matching_module, "calculer_matching", calcul_matching)
    with TestClient(_app_test(db, user)) as client:
        premiere_reponse = client.post("/matching/lancer")
        seconde_reponse = client.post("/matching/lancer")

    assert premiere_reponse.status_code == 200
    assert seconde_reponse.status_code == 200
    assert db.scalar(
        select(func.count()).select_from(MatchingResultat).where(
            MatchingResultat.id_profil == profil.id_profil,
            MatchingResultat.id_offre == offre.id_offre,
        )
    ) == 1
    matching = db.scalar(
        select(MatchingResultat).where(
            MatchingResultat.id_profil == profil.id_profil,
            MatchingResultat.id_offre == offre.id_offre,
        )
    )
    assert matching.score_matching == 93


def test_un_utilisateur_ne_voit_pas_les_matchings_d_un_autre(db: Session) -> None:
    user_a = _utilisateur(db, "a@example.com")
    profil_a = _profil(db, user_a)
    user_b = _utilisateur(db, "b@example.com")
    profil_b = _profil(db, user_b)
    offre_a = _offre(db, "isolation-a")
    offre_b = _offre(db, "isolation-b")
    _matching(db, profil_a, offre_a, 85)
    _matching(db, profil_b, offre_b, 95)

    with TestClient(_app_test(db, user_a)) as client:
        reponse = client.get("/matching/recommandations")

    assert reponse.status_code == 200
    assert [item["id_offre"] for item in reponse.json()["items"]] == [
        offre_a.id_offre
    ]


def test_formule_gratuite_plafonne_aux_dix_meilleures_offres(db: Session) -> None:
    user = _utilisateur(db)
    profil = _profil(db, user)
    _ajouter_recommandations(db, profil, 12)

    with TestClient(_app_test(db, user)) as client:
        reponse = client.get("/matching/recommandations?limit=100")

    assert reponse.status_code == 200
    contenu = reponse.json()
    scores = [item["score_matching"] for item in contenu["items"]]
    assert contenu["total"] == 10
    assert len(scores) == 10
    assert scores == sorted(scores, reverse=True)
    assert scores == [100 - index for index in range(10)]


def test_formule_premium_renvoie_toutes_les_offres(db: Session) -> None:
    user = _utilisateur(db, formule="PREMIUM")
    profil = _profil(db, user)
    _ajouter_recommandations(db, profil, 12)

    with TestClient(_app_test(db, user)) as client:
        reponse = client.get("/matching/recommandations?limit=100")

    assert reponse.status_code == 200
    contenu = reponse.json()
    scores = [item["score_matching"] for item in contenu["items"]]
    assert contenu["total"] == 12
    assert len(scores) == 12
    assert scores == sorted(scores, reverse=True)


def test_recommandation_indique_si_le_candidat_a_postule(db: Session) -> None:
    user = _utilisateur(db)
    profil = _profil(db, user)
    matching = _matching(db, profil, _offre(db, "candidature"), 80)
    db.add(Candidature(id_matching=matching.id_matching))
    db.flush()

    with TestClient(_app_test(db, user)) as client:
        reponse = client.get("/matching/recommandations")

    assert reponse.status_code == 200
    assert reponse.json()["items"][0]["deja_candidat"] is True


def test_relancer_ne_supprime_pas_une_candidature_existante(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = _utilisateur(db)
    profil = _profil(db, user)
    offre = _offre(db, "candidature-relance")
    matching = _matching(db, profil, offre, 72)
    candidature = Candidature(id_matching=matching.id_matching)
    db.add(candidature)
    db.flush()

    def calcul_matching(
        profil_recu: Profil, offres_recues: list[Offre]
    ) -> list[ResultatMatching]:
        return [
            ResultatMatching(
                offre_id=offre.id_offre,
                score=88,
                explication="Score actualisé.",
            )
        ]

    monkeypatch.setattr(matching_module, "calculer_matching", calcul_matching)
    with TestClient(_app_test(db, user)) as client:
        reponse_lancement = client.post("/matching/lancer")
        reponse_recommandations = client.get("/matching/recommandations")

    assert reponse_lancement.status_code == 200
    assert reponse_recommandations.status_code == 200
    assert db.get(Candidature, candidature.id_candidature) is not None
    assert reponse_recommandations.json()["items"][0]["deja_candidat"] is True
