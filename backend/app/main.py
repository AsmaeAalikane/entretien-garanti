from fastapi import FastAPI
from sqlalchemy import text
from app.database.session import engine

app = FastAPI()


@app.get("/")
def root():
    return {"message": "API entretien-garanti OK"}


@app.get("/health/db")
def health_db():
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1"))
        return {"db": "ok", "result": result.scalar()}