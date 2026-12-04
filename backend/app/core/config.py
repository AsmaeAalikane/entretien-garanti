from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    # Score minimal requis pour afficher une recommandation.
    SEUIL_MATCHING: int = 50
    # Vérification robots.txt & Cache API du collecteur d'offres.
    ROBOTS_CHECK_ENABLED: bool = True
    ROBOTS_CACHE_TTL_S: float = 86400.0
    API_CACHE_ENABLED: bool = True
    API_CACHE_TTL_S: float = 3600.0
    API_CACHE_MAX_SIZE: int = 1000

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
