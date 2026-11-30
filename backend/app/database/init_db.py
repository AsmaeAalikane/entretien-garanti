"""Création du schéma et initialisation idempotente des formules."""

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert

from app.database.base import Base
from app.database.connection import SessionLocal, engine
from app.models import Formule

# valeurs à valider avec l'encadrant
FORMULES_PAR_DEFAUT = (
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


def init_db() -> None:
    """Supprime l'ancienne table users et ses comptes.

    Initialise ensuite le schéma unifié.
    """
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS users"))
    Base.metadata.create_all(bind=engine)
    with SessionLocal.begin() as db:
        db.execute(
            insert(Formule)
            .values(FORMULES_PAR_DEFAUT)
            .on_conflict_do_nothing(index_elements=[Formule.nom])
        )
