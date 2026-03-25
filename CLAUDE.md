# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Sentinelle Archivistique is a multi-agent system for archival work and cultural heritage monitoring, running 100% locally on Apple Silicon via MLX. It monitors auction sites, transcribes manuscripts (HTR), extracts named entities mapped to CIDOC-CRM ontology, reconciles with public archives (Gallica, FranceArchives), and generates knowledge graphs.

**Status**: Early development (Phase 1 — project structure, state schema, MLX client, base agent complete).

## Commands

```bash
# Install dependencies
poetry install

# Activate virtual environment
poetry shell

# Run the application
sentinelle run
sentinelle run --workflow-id <id>    # Resume interrupted workflow
sentinelle run --config-file config/agents.yaml

# Testing
pytest                                          # All tests
pytest tests/unit/test_htr.py                   # Single test file
pytest tests/integration/test_graph_workflow.py -v  # Integration tests
pytest --cov=src/sentinelle tests/              # With coverage

# Linting and formatting
ruff check src/ tests/                          # Lint
black src/ tests/                               # Format
mypy src/                                       # Type check
```

## Architecture

### Agent Pipeline

```
Collecteur → HTR → [Human Review] → NER → [Human Review] → Reconciliation → Knowledge Graph
```

Four agents share a `GraphState` (LangGraph `TypedDict` in `src/sentinelle/core/state.py`) with accumulated lists using `Annotated[List[...], operator.add]`. Each agent extends `BaseAgent` (`src/sentinelle/agents/base.py`) which implements a ReAct (Reasoning + Acting) loop backed by the local MLX LLM client.

### Key Design Decisions

- **LangGraph** orchestrates the workflow with SQLite checkpointing for resumption and `interrupt_before` for human-in-the-loop validation
- **MLX** (not Ollama) for LLM inference — quantized models (Q4_K_M) loaded via `mlx_lm`
- **CIDOC-CRM** ontology maps extracted entities to cultural heritage standard classes (E21_Person, E53_Place, etc.)
- All config is YAML-driven from `config/` — `agents.yaml` (thresholds, endpoints), `models.yaml` (MLX model paths), `prompts.yaml` (LLM prompt templates)

### Core Modules

- `core/state.py` — Pydantic models (`ScrapedDocument`, `HTRResult`, `NERResult`, `ReconciliationMatch`, `Entity`) and `GraphState` TypedDict
- `core/mlx_client.py` — MLX LLM wrapper with `generate()` and `chat()` methods; gracefully degrades if MLX not installed
- `core/config.py` — YAML config loader (`load_config()`, `load_all_configs()`)
- `agents/base.py` — Abstract `BaseAgent` with ReAct loop; subclasses implement `process()`, `_decide_action()`, `_execute_action()`

## Code Style

- Line length: 100 (configured for both ruff and black)
- Python target: 3.11+
- Async-first: pytest uses `asyncio_mode = "auto"`
- Pydantic v2 for all data models
