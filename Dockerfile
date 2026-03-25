# Multi-stage Dockerfile for Sentinelle Archivistique
# Optimized for Apple Silicon (ARM64) and amd64

FROM python:3.11-slim as builder

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy requirements
COPY requirements.txt .

# Install Python dependencies
RUN pip install --upgrade pip setuptools wheel && \
    pip install -r requirements.txt

# Production stage
FROM python:3.11-slim

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app/src:$PYTHONPATH"

# Install runtime dependencies only
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv

# Set working directory
WORKDIR /app

# Copy application code
COPY . .

# Create necessary directories
RUN mkdir -p \
    data/models \
    data/raw \
    data/processed \
    data/checkpoints \
    data/human_feedback \
    outputs/graphs \
    outputs/entities \
    outputs/reconciliations \
    outputs/transcriptions \
    logs

# Create non-root user for security
RUN useradd -m -u 1000 sentinelle && \
    chown -R sentinelle:sentinelle /app

USER sentinelle

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import sys; sys.exit(0)" || exit 1

# Default command: Run CLI
ENTRYPOINT ["python", "-m", "sentinelle.main"]
CMD ["--help"]

# Expose ports
EXPOSE 8501 8000

# Labels
LABEL maintainer="Sentinelle Archivistique Contributors"
LABEL description="Multi-agent system for archival veille on Apple Silicon"
LABEL version="0.1.0"
