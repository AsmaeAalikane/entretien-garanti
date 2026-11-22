"""Point d'entrée de l'API Entretien Garanti."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database.connection import engine
from app.database.init_db import init_db

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Attend PostgreSQL puis initialise les tables et les formules."""
    for tentative in range(1, 11):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            init_db()
            break
        except SQLAlchemyError:
            if tentative == 10:
                logger.exception("Impossible d'initialiser la base après 10 tentatives.")
                raise
            logger.warning(
                "Base de données indisponible (tentative %s/10), nouvel essai dans 2 s.",
                tentative,
            )
            await asyncio.sleep(2)
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/")
def root():
    return {"message": "API entretien-garanti OK"}


@app.get("/health/db")
def health_db():
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1"))
        return {"db": "ok", "result": result.scalar()}