from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database.session import Base, engine
from app.models import user  # noqa: F401  (enregistre le modèle avant create_all)
from app.routers import auth

# Provisoire : création des tables au démarrage.
# Sera remplacé par les migrations Alembic (travail de E3).
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Entretien Garanti API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
app.include_router(auth.router, prefix=API_PREFIX)


@app.get("/health", tags=["Santé"])
def health():
    return {"status": "ok"}