FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
EXPOSE 8000 8080

# Attend Drupal (jusqu'à 15 min au premier démarrage), indexe les contenus, puis lance l'API.
# Si l'indexation échoue (serveur de modèles absent), l'API démarre quand même.
CMD ["sh", "-c", "python -m app.index --wait 900 || echo 'Indexation reportée (Drupal ou serveur de modèles injoignable) : elle sera relancée à la première question.'; exec uvicorn app.api:app --host 0.0.0.0 --port 8000"]
