from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String

from app.database.session import Base


class User(Base):
    """Version minimale pour l'authentification.
    À aligner avec le modèle final de E3 (table Utilisateur)."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255), nullable=True)
    hashed_password = Column(String(255), nullable=False)
    created_at = Column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )