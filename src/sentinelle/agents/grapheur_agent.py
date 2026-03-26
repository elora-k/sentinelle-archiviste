"""Agent Grapheur — Cumulative knowledge graph + weak signal detection."""

import logging
import os
from typing import Optional

import networkx as nx

from sentinelle.core.models import LotAnalysis, WeakSignal

logger = logging.getLogger(__name__)


class Grapheur:
    """Build and maintain a cumulative knowledge graph."""

    def __init__(self, config: dict):
        self.config = config.get("knowledge_graph", {})
        self.graph = nx.MultiDiGraph()

    def build(self, analyses: list[LotAnalysis]) -> None:
        """Add lot analyses to the knowledge graph."""
        for analysis in analyses:
            lot = analysis.lot
            lot_node = f"lot:{lot.lot_id}"

            # Add lot node
            self.graph.add_node(
                lot_node,
                node_type="lot",
                label=lot.title[:60],
                full_title=lot.title,
                location=lot.location or "",
                source=lot.source_site,
                color="#6fa8dc",
                size=30,
            )

            # Add entity nodes and edges
            for entity in analysis.entities:
                eid = f"entity:{entity.text.lower().replace(' ', '_')}"
                color_map = {
                    "PERSON": "#f6b26b",
                    "PLACE": "#93c47d",
                    "ORG": "#e06666",
                    "ARTIFACT": "#ffd966",
                    "EVENT": "#b4a7d6",
                    "DATE": "#cccccc",
                }

                if eid not in self.graph:
                    self.graph.add_node(
                        eid,
                        node_type="entity",
                        label=entity.text,
                        entity_type=entity.type.value,
                        cidoc_class=entity.cidoc_class.value,
                        confidence=entity.confidence,
                        color=color_map.get(entity.type.value, "#cccccc"),
                        size=20,
                    )

                self.graph.add_edge(
                    lot_node, eid,
                    relationship="mentions",
                    confidence=entity.confidence,
                )

            # Add CIDOC triples as entity-entity edges
            for triple in analysis.triples:
                s = f"entity:{triple.subject.lower().replace(' ', '_')}"
                o = f"entity:{triple.object.lower().replace(' ', '_')}"
                if s in self.graph and o in self.graph:
                    self.graph.add_edge(
                        s, o,
                        relationship=triple.predicate,
                        confidence=triple.confidence,
                    )

            # Add archive match nodes
            for match in analysis.archive_matches:
                mid = f"archive:{match.ark_id or match.archive_title[:30]}"
                if mid not in self.graph:
                    self.graph.add_node(
                        mid,
                        node_type="archive",
                        label=match.archive_title[:50],
                        archive_name=match.archive_name,
                        ark_id=match.ark_id or "",
                        url=match.url,
                        color="#76a5af",
                        size=22,
                    )
                self.graph.add_edge(
                    lot_node, mid,
                    relationship="matches_archive",
                    confidence=match.match_score,
                )

        logger.info(
            f"Graph: {self.graph.number_of_nodes()} nodes, "
            f"{self.graph.number_of_edges()} edges"
        )

    def detect_weak_signals(self) -> list[WeakSignal]:
        """Detect patterns and weak signals in the graph."""
        signals = []

        # 1. Recurring entities (mentioned by 2+ lots)
        entity_nodes = [
            n for n in self.graph.nodes()
            if self.graph.nodes[n].get("node_type") == "entity"
        ]
        for eid in entity_nodes:
            lot_connections = [
                pred for pred in self.graph.predecessors(eid)
                if self.graph.nodes[pred].get("node_type") == "lot"
            ]
            if len(lot_connections) >= 2:
                label = self.graph.nodes[eid].get("label", eid)
                signals.append(WeakSignal(
                    signal_type="recurring_entity",
                    description=f"'{label}' apparaît dans {len(lot_connections)} lots",
                    entities=[label],
                    importance=min(1.0, len(lot_connections) / 5),
                ))

        # 2. Geographic clusters
        places = [
            self.graph.nodes[n].get("label", "")
            for n in entity_nodes
            if self.graph.nodes[n].get("entity_type") == "PLACE"
        ]
        if len(places) >= 3:
            signals.append(WeakSignal(
                signal_type="geographic_cluster",
                description=(
                    f"{len(places)} lieux identifiés"
                    " — concentration patrimoniale potentielle"
                ),
                entities=places[:10],
                importance=min(1.0, len(places) / 10),
            ))

        # 3. Archive gaps
        lot_nodes = [
            n for n in self.graph.nodes()
            if self.graph.nodes[n].get("node_type") == "lot"
        ]
        unmatched = []
        for lot in lot_nodes:
            has_archive = any(
                self.graph.nodes[succ].get("node_type") == "archive"
                for succ in self.graph.successors(lot)
            )
            if not has_archive:
                label = self.graph.nodes[lot].get("label", lot)
                unmatched.append(label)

        if unmatched:
            signals.append(WeakSignal(
                signal_type="archive_gap",
                description=(
                    f"{len(unmatched)}/{len(lot_nodes)} lots"
                    " sans concordance archivistique"
                ),
                entities=unmatched,
                importance=len(unmatched) / max(len(lot_nodes), 1),
            ))

        logger.info(f"Detected {len(signals)} weak signals")
        return signals

    def to_html(
        self, output_path: str = "outputs/graphs/knowledge_graph.html"
    ) -> Optional[str]:
        """Export graph as interactive Pyvis HTML."""
        if self.graph.number_of_nodes() == 0:
            return None

        try:
            from pyvis.network import Network

            os.makedirs(os.path.dirname(output_path), exist_ok=True)

            net = Network(
                directed=True, height="700px", width="100%", notebook=False
            )

            for node in self.graph.nodes():
                data = self.graph.nodes[node]
                net.add_node(
                    node,
                    label=data.get("label", node),
                    color=data.get("color", "#cccccc"),
                    size=data.get("size", 20),
                    title=self._node_tooltip(node, data),
                )

            for src, dst, data in self.graph.edges(data=True):
                conf = data.get("confidence", 0.5)
                net.add_edge(
                    src, dst,
                    title=data.get("relationship", ""),
                    width=max(0.5, conf * 3),
                    color="#888888",
                )

            try:
                net.set_options("""{
                    "physics": {
                        "enabled": true,
                        "barnesHut": {
                            "gravitationalConstant": -50000,
                            "springLength": 150
                        }
                    }
                }""")
            except Exception:
                pass

            try:
                net.write_html(output_path)
            except AttributeError:
                net.show(output_path, notebook=False)

            logger.info(f"Graph HTML saved: {output_path}")
            return output_path

        except ImportError:
            logger.warning("pyvis not installed, skipping visualization")
            return None
        except Exception as e:
            logger.error(f"Graph visualization failed: {e}")
            return None

    def _node_tooltip(self, node_id: str, data: dict) -> str:
        """Generate HTML tooltip."""
        ntype = data.get("node_type", "")
        label = data.get("label", node_id)

        if ntype == "lot":
            return (
                f"<b>Lot</b><br>{label}"
                f"<br>📍 {data.get('location', '')}"
                f"<br>🏠 {data.get('source', '')}"
            )
        elif ntype == "entity":
            return (
                f"<b>{data.get('entity_type', '')}</b><br>{label}"
                f"<br>CIDOC: {data.get('cidoc_class', '')}"
                f"<br>Confiance: {data.get('confidence', 0):.0%}"
            )
        elif ntype == "archive":
            return (
                f"<b>Archive</b><br>{label}"
                f"<br>{data.get('archive_name', '')}"
                f"<br>ARK: {data.get('ark_id', '')}"
            )
        return label

    def get_stats(self) -> dict:
        """Return graph statistics."""
        nodes = dict(self.graph.nodes(data=True))
        return {
            "total_nodes": self.graph.number_of_nodes(),
            "total_edges": self.graph.number_of_edges(),
            "lots": sum(
                1 for d in nodes.values() if d.get("node_type") == "lot"
            ),
            "entities": sum(
                1 for d in nodes.values() if d.get("node_type") == "entity"
            ),
            "archives": sum(
                1 for d in nodes.values() if d.get("node_type") == "archive"
            ),
        }
