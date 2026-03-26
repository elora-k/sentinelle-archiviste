# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Sentinelle Archivistique is a multi-agent system for cultural heritage monitoring. It scrapes auction sites (Drouot), extracts entities with NER + CIDOC-CRM mapping, reconciles with public archives (Gallica), builds a cumulative knowledge graph, and generates professional reports for archivists.

**Runs natively on Apple Silicon (M4) with MLX for local LLM inference (Qwen 2.5 3B).**

## How to Iterate (for AI agents)

This project is designed for continuous AI-driven iteration. Each session should:

1. **Read context**: `BACKLOG.md` (features), `RECAP.md` (session recap), `memory/project_state.md`
2. **Run QA**: `PYTHONPATH=src python3 scripts/qa_test.py --json --screenshots`
3. **Run PO review**: `PYTHONPATH=src python3 scripts/po_review.py --json`
4. **Pick top issue** from PO review or BACKLOG.md
5. **Fix it**, test with `scripts/run_pipeline.py --json`
6. **Verify** with QA + PO again
7. **Update** `memory/project_state.md` and `RECAP.md`

### Subagent pattern (use 3 in parallel):
- **PO Archiviste**: domain expert, reviews output quality, writes features. Uses WebSearch for archival domain knowledge.
- **QA Engineer**: runs Playwright tests (`scripts/qa_test.py`), reads screenshots, reports bugs.
- **Dev**: implements fixes, runs `scripts/run_pipeline.py --json` to verify.

## Commands

```bash
# Setup
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-app.txt
python -m spacy download fr_core_news_sm

# Run pipeline (CLI)
PYTHONPATH=src python3 scripts/run_pipeline.py              # Demo, no LLM
PYTHONPATH=src python3 scripts/run_pipeline.py --real        # Real Drouot scraping
PYTHONPATH=src python3 scripts/run_pipeline.py --real --llm  # Real + Qwen LLM
PYTHONPATH=src python3 scripts/run_pipeline.py --json        # Machine-readable output

# Run Streamlit app
PYTHONPATH=src streamlit run src/sentinelle/app.py

# QA tests (requires app running + playwright)
PYTHONPATH=src python3 scripts/qa_test.py --json --screenshots

# PO quality review
PYTHONPATH=src python3 scripts/po_review.py --json

# Docker (alternative)
docker compose build app && docker compose up app
```

## Architecture

### 4 Agents Pipeline
```
Collecteur → Analyste → Croiseur → Grapheur → Rapport
(scraping)   (NER+CIDOC) (Gallica)  (graph)    (HTML)
```

### Key Files (new architecture)
- `agents/collecteur_agent.py` — Scraping Drouot (httpx + BS4) + 8 demo lots
- `agents/analyste_agent.py` — spaCy NER + noise filtering + CIDOC-CRM + LLM batch verification
- `agents/croiseur_agent.py` — Gallica SRU reconciliation (xmltodict)
- `agents/grapheur_agent.py` — NetworkX graph + Pyvis HTML + weak signal detection
- `core/llm.py` — MLX client (Qwen 2.5 3B, graceful degradation)
- `core/models.py` — Pydantic v2 models (AuctionLot, NamedEntity, LotAnalysis, etc.)
- `pipeline.py` — Async orchestrator (no LangGraph)
- `report.py` — HTML report generator (French, professional, with embedded graph)
- `app.py` — Streamlit frontend (5 pages: Lancer, Résultats, Rapport, Graphe, Config)
- `config/agents.yaml` — All configuration

### Scripts (for iteration)
- `scripts/run_pipeline.py` — Run pipeline with CLI flags (--real, --llm, --json)
- `scripts/qa_test.py` — Playwright automated tests (--json, --screenshots)
- `scripts/po_review.py` — Automated quality review (--json)

### Legacy (still present but not used by new pipeline)
- `agents/collecteur/`, `agents/htr/`, `agents/ner/`, `agents/reconciliation/`
- `core/graph.py`, `core/state.py`, `knowledge_graph/`

## Known Issues (as of 2026-03-26)

1. **NER ~40% precision**: fragmented names ("Charles COCHON de" / "LAPPARENT"), auction patterns (L.A.S.) not filtered, English text from Drouot misclassified
2. **CIDOC relations 66% false positives**: proximity-only inference is too naive
3. **Gallica 0 results**: TLS blocked on current network + English queries don't match
4. **Drouot**: no estimations/locations extracted, descriptions = repeated titles
5. **Interenchères**: blocked by Cloudflare WAF

## Backlog (see BACKLOG.md for full details)

**P0**: Preemption alerts, data.bnf.fr SPARQL, POP integration (Joconde/Palissy)
**P1**: Geographic filtering, Gazette Drouot source, Wikidata enrichment
**P2**: Archive dispersion detection, EAD/SEDA export, watch profiles, trend detection

## Code Style
- Python 3.11+, line length 100
- Pydantic v2 for all data models
- Async for I/O (scraping, APIs), sync for compute (NER, graph)
- French for user-facing text, English for code/comments
