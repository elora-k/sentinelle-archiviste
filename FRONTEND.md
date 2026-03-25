# 🏛️ Sentinelle Archivistique Frontend

Interactive web interface for managing archival workflows and visualizing knowledge graphs.

## Features

### 📊 Dashboard
- Real-time workflow status monitoring
- Quick action buttons (New Workflow, Resume, Status)
- Workflow metrics summary (documents, entities, matches)
- Error tracking and display

### ⚡ Workflows
- **Create new workflows** with configuration options
  - Choose sources (Interencheres, Drouot)
  - Enable/disable interactive validation
  - Configure thresholds
- **View workflow history** (planned)
- **Manage configuration**
  - HTR confidence threshold (0-100%)
  - NER confidence threshold (0-100%)
  - Global system settings

### 🕸️ Knowledge Graph
- Interactive visualization of discovered relationships
- Node statistics (documents, entities, archives)
- Entity cloud display
- Weak signal detection:
  - Recurring entities (3+ mentions)
  - Geographic clusters
  - Archive gaps (documents without matches)

### 📊 Results
- **Documents Tab**: Scraped documents with metadata
  - Location, date, estimation
  - Description and image count
- **Entities Tab**: Extracted named entities
  - Entity statistics by type
  - CIDOC-CRM mappings
  - Confidence scores
  - Entity-to-relationship visualization
- **Matches Tab**: Archive reconciliation results
  - Match scores
  - ARK identifiers
  - Archive metadata
  - Creator/date information
- **Graph Tab**: Knowledge graph overview

### ⚙️ Settings
- MLX model configuration
  - Model path
  - Max tokens
  - Temperature
- Archive sources
  - Gallica (BnF) enable/disable
  - FranceArchives enable/disable
- Configuration persistence

## Installation

### Prerequisites
- Python 3.11+
- Poetry

### Setup

```bash
# Clone and enter directory
cd sentinelle-archiviste

# Install dependencies
poetry install

# Install frontend dependencies
poetry add streamlit streamlit-option-menu pandas
```

## Running the Frontend

### Option 1: Bash script
```bash
bash run_frontend.sh
```

### Option 2: Python script
```bash
python scripts/run_frontend.py
```

### Option 3: Direct Streamlit
```bash
poetry run streamlit run src/sentinelle/frontend.py
```

The frontend will open at: **http://localhost:8501**

## Project Structure

```
src/sentinelle/
├── frontend.py              # Main Streamlit app
└── ...
```

## Navigation

Use the left sidebar menu to navigate between sections:

- **Dashboard** - Main overview and quick actions
- **Workflows** - Create and manage workflows
- **Knowledge Graph** - Visualize entity relationships
- **Results** - View detailed results by stage
- **Settings** - Configure system parameters

## Workflow Lifecycle

1. **Create Workflow**
   - Navigate to "Workflows" tab
   - Select sources and options
   - Click "Démarrer Workflow"

2. **Monitor Progress**
   - Check Dashboard for real-time status
   - View metrics and errors

3. **Review Results**
   - Navigate to "Results"
   - View documents, entities, matches
   - Analyze relationships in knowledge graph

4. **Explore Insights**
   - Review weak signals
   - Analyze recurring entities
   - Identify geographic clusters
   - Spot archive gaps

## Features by Tab

### Dashboard
```
┌─ Workflow Status
│  ├─ Documents Scraped
│  ├─ HTR Results
│  ├─ NER Results
│  └─ Archive Matches
├─ Current Status
└─ Quick Actions
```

### Workflows
```
Nuevo Workflow
├─ Source Selection (Interencheres, Drouot)
├─ Validation Options (HTR, NER review)
└─ Start Button

Historique
└─ Past workflows

Configuración
├─ HTR Threshold
└─ NER Threshold
```

### Knowledge Graph
```
Graph Statistics
├─ Total Nodes
├─ Total Edges
└─ Node Types Breakdown

Node Breakdown (Bar Chart)
Entity Cloud (Top Entities)
```

### Results
```
Documents
├─ Title, ID, Source
├─ Location, Date, Estimation
└─ Description, Image Count

Entities
├─ Type Distribution (Bar Chart)
├─ Entity Table
│  ├─ Text, Type, CIDOC, Confidence
│  └─ CIDOC-CRM Relations
└─ Per-Document Breakdown

Matches
├─ Archive Distribution (Bar Chart)
└─ Match Table
   ├─ Archive, Title, Creators
   ├─ Date, Score, ARK ID
   └─ Detailed Metadata

Graph
└─ Knowledge Graph Overview
```

### Settings
```
MLX Configuration
├─ Model Path
├─ Max Tokens
└─ Temperature

Archive Sources
├─ Gallica (BnF) Toggle
└─ FranceArchives Toggle
```

## Data Display

### Metrics Cards
- Clean stat cards showing counts
- Color-coded by category
- Responsive layout

### Tables
- Pandas DataFrames for structured data
- Sortable columns
- Expandable sections

### Charts
- Bar charts for distributions
- Entity cloud for word frequency
- Interactive legend

### Status Indicators
- 🟡 PENDING
- 🔵 PROCESSING (SCRAPING, HTR, NER, RECONCILING)
- 🟠 REVIEW (HTR_REVIEW, NER_REVIEW)
- 🟢 COMPLETED
- 🔴 FAILED

## Keyboard Shortcuts

- `r` - Rerun app
- `s` - Run script
- `c` - Clear cache

## Configuration

The frontend reads from:
- `config/agents.yaml` - System configuration
- Session state - User selections
- Workflow state - Current results

## Future Enhancements

- [ ] Real-time workflow progress bar
- [ ] Export results to CSV/JSON
- [ ] Batch workflow management
- [ ] Advanced graph filtering
- [ ] Machine learning insights
- [ ] Integration with Gallica/FranceArchives
- [ ] User authentication
- [ ] Persistent storage
- [ ] API endpoints
- [ ] Mobile responsive design

## Troubleshooting

### Port already in use
```bash
streamlit run src/sentinelle/frontend.py --server.port 8502
```

### Missing dependencies
```bash
poetry install
```

### Cache issues
```bash
poetry run streamlit cache clear
```

## Support

For issues and questions:
- Check [main README](README.md)
- Review [CLAUDE.md](CLAUDE.md)
- Check documentation in `docs/`

---

**Status**: Beta (Phases 1-5 complete, Phase 6 in progress)
**Last Updated**: March 2026
