"""Configuration unique de la connexion PostgreSQL et des sessions SQLAlchemy."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.database.base import Base  # noqa: F401

DATABASE_URL: str = settings.DATABASE_URL

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Fournit une session SQLAlchemy à une requête puis la ferme."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
