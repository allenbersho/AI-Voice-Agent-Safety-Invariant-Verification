FROM python:3.11.9-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OLLAMA_URL=http://host.docker.internal:11434

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home --shell /bin/bash appuser

COPY POLICY.md ./
COPY src/ ./src/
COPY data/ ./data/
RUN mkdir -p /app/reports /app/data/inbox /app/data/processed /app/data/rejected \
    && chown -R appuser:appuser /app

USER appuser

CMD ["python", "-m", "src.auditor.cli", "run"]
