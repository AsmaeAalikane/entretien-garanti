"""Alias de compatibilité réexportant la connexion unique depuis ``session.py``."""

from app.database.session import DATABASE_URL, SessionLocal, engine, get_db

__all__ = ["DATABASE_URL", "SessionLocal", "engine", "get_db"]
