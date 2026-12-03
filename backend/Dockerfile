# Image Python autonome
FROM python:3.11-slim

# Dossier de travail
WORKDIR /app

# Éviter les fichiers .pyc et activer les logs immédiats
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Dépendances système pour PostgreSQL (psycopg2) et navigateur Firefox/Camoufox
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libgtk-3-0 \
    libdbus-glib-1-2 \
    libasound2 \
    libxt6 \
    xvfb \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Installer les dépendances Python (PyTorch CPU + requirements) et pré-télécharger Camoufox
COPY requirements.txt .

RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --upgrade pip \
    && pip install --retries 10 --timeout 120 torch --index-url https://download.pytorch.org/whl/cpu

RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --retries 10 --timeout 120 -r requirements.txt \
    && python -m camoufox fetch

# Copier le code source
COPY . .

# Port FastAPI
EXPOSE 8000

# Démarrer le serveur
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]