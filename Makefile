.PHONY: help install install-dev clean test lint format run-backend run-frontend run-all docker-build docker-up docker-down

# Variables
PYTHON := python3
PIP := pip3
VENV := .venv
SRC := src/sentinelle
PYTHONPATH := src
export PYTHONPATH

help:
	@echo "🏛️ Sentinelle Archivistique - Available Commands"
	@echo "==============================================="
	@echo ""
	@echo "Setup:"
	@echo "  make install          - Install production dependencies"
	@echo "  make install-dev      - Install development dependencies"
	@echo ""
	@echo "Running:"
	@echo "  make run-backend      - Run CLI backend"
	@echo "  make run-frontend     - Run Streamlit frontend"
	@echo "  make run-all          - Run both backend and frontend"
	@echo ""
	@echo "Development:"
	@echo "  make test             - Run tests"
	@echo "  make lint             - Run linting"
	@echo "  make format           - Format code"
	@echo "  make clean            - Clean generated files"
	@echo ""
	@echo "Docker:"
	@echo "  make docker-build     - Build Docker images"
	@echo "  make docker-up        - Start Docker containers"
	@echo "  make docker-down      - Stop Docker containers"
	@echo "  make docker-logs      - View Docker logs"
	@echo ""

# Setup targets
install:
	@echo "📦 Installing dependencies..."
	pip install -r requirements-app.txt
	@echo "✅ Dependencies installed"

install-dev:
	@echo "📦 Installing development dependencies..."
	pip install -r requirements-dev.txt
	@echo "✅ Development dependencies installed"

# Cleanup
clean:
	@echo "🧹 Cleaning up..."
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .mypy_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .coverage -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type f -name ".DS_Store" -delete
	@echo "✅ Cleanup complete"

# Testing
test:
	@echo "🧪 Running tests..."
	pytest tests/ -v --cov=$(SRC) --cov-report=html
	@echo "✅ Tests complete (coverage report in htmlcov/)"

test-fast:
	@echo "⚡ Running quick tests..."
	pytest tests/ -q

test-watch:
	@echo "👀 Watching for changes..."
	pytest-watch tests/ -- -v

# Code quality
lint:
	@echo "🔍 Linting..."
	ruff check $(SRC) tests/
	mypy $(SRC)
	@echo "✅ Linting complete"

format:
	@echo "📝 Formatting code..."
	black $(SRC) tests/
	ruff check --fix $(SRC) tests/
	@echo "✅ Formatting complete"

# Running
run-backend:
	@echo "🚀 Starting backend..."
	python -m sentinelle.main run

run-frontend:
	@echo "🎨 Starting frontend..."
	streamlit run src/sentinelle/app.py

run-all:
	@echo "🚀 Starting all services..."
	@echo "Backend: python -m sentinelle.main run"
	@echo "Frontend: streamlit run src/sentinelle/app.py"
	@echo "Run in separate terminals!"

# Docker
docker-build:
	@echo "🐳 Building Docker images..."
	docker-compose build
	@echo "✅ Docker images built"

docker-up:
	@echo "🚀 Starting Docker containers..."
	docker-compose up -d
	@echo "✅ Containers running"
	@echo "Frontend: http://localhost:8501"
	@echo "Backend: http://localhost:8000"

docker-down:
	@echo "🛑 Stopping Docker containers..."
	docker-compose down
	@echo "✅ Containers stopped"

docker-logs:
	docker-compose logs -f

docker-clean:
	@echo "🧹 Cleaning Docker..."
	docker-compose down -v
	docker system prune -f
	@echo "✅ Docker cleaned"

# Download models
download-models:
	@echo "⬇️ Downloading MLX models..."
	python -m sentinelle.main download-models --model all
	@echo "✅ Models downloaded"

# Environment setup
setup-env:
	@echo "🔧 Setting up environment..."
	test -f .env || cp .env.example .env
	mkdir -p data/models data/raw data/processed data/checkpoints data/human_feedback
	mkdir -p outputs/graphs outputs/entities outputs/reconciliations outputs/transcriptions outputs/reports
	mkdir -p logs
	@echo "✅ Environment setup complete"
	@echo "⚠️  Please copy .env.example to .env and update settings"

# Install pre-commit hooks (optional)
install-hooks:
	@echo "🪝 Installing pre-commit hooks..."
	pre-commit install
	@echo "✅ Pre-commit hooks installed"

# Development workflow
dev: clean install-dev setup-env format lint test
	@echo "✅ Development environment ready"

# CI/CD
ci: clean install-dev lint test
	@echo "✅ CI checks passed"

# Version info
version:
	@echo "Sentinelle Archivistique v0.1.0"
	@python --version
	@echo ""
	@echo "Key dependencies:"
	@pip list | grep -E "langgraph|streamlit|pydantic|mlx"
