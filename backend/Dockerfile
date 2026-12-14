# Image Python autonome
FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Dépendances système (PostgreSQL + Firefox/Camoufox)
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

# 1) PyTorch CPU (couche séparée, mise en cache)
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --upgrade pip \
    && pip install --retries 10 --timeout 120 torch --index-url https://download.pytorch.org/whl/cpu

# 2) Dépendances Python (ne dépend que de requirements.txt)
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --retries 10 --timeout 120 -r requirements.txt

# 3) Navigateur Camoufox (~1,3 Go) : couche séparée avec reprises
RUN for i in 1 2 3 4 5; do \
      python -m camoufox fetch && exit 0; \
      echo "Echec du téléchargement ($i/5), nouvelle tentative dans 15 s..."; \
      sleep 15; \
    done; exit 1

# 4) Code source (change souvent, donc en dernier)
COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]