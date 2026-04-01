"""Pipeline orchestrator — runs the 4 agents in sequence."""

import logging
from datetime import date, datetime
from io import StringIO
from typing import Callable, Optional, Union

import networkx as nx

from sentinelle.agents.analyste import Analyste
from sentinelle.agents.collecteur import Collecteur
from sentinelle.agents.croiseur import Croiseur
from sentinelle.agents.grapheur import Grapheur
from sentinelle.core.database import Database
from sentinelle.core.llm import LocalLLM
from sentinelle.core.models import (
    AgentMetric,
    AnalysteInput,
    CollecteurInput,
    CroiseurInput,
    GrapheurInput,
    PipelineRun,
)
from sentinelle.core.settings import AppSettings
from sentinelle.report import generate_report
from sentinelle.report.alerts import detect_alerts

logger = logging.getLogger(__name__)


class Pipeline:
    """Orchestrate: Collecteur → Analyste → Croiseur → Grapheur → Report."""

    def __init__(self, config: Union[dict, AppSettings], use_llm: bool = True):
        # Accept both dict (legacy) and AppSettings (typed)
        if isinstance(config, AppSettings):
            self.settings = config
            self.config = config.to_dict()
        else:
            self.settings = AppSettings(**config) if config else AppSettings()
            self.config = config

        self.llm = LocalLLM(self.settings.mlx.model_path) if use_llm else None
        self.collecteur = Collecteur(self.config)
        self.analyste = Analyste(self.config, llm=self.llm)
        self.croiseur = Croiseur(self.config)
        self.grapheur = Grapheur(self.config)
        self.db = Database()
        self._db_initialized = False
        self._on_progress: Optional[Callable] = None

    def on_progress(self, callback: Callable[[str, str, float], None]):
        """Set progress callback: callback(agent_name, message, pct)."""
        self._on_progress = callback

    def _notify(self, agent: str, msg: str, pct: float):
        if self._on_progress:
            self._on_progress(agent, msg, pct)

    async def run(self, demo: bool = True) -> PipelineRun:
        """Execute the full pipeline."""
        if not self._db_initialized:
            await self.db.initialize()
            self._db_initialized = True

        run = PipelineRun(
            run_id=f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
        )

        # 1. Collecteur
        collect_start = datetime.now()
        self._notify("Collecteur", "Collecte des lots d'enchères...", 0.0)
        try:
            c_out = await self.collecteur.run(CollecteurInput(demo=demo))
            run.lots = c_out.lots
            run.errors.extend(c_out.errors)
            self._notify("Collecteur", f"{len(run.lots)} lots collectés", 0.15)
        except Exception as e:
            run.errors.append(f"Collecte: {e}")
            logger.error(f"Collection failed: {e}")
            if not run.lots:
                run.status = "failed"
                return run
        finally:
            collect_ms = int((datetime.now() - collect_start).total_seconds() * 1000)
            run.agent_metrics.append(
                AgentMetric(
                    agent_name="Collecteur",
                    duration_ms=collect_ms,
                    input_count=1,
                    output_count=len(run.lots),
                )
            )

        # 1b. Compute preemption urgency
        today = date.today()
        red_days = self.settings.report.urgency_red_days
        orange_days = self.settings.report.urgency_orange_days
        for lot in run.lots:
            if lot.auction_date:
                try:
                    sale_date = date.fromisoformat(lot.auction_date[:10])
                    lot.days_until_sale = (sale_date - today).days
                    if lot.days_until_sale < 0:
                        lot.urgency_level = "past"
                    elif lot.days_until_sale <= red_days:
                        lot.urgency_level = "red"
                    elif lot.days_until_sale <= orange_days:
                        lot.urgency_level = "orange"
                    else:
                        lot.urgency_level = "green"
                except ValueError:
                    pass

        # 2. Analyste
        analyste_start = datetime.now()
        self._notify("Analyste", "Extraction NER + CIDOC-CRM...", 0.15)
        try:
            # Try loading LLM (non-blocking, will use spaCy-only if fails)
            if self.llm:
                self._notify("Analyste", "Chargement du LLM local...", 0.18)
                self.llm.load()

            a_out = await self.analyste.run(AnalysteInput(lots=run.lots))
            run.analyses = a_out.analyses
            run.errors.extend(a_out.errors)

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
        finally:
            analyste_ms = int((datetime.now() - analyste_start).total_seconds() * 1000)
            total_entities = sum(len(a.entities) for a in run.analyses)
            run.agent_metrics.append(
                AgentMetric(
                    agent_name="Analyste",
                    duration_ms=analyste_ms,
                    input_count=len(run.lots),
                    output_count=total_entities,
                )
            )

        # 3. Croiseur
        croiseur_start = datetime.now()
        self._notify("Croiseur", "Réconciliation avec Gallica...", 0.45)
        try:
            r_out = await self.croiseur.run(CroiseurInput(analyses=run.analyses))
            run.analyses = r_out.analyses
            run.errors.extend(r_out.errors)
            total_matches = sum(len(a.archive_matches) for a in run.analyses)
            self._notify("Croiseur", f"{total_matches} concordances archivistiques", 0.65)
        except Exception as e:
            run.errors.append(f"Réconciliation: {e}")
            logger.error(f"Reconciliation failed: {e}")
        finally:
            croiseur_ms = int((datetime.now() - croiseur_start).total_seconds() * 1000)
            total_matches = sum(len(a.archive_matches) for a in run.analyses)
            run.agent_metrics.append(
                AgentMetric(
                    agent_name="Croiseur",
                    duration_ms=croiseur_ms,
                    input_count=len(run.analyses),
                    output_count=total_matches,
                )
            )

        # 4. Grapheur
        grapheur_start = datetime.now()
        self._notify("Grapheur", "Construction du graphe de connaissances...", 0.65)
        try:
            g_out = await self.grapheur.run(GrapheurInput(analyses=run.analyses))
            run.weak_signals = g_out.weak_signals
            run.graph_html_path = g_out.graph_html_path
            run.stats = g_out.stats
            run.errors.extend(g_out.errors)
            self._notify(
                "Grapheur",
                f"Graphe: {g_out.stats.get('total_nodes', 0)} nœuds, "
                f"{g_out.stats.get('total_edges', 0)} arêtes",
                0.80,
            )
        except Exception as e:
            run.errors.append(f"Graphe: {e}")
            logger.error(f"Graph failed: {e}")
        finally:
            grapheur_ms = int((datetime.now() - grapheur_start).total_seconds() * 1000)
            run.agent_metrics.append(
                AgentMetric(
                    agent_name="Grapheur",
                    duration_ms=grapheur_ms,
                    input_count=len(run.analyses),
                    output_count=run.stats.get("total_nodes", 0),
                )
            )

        # 4b. Persist graph snapshot (GraphML) for cumulative history
        try:
            graph_io = StringIO()
            nx.write_graphml(self.grapheur.graph, graph_io)
            await self.db.save_graph_snapshot(
                run_id=run.run_id,
                graphml=graph_io.getvalue(),
                node_count=self.grapheur.graph.number_of_nodes(),
                edge_count=self.grapheur.graph.number_of_edges(),
            )
        except Exception as e:
            run.errors.append(f"Snapshot graphe: {e}")
            logger.error(f"Graph snapshot failed: {e}")

        # 5. Report
        report_start = datetime.now()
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
        finally:
            report_ms = int((datetime.now() - report_start).total_seconds() * 1000)
            run.agent_metrics.append(
                AgentMetric(
                    agent_name="Rapport",
                    duration_ms=report_ms,
                    input_count=len(run.analyses),
                    output_count=1 if run.report_path else 0,
                )
            )

        # Finalize
        run.completed_at = datetime.now().isoformat()
        run.status = "completed" if not run.errors else "completed_with_errors"

        # 6. Persist run and alerts
        try:
            await self.db.save_run(run)
            await self.db.save_alerts(run.run_id, detect_alerts(run))
        except Exception as e:
            run.errors.append(f"Persistance: {e}")
            logger.error(f"Persistence failed: {e}")
            run.status = "completed_with_errors"

        self._notify("Pipeline", f"Terminé — {run.status}", 1.0)

        return run
