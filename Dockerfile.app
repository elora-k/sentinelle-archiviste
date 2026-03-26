# Sentinelle Archivistique — All-in-one application
# Streamlit + spaCy NER + Scraping + Knowledge Graph + Reports

FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH="/app/src:$PYTHONPATH"

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl git build-essential ca-certificates \
    && update-ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements-app.txt .
RUN pip install --upgrade pip setuptools wheel && \
    pip install -r requirements-app.txt

# Download spaCy French model (small = fast, works in Docker)
RUN python -m spacy download fr_core_news_sm

# Copy application code
COPY . .

# Create necessary directories
RUN mkdir -p data/models data/raw data/processed data/checkpoints data/human_feedback \
    outputs/graphs outputs/entities outputs/reconciliations outputs/transcriptions outputs/reports \
    logs

# Create non-root user
RUN useradd -m -u 1000 sentinelle && chown -R sentinelle:sentinelle /app
USER sentinelle

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8501/_stcore/health || exit 1

ENTRYPOINT ["streamlit", "run", "src/sentinelle/frontend.py", \
    "--server.port=8501", \
    "--server.headless=true", \
    "--server.address=0.0.0.0", \
    "--browser.gatherUsageStats=false"]
