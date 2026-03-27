"""Pipeline orchestrator — runs the 4 agents in sequence."""

import asyncio
import logging
from datetime import date, datetime
from typing import Callable, Optional

from sentinelle.agents.collecteur_agent import Collecteur
from sentinelle.agents.analyste_agent import Analyste
from sentinelle.agents.croiseur_agent import Croiseur
from sentinelle.agents.grapheur_agent import Grapheur
from sentinelle.core.llm import LocalLLM
from sentinelle.core.models import PipelineRun, WeakSignal
from sentinelle.report import generate_report

logger = logging.getLogger(__name__)


class Pipeline:
    """Orchestrate: Collecteur → Analyste → Croiseur → Grapheur → Report."""

    def __init__(self, config: dict, use_llm: bool = True):
        self.config = config
        self.llm = LocalLLM(config.get("mlx", {}).get("model_id")) if use_llm else None
        self.collecteur = Collecteur(config)
        self.analyste = Analyste(config, llm=self.llm)
        self.croiseur = Croiseur(config)
        self.grapheur = Grapheur(config)
        self._on_progress: Optional[Callable] = None

    def on_progress(self, callback: Callable[[str, str, float], None]):
        """Set progress callback: callback(agent_name, message, pct)."""
        self._on_progress = callback

    def _notify(self, agent: str, msg: str, pct: float):
        if self._on_progress:
            self._on_progress(agent, msg, pct)

    async def run(self, demo: bool = True) -> PipelineRun:
        """Execute the full pipeline."""
        run = PipelineRun(
            run_id=f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
        )

        # 1. Collecteur
        self._notify("Collecteur", "Collecte des lots d'enchères...", 0.0)
        try:
            run.lots = await self.collecteur.collect(demo=demo)
            self._notify("Collecteur", f"{len(run.lots)} lots collectés", 0.15)
        except Exception as e:
            run.errors.append(f"Collecte: {e}")
            logger.error(f"Collection failed: {e}")
            if not run.lots:
                run.status = "failed"
                return run

        # 1b. Compute preemption urgency
        today = date.today()
        for lot in run.lots:
            if lot.auction_date:
                try:
                    sale_date = date.fromisoformat(lot.auction_date[:10])
                    lot.days_until_sale = (sale_date - today).days
                    if lot.days_until_sale < 0:
                        lot.urgency_level = "past"
                    elif lot.days_until_sale <= 7:
                        lot.urgency_level = "red"
                    elif lot.days_until_sale <= 14:
                        lot.urgency_level = "orange"
                    else:
                        lot.urgency_level = "green"
                except ValueError:
                    pass

        # 2. Analyste
        self._notify("Analyste", "Extraction NER + CIDOC-CRM...", 0.15)
        try:
            # Try loading LLM (non-blocking, will use spaCy-only if fails)
            if self.llm:
                self._notify("Analyste", "Chargement du LLM local...", 0.18)
                self.llm.load()

            run.analyses = self.analyste.analyze_batch(run.lots)

            total_entities = sum(len(a.entities) for a in run.analyses)
            total_triples = sum(len(a.triples) for a in run.analyses)
            self._notify(
                "Analyste",
                f"{total_entities} entités, {total_triples} relations CIDOC-CRM",
                0.45,
            )
        except Exception as e:
            run.errors.append(f"Analyse: {e}")
            logger.error(f"Analysis failed: {e}")

        # 3. Croiseur
        self._notify("Croiseur", "Réconciliation avec Gallica...", 0.45)
        try:
            run.analyses = await self.croiseur.reconcile(run.analyses)
            total_matches = sum(len(a.archive_matches) for a in run.analyses)
            self._notify("Croiseur", f"{total_matches} concordances archivistiques", 0.65)
        except Exception as e:
            run.errors.append(f"Réconciliation: {e}")
            logger.error(f"Reconciliation failed: {e}")

        # 4. Grapheur
        self._notify("Grapheur", "Construction du graphe de connaissances...", 0.65)
        try:
            self.grapheur.build(run.analyses)
            run.weak_signals = self.grapheur.detect_weak_signals()
            run.graph_html_path = self.grapheur.to_html()
            stats = self.grapheur.get_stats()
            run.stats = stats
            self._notify(
                "Grapheur",
                f"Graphe: {stats['total_nodes']} nœuds, {stats['total_edges']} arêtes",
                0.80,
            )
        except Exception as e:
            run.errors.append(f"Graphe: {e}")
            logger.error(f"Graph failed: {e}")

        # 5. Report
        self._notify("Rapport", "Génération du rapport archiviste...", 0.80)
        try:
            run.report_path = generate_report(
                run,
                mode="reel" if not demo else "demo",
                llm_active=self.llm is not None,
            )
            self._notify("Rapport", "Rapport HTML généré", 0.95)
        except Exception as e:
            run.errors.append(f"Rapport: {e}")
            logger.error(f"Report failed: {e}")

        # Finalize
        run.completed_at = datetime.now().isoformat()
        run.status = "completed" if not run.errors else "completed_with_errors"
        self._notify("Pipeline", f"Terminé — {run.status}", 1.0)

        return run
