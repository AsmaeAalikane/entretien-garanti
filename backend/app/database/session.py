"""Alias de compatibilité pour les anciens imports de session."""

from app.database.base import Base
from app.database.connection import SessionLocal, engine, get_db

__all__ = ["Base", "SessionLocal", "engine", "get_db"]
