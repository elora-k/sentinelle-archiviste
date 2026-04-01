"""Slim orchestrator — gathers data, renders Jinja2 template, writes file."""

import os
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Optional

import jinja2

from sentinelle.core.constants import SIGNAL_TYPE_STYLES, URGENCY_STYLES
from sentinelle.core.models import ENTITY_TO_CIDOC, PipelineRun
from sentinelle.report.alerts import detect_alerts
from sentinelle.report.filters import TEMPLATE_FILTERS

__version__ = "2.1.0"

_TEMPLATE_DIR = Path(__file__).parent / "templates"


def _build_jinja_env() -> jinja2.Environment:
    """Create a Jinja2 environment with custom filters."""
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(_TEMPLATE_DIR)),
        autoescape=False,  # We use the |esc filter explicitly
        keep_trailing_newline=True,
    )
    env.filters.update(TEMPLATE_FILTERS)
    return env


def generate_report(
    run: PipelineRun,
    output_dir: str = "outputs/reports",
    mode: Optional[str] = None,
    llm_active: bool = False,
) -> str:
    """Generate HTML report from pipeline run results.

    Returns path to generated HTML file.
    """
    os.makedirs(output_dir, exist_ok=True)
    now = datetime.now()
    timestamp = now.strftime("%Y%m%d_%H%M%S")
    path = os.path.join(output_dir, f"rapport_{timestamp}.html")

    # --- Gather stats ---
    all_entities = []
    all_triples = []
    all_matches = []
    type_counts: Counter[str] = Counter()
    cidoc_counts: Counter[str] = Counter()

    for a in run.analyses:
        for e in a.entities:
            all_entities.append(e)
            type_counts[e.type.value] += 1
            cidoc_counts[e.cidoc_class.value] += 1
        all_triples.extend(a.triples)
        all_matches.extend(a.archive_matches)

    # --- Detect heritage alerts ---
    alerts = detect_alerts(run)

    # --- Graph availability ---
    graph_available = False
    graph_fallback_path = None
    if run.graph_html_path and os.path.exists(run.graph_html_path):
        try:
            reports_dir = os.path.dirname(
                os.path.abspath(run.graph_html_path)
            ).replace("graphs", "reports")
            graph_copy = os.path.join(reports_dir, "knowledge_graph.html")
            if os.path.abspath(run.graph_html_path) != os.path.abspath(graph_copy):
                os.makedirs(reports_dir, exist_ok=True)
                shutil.copy2(run.graph_html_path, graph_copy)
            graph_available = True
        except Exception:
            graph_fallback_path = os.path.abspath(run.graph_html_path)

    # --- Build template context ---
    context = {
        "run": run,
        "now": now,
        "alerts": alerts,
        "all_entities": all_entities,
        "all_triples": all_triples,
        "all_matches": all_matches,
        "type_counts": type_counts,
        "cidoc_counts": cidoc_counts,
        "mode_label": mode or "demo",
        "llm_label": "actif" if llm_active else "inactif",
        "version": __version__,
        "signals": run.weak_signals,
        "graph_html_path": run.graph_html_path,
        "graph_available": graph_available,
        "graph_fallback_path": graph_fallback_path,
        "ENTITY_TO_CIDOC": ENTITY_TO_CIDOC,
        "SIGNAL_TYPE_STYLES": SIGNAL_TYPE_STYLES,
        "URGENCY_STYLES": URGENCY_STYLES,
    }

    # --- Render ---
    env = _build_jinja_env()
    template = env.get_template("base.html.j2")
    report_html = template.render(**context)

    with open(path, "w", encoding="utf-8") as f:
        f.write(report_html)

    return path
