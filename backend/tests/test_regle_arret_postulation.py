"""Tests d'intégration PostgreSQL de la règle d'arrêt des postulations."""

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
from app.models import (
    Candidature,
    Formule,
    JournalActivite,
    MatchingResultat,
    Offre,
    Profil,
    Utilisateur,
)
from app.routers.candidatures import router as candidatures_router
from app.schemas.matching import ResultatMatching
from app.services.application_manager import (
    MESSAGE_BLOCAGE_ARRET,
    PostulationBloqueeError,
    creer_candidature,
    mettre_a_jour_statut,
    verifier_eligibilite_postulation,
)
from app.services.matching_persistence import (
    enregistrer_collecte_et_matchings,
    sauvegarder_candidatures,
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


def _utilisateur(db: Session, email: str = "candidat@example.com") -> Utilisateur:
    formule = db.scalar(select(Formule).where(Formule.nom == "GRATUITE"))
    user = Utilisateur(
        id_formule=formule.id_formule,
        nom="El Amrani",
        prenom="Sara",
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
        source="Rekrute",
        reference_externe=f"REF-{suffixe}",
        titre=f"Data Engineer {suffixe}",
        entreprise="Entreprise Maroc",
        url=f"https://example.test/offres/{suffixe}",
    )
    db.add(offre)
    db.flush()
    return offre


def _matching(
    db: Session, profil: Profil, offre: Offre, score: float = 85.0
) -> MatchingResultat:
    matching = MatchingResultat(
        id_profil=profil.id_profil,
        id_offre=offre.id_offre,
        score_matching=score,
    )
    db.add(matching)
    db.flush()
    return matching


def _app_candidatures(db: Session, user: Utilisateur | None = None) -> FastAPI:
    app = FastAPI()
    app.include_router(candidatures_router)
    app.dependency_overrides[get_db] = lambda: db
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    return app


def test_utilisateur_sans_entretien_peut_postuler_normalement(db: Session) -> None:
    user = _utilisateur(db, "normal@example.com")
    profil = _profil(db, user)
    offre_1 = _offre(db, "normal-1")
    offre_2 = _offre(db, "normal-2")
    matching_1 = _matching(db, profil, offre_1)
    matching_2 = _matching(db, profil, offre_2)

    # Création via le service
    cand_1 = creer_candidature(
        db,
        user,
        id_matching=matching_1.id_matching,
        lettre_motivation="Lettre 1",
    )
    assert cand_1.statut == "POSTULEE"

    # Création via l'endpoint API tant qu'aucun entretien n'est obtenu
    with TestClient(_app_candidatures(db, user)) as client:
        reponse = client.post(
            "/candidatures",
            json={
                "id_offre": offre_2.id_offre,
                "lettre_motivation": "Lettre 2",
            },
        )
    assert reponse.status_code == 201
    donnees = reponse.json()
    assert donnees["id_matching"] == matching_2.id_matching
    assert donnees["statut"] == "POSTULEE"

    # Aucun blocage journalisé
    blocages = db.scalar(
        select(func.count())
        .select_from(JournalActivite)
        .where(
            JournalActivite.utilisateur_id == user.id_utilisateur,
            JournalActivite.type_action == "POSTULATION_BLOQUEE",
        )
    )
    assert blocages == 0


def test_regle_arret_bloque_service_et_api_des_entretien_obtenu_et_journalise(
    db: Session,
) -> None:
    user = _utilisateur(db, "arret@example.com")
    profil = _profil(db, user)
    offre_1 = _offre(db, "arret-1")
    offre_2 = _offre(db, "arret-2")
    offre_3 = _offre(db, "arret-3")
    m1 = _matching(db, profil, offre_1)
    m2 = _matching(db, profil, offre_2)
    m3 = _matching(db, profil, offre_3)

    # 1. L'utilisateur postule à l'offre 1
    cand_1 = creer_candidature(db, user, id_matching=m1.id_matching)
    assert cand_1.statut == "POSTULEE"

    # 2. Passage au statut « entretien obtenu » via l'endpoint PATCH (alias ENTRETIEN_OBTENU -> ENTRETIEN)
    with TestClient(_app_candidatures(db, user)) as client:
        maj = client.patch(
            f"/candidatures/{cand_1.id_candidature}/statut",
            json={"statut": "ENTRETIEN_OBTENU"},
        )
        assert maj.status_code == 200
        assert maj.json()["statut"] == "ENTRETIEN"

        # 3a. Tentative via l'endpoint API POST /candidatures -> bloquée en 409
        tentative_api = client.post(
            "/candidatures",
            json={"id_matching": m2.id_matching},
        )
    assert tentative_api.status_code == 409
    assert tentative_api.json()["detail"] == MESSAGE_BLOCAGE_ARRET

    # 3b. Tentative via le service creer_candidature -> bloquée
    with pytest.raises(PostulationBloqueeError) as exc_service:
        creer_candidature(db, user, id_matching=m2.id_matching)
    assert exc_service.value.status_code == 409
    assert exc_service.value.detail == MESSAGE_BLOCAGE_ARRET

    # 3c. Tentative via le pipeline automatisé sauvegarder_candidatures -> bloquée
    with pytest.raises(PostulationBloqueeError):
        sauvegarder_candidatures(db, [m3])

    # 3d. Tentative via enregistrer_collecte_et_matchings(creer_candidatures=True) -> bloquée
    with pytest.raises(PostulationBloqueeError):
        enregistrer_collecte_et_matchings(
            db,
            profil,
            [
                {
                    "id_offre": "OFF-AUTO-1",
                    "source": "Rekrute",
                    "titre_poste": "ML Engineer",
                    "nom_entreprise": "IA Corp",
                    "description_texte": "Python et PyTorch.",
                    "competences_exigees": ["Python"],
                    "url_source": "https://example.test/offres/auto-1",
                }
            ],
            [ResultatMatching(offre_id="OFF-AUTO-1", score=90, explication="Très bon match.")],
            creer_candidatures=True,
        )

    # Aucune nouvelle candidature n'a été créée après la première
    total_candidatures = db.scalar(
        select(func.count())
        .select_from(Candidature)
        .join(MatchingResultat, MatchingResultat.id_matching == Candidature.id_matching)
        .where(MatchingResultat.id_profil == profil.id_profil)
    )
    assert total_candidatures == 1

    # Vérification de la traçabilité dans journal_activite
    logs_blocage = list(
        db.scalars(
            select(JournalActivite)
            .where(
                JournalActivite.utilisateur_id == user.id_utilisateur,
                JournalActivite.agent_module == "regle_arret_postulation",
                JournalActivite.type_action == "POSTULATION_BLOQUEE",
            )
            .order_by(JournalActivite.id.asc())
        ).all()
    )
    assert len(logs_blocage) == 4
    for log in logs_blocage:
        assert log.statut == "AVERTISSEMENT"
        assert log.description == MESSAGE_BLOCAGE_ARRET
        assert log.metadonnees is not None
        assert log.metadonnees["id_candidature_entretien"] == cand_1.id_candidature
        assert log.metadonnees["statut_declencheur"] == "ENTRETIEN"


def test_regle_arret_isolee_par_utilisateur(db: Session) -> None:
    user_a = _utilisateur(db, "bloque@example.com")
    profil_a = _profil(db, user_a)
    m_a = _matching(db, profil_a, _offre(db, "iso-a"))
    cand_a = creer_candidature(db, user_a, id_matching=m_a.id_matching)
    mettre_a_jour_statut(db, cand_a, "ENTRETIEN")

    # L'utilisateur A est bloqué
    with pytest.raises(PostulationBloqueeError):
        verifier_eligibilite_postulation(db, user_a.id_utilisateur)

    # L'utilisateur B reste libre de postuler
    user_b = _utilisateur(db, "libre@example.com")
    profil_b = _profil(db, user_b)
    m_b = _matching(db, profil_b, _offre(db, "iso-b"))
    cand_b = creer_candidature(db, user_b, id_matching=m_b.id_matching)
    assert cand_b.statut == "POSTULEE"


def test_application_principale_expose_routes_candidatures() -> None:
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
    user = _utilisateur(session, "main_cand@example.com")
    profil = _profil(session, user)
    m1 = _matching(session, profil, _offre(session, "main-1"))
    m2 = _matching(session, profil, _offre(session, "main-2"))

    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        with TestClient(app) as client:
            c1 = client.post("/api/v1/candidatures", json={"id_matching": m1.id_matching})
            assert c1.status_code == 201
            id_c1 = c1.json()["id_candidature"]

            maj = client.patch(
                f"/api/v1/candidatures/{id_c1}/statut",
                json={"statut": "ENTRETIEN"},
            )
            assert maj.status_code == 200

            c2 = client.post("/api/v1/candidatures", json={"id_matching": m2.id_matching})
            assert c2.status_code == 409
            assert c2.json()["detail"] == MESSAGE_BLOCAGE_ARRET

            journal_resp = client.get(
                "/api/journal",
                params={"agent_module": "regle_arret_postulation"},
            )
            assert journal_resp.status_code == 200
            assert journal_resp.json()["total"] == 1
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        session.close()
        transaction.rollback()
        connection.close()
