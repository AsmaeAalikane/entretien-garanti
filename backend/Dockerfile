# Image Python
FROM python:3.12-slim

# Dossier de travail
WORKDIR /app

# Éviter les fichiers .pyc et activer les logs immédiats
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Installer les dépendances
COPY requirements.txt .

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir --retries 10 --timeout 60 -r requirements.txt

# Copier le code source
COPY . .

# Port FastAPI
EXPOSE 8000

# Démarrer le serveur
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]