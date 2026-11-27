FROM python:3.11-slim

WORKDIR /app

# Dépendances système pour PostgreSQL (psycopg2) et navigateur Firefox/Camoufox/Playwright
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

# Couche 1 : Installation des dépendances Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Couche 2 (cachée) : Pré-téléchargement du binaire Camoufox (~1.3 Go)
# Placée avant COPY . . afin que les modifications du code n'invalident pas cette couche.
RUN python -m camoufox fetch

# Couche 3 : Code source de l'application
COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
