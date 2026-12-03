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

# Installer les dépendances Python et pré-télécharger Camoufox (couche cachée)
COPY requirements.txt .
RUN pip install --no-cache-dir --retries 10 --timeout 60 -r requirements.txt \
    && python -m camoufox fetch

# Copier le code source
COPY . .

# Port FastAPI
EXPOSE 8000

# Démarrer le serveur
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
