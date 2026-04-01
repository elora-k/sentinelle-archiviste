"""Agent Grapheur — Cumulative knowledge graph + weak signal detection."""

import logging
from io import StringIO
from typing import Optional

import networkx as nx

from sentinelle.agents.grapheur.builder import build_graph
from sentinelle.agents.grapheur.signals import detect_weak_signals
from sentinelle.agents.grapheur.visualization import render_html
from sentinelle.core.agent import Agent
from sentinelle.core.database import Database
from sentinelle.core.models import GrapheurInput, GrapheurOutput, LotAnalysis, WeakSignal

logger = logging.getLogger(__name__)


class Grapheur(Agent[GrapheurInput, GrapheurOutput]):
    """Build and maintain a cumulative knowledge graph."""

    def __init__(self, config: dict):
        self.config = config.get("knowledge_graph", {})
        self.graph = nx.MultiDiGraph()
        self.db = Database()
        self._loaded_previous_graph = False

    async def run(self, input: GrapheurInput) -> GrapheurOutput:
        """Agent protocol entry point."""
        if not self._loaded_previous_graph:
            await self._load_previous_graph()
            self._loaded_previous_graph = True
        build_graph(self.graph, input.analyses)
        weak_signals = detect_weak_signals(self.graph)
        graph_html_path = render_html(self.graph)
        stats = self.get_stats()
        return GrapheurOutput(
            weak_signals=weak_signals,
            graph_html_path=graph_html_path,
            stats=stats,
        )

    def build(self, analyses: list[LotAnalysis]) -> None:
        """Public API — add analyses to the graph."""
        build_graph(self.graph, analyses)

    def detect_weak_signals(self) -> list[WeakSignal]:
        """Public API — detect signals from current graph state."""
        return detect_weak_signals(self.graph)

    def to_html(self, output_path: str = "outputs/graphs/knowledge_graph.html") -> Optional[str]:
        """Public API — render graph to HTML."""
        return render_html(self.graph, output_path)

    def get_stats(self) -> dict:
        """Return graph statistics."""
        nodes = dict(self.graph.nodes(data=True))
        return {
            "total_nodes": self.graph.number_of_nodes(),
            "total_edges": self.graph.number_of_edges(),
            "lots": sum(1 for d in nodes.values() if d.get("node_type") == "lot"),
            "entities": sum(1 for d in nodes.values() if d.get("node_type") == "entity"),
            "archives": sum(1 for d in nodes.values() if d.get("node_type") == "archive"),
        }

    async def _load_previous_graph(self) -> None:
        """Load most recent graph snapshot to keep graph cumulative across runs."""
        await self.db.initialize()
        graphml = await self.db.load_latest_graph()
        if not graphml:
            return
        try:
            previous_graph = nx.read_graphml(StringIO(graphml))
            self.graph = nx.MultiDiGraph(previous_graph)
            logger.info(
                "Loaded previous graph snapshot: %d nodes, %d edges",
                self.graph.number_of_nodes(),
                self.graph.number_of_edges(),
            )
        except Exception as e:
            logger.warning("Could not load previous graph snapshot: %s", e)
