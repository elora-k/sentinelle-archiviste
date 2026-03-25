# 🔧 Sentinelle Archivistique - Setup & Installation

Complete guide for setting up Sentinelle Archivistique on your machine or in Docker.

## 📋 Requirements

### System Requirements
- **OS**: macOS (Apple Silicon recommended) or Linux (Ubuntu 20.04+)
- **Python**: 3.11 or higher
- **RAM**: Minimum 24GB (for MLX models)
- **Disk**: 50GB+ (for models and data)

### Software Requirements
- Python 3.11+
- pip or Poetry
- Git
- Docker (optional, for containerization)

## 🚀 Quick Start

### 1. Clone Repository
```bash
git clone https://github.com/yourusername/sentinelle-archiviste.git
cd sentinelle-archiviste
```

### 2. Create Virtual Environment
```bash
# Using venv
python3.11 -m venv .venv
source .venv/bin/activate

# Or using pyenv (macOS)
pyenv install 3.11.0
pyenv local 3.11.0
```

### 3. Install Dependencies

#### Option A: pip + requirements.txt
```bash
pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
```

#### Option B: Poetry (Recommended)
```bash
# Install Poetry
curl -sSL https://install.python-poetry.org | python3 -

# Install dependencies
poetry install
poetry shell
```

#### Option C: Make (with Makefile)
```bash
make install
make setup-env
```

### 4. Download Models
```bash
# Using CLI
sentinelle download-models --model mistral

# Using script
python scripts/download_models.py

# Or download manually
mlx_community/mistral-7b-instruct-v0.3-q4_k_m
```

### 5. Run Frontend
```bash
# Option 1: Direct Streamlit
streamlit run src/sentinelle/frontend.py

# Option 2: Using script
python scripts/run_frontend.py

# Option 3: Bash script
bash run_frontend.sh

# Option 4: Make
make run-frontend
```

Frontend opens at: **http://localhost:8501**

---

## 📦 Installation Methods

### Method 1: pip + Virtual Environment

```bash
# Create venv
python3.11 -m venv sentinelle-env
source sentinelle-env/bin/activate

# Install dependencies
pip install -r requirements.txt

# Setup
mkdir -p data/{models,raw,processed,checkpoints}
mkdir -p outputs/{graphs,entities,reconciliations,transcriptions}
mkdir -p logs

# Copy and configure .env
cp .env.example .env
# Edit .env with your settings
```

**Pros**: Simple, minimal dependencies
**Cons**: Manual management

### Method 2: Poetry (Recommended)

```bash
# Install Poetry
curl -sSL https://install.python-poetry.org | python3 -

# Verify installation
poetry --version

# Install dependencies
poetry install

# Activate virtual environment
poetry shell

# Or run commands with poetry
poetry run sentinelle run
```

**Pros**: Lock file for reproducible installs, easy dependency management
**Cons**: Requires Poetry installation

### Method 3: Make Commands

```bash
# Setup everything at once
make dev

# Or step by step
make install
make install-dev
make setup-env
make format
make lint
```

**Pros**: One-command setup, includes development tools
**Cons**: Requires Make (usually pre-installed on macOS/Linux)

### Method 4: Docker (Recommended for Production)

```bash
# Build images
docker-compose build

# Start containers
docker-compose up -d

# View logs
docker-compose logs -f

# Stop containers
docker-compose down
```

Services:
- **Frontend**: http://localhost:8501
- **Backend**: http://localhost:8000

**Pros**: Isolated environment, easy deployment
**Cons**: Requires Docker Desktop

---

## 🔐 Environment Configuration

### 1. Copy .env file
```bash
cp .env.example .env
```

### 2. Configure Variables

#### Critical Settings
```env
# Python
PYTHONUNBUFFERED=1

# MLX Model
MLX_MODEL_PATH=data/models/mistral-7b-instruct-v0.3-q4_k_m
MLX_MAX_TOKENS=2048
MLX_TEMPERATURE=0.7

# Confidence Thresholds
HTR_CONFIDENCE_THRESHOLD=0.75
NER_CONFIDENCE_THRESHOLD=0.7
```

#### Optional Settings
```env
# Logging
LOG_LEVEL=INFO
LOG_FILE=logs/sentinelle.log

# Archive APIs
GALLICA_ENABLED=true
FRANCEARCHIVES_ENABLED=false

# Frontend
STREAMLIT_SERVER_PORT=8501
```

### 3. Load Environment (Optional)
```bash
# Bash/Zsh
export $(cat .env | grep -v '^#' | xargs)

# Or install python-dotenv
pip install python-dotenv
```

---

## 📂 Directory Structure

After setup:
```
sentinelle-archiviste/
├── data/
│   ├── models/              # MLX models (auto-downloaded)
│   ├── raw/                 # Scraped HTML
│   ├── processed/           # Processed JSON
│   ├── checkpoints/         # Workflow state (SQLite)
│   └── human_feedback/      # Corrections (JSONL)
├── outputs/
│   ├── graphs/              # Knowledge graphs (HTML)
│   ├── entities/            # NER results (JSON)
│   ├── reconciliations/     # Archive matches (JSON)
│   └── transcriptions/      # HTR results (TXT)
├── logs/                    # Application logs
├── src/
│   └── sentinelle/          # Python package
├── tests/                   # Unit & integration tests
├── config/
│   ├── agents.yaml          # Agent configuration
│   ├── models.yaml          # Model paths
│   └── prompts.yaml         # LLM prompts
└── .env                     # Environment variables
```

---

## 🧪 Verification

### 1. Verify Installation
```bash
# Check Python version
python --version  # Should be 3.11+

# Check key packages
python -c "import langgraph, streamlit, pydantic; print('✅ Core packages OK')"

# Check MLX
python -c "from mlx_lm import models; print('✅ MLX OK')"
```

### 2. Quick Test
```bash
# Test CLI
sentinelle --help

# Test frontend
streamlit run src/sentinelle/frontend.py --logger.level=debug

# Test imports
python -c "from sentinelle.core.graph import create_workflow; print('✅ Imports OK')"
```

### 3. Run Tests
```bash
make test
# or
pytest tests/ -v
```

---

## 🐛 Troubleshooting

### Python Version Issues
```bash
# Check version
python --version

# If wrong version, use explicit path
python3.11 -m venv .venv
/usr/local/opt/python@3.11/bin/python3.11 -m venv .venv
```

### Port Already in Use
```bash
# Find process using port 8501
lsof -i :8501

# Kill it
kill -9 <PID>

# Or use different port
streamlit run src/sentinelle/frontend.py --server.port 8502
```

### Missing Dependencies
```bash
# Reinstall everything
pip install --force-reinstall -r requirements.txt

# Or with Poetry
poetry lock --no-update
poetry install --no-root --no-directory
```

### Model Download Issues
```bash
# Manual download
mkdir -p data/models/mistral-7b-instruct-v0.3-q4_k_m
# Download from HuggingFace manually

# Check available space
df -h

# See detailed error
python -m sentinelle.main download-models --model mistral 2>&1 | head -50
```

### Streamlit Issues
```bash
# Clear cache
streamlit cache clear

# Reset server config
rm -rf ~/.streamlit/

# Run with debug
streamlit run src/sentinelle/frontend.py --logger.level=debug
```

---

## 🔍 Verification Checklist

- [ ] Python 3.11+ installed
- [ ] Virtual environment created and activated
- [ ] Dependencies installed (pip list shows langgraph, streamlit, mlx)
- [ ] .env file configured
- [ ] data/ directories created
- [ ] MLX models downloaded
- [ ] Frontend launches (http://localhost:8501)
- [ ] CLI works (sentinelle --help)
- [ ] Tests pass (pytest)

---

## 📚 Next Steps

1. **Configure Models**
   - Edit `config/models.yaml`
   - Download additional models if needed

2. **Start Frontend**
   ```bash
   make run-frontend
   ```

3. **Run Workflow**
   - Use CLI: `sentinelle run`
   - Use Frontend: Click "Démarrer Workflow"

4. **View Results**
   - Check `outputs/` directory
   - View knowledge graph in frontend

5. **Development**
   - Make changes to code
   - Run tests: `make test`
   - Format code: `make format`

---

## 🆘 Support

- Check [README.md](README.md) for project overview
- See [FRONTEND.md](FRONTEND.md) for UI guide
- Review [CLAUDE.md](CLAUDE.md) for development notes
- Check logs: `tail -f logs/sentinelle.log`

---

## 📝 Version Info

- **Python**: 3.11+
- **LangGraph**: 0.2.0+
- **Streamlit**: 1.40.0+
- **MLX**: 0.22.0+
- **Status**: Beta (Phases 1-5 complete)

---

**Last Updated**: March 2026
