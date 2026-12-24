from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import journal
from app.database.init_db import init_db
from app.routers import abonnement, auth, candidatures, cv, documents, generation, matching, offres


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialise le schéma via Alembic et le seed au démarrage du serveur."""
    init_db()
    yield


app = FastAPI(title="Entretien Garanti API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(offres.router, prefix=API_PREFIX)
app.include_router(matching.router, prefix=API_PREFIX)
app.include_router(abonnement.router, prefix=API_PREFIX)
app.include_router(journal.router)
app.include_router(journal.router_v1, prefix=API_PREFIX)
app.include_router(candidatures.router, prefix=API_PREFIX)
app.include_router(documents.router, prefix=API_PREFIX)
app.include_router(cv.router, prefix=API_PREFIX)
app.include_router(generation.router, prefix=API_PREFIX)


@app.get("/health", tags=["Santé"])
def health():
    return {"status": "ok"}