"""Agent Grapheur — Cumulative knowledge graph + weak signal detection."""

import logging
import os
import re
from collections import Counter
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
                description=lot.description,
                location=lot.location or "",
                source=lot.source_site,
                urgency_level=lot.urgency_level or "",
                days_until_sale=lot.days_until_sale,
                color=(
                    "#e74c3c" if lot.urgency_level == "red"
                    else "#f39c12" if lot.urgency_level == "orange"
                    else "#F44336"
                ),
                size=35,
            )

            # Add entity nodes and edges
            for entity in analysis.entities:
                eid = f"entity:{entity.text.lower().replace(' ', '_')}"
                color_map = {
                    "PERSON": "#4CAF50",
                    "PLACE": "#2196F3",
                    "ORG": "#9C27B0",
                    "ARTIFACT": "#FF9800",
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
                        size=25,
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

        # 2. Geographic clusters (filter generic cities with higher threshold)
        generic_cities = {"paris", "lyon", "marseille"}
        place_nodes = [
            n for n in entity_nodes
            if self.graph.nodes[n].get("entity_type") == "PLACE"
        ]
        # Count lot connections per place
        filtered_places = []
        for pid in place_nodes:
            label = self.graph.nodes[pid].get("label", "")
            lot_connections = [
                pred for pred in self.graph.predecessors(pid)
                if self.graph.nodes[pred].get("node_type") == "lot"
            ]
            threshold = 4 if label.lower().strip() in generic_cities else 1
            if len(lot_connections) >= threshold:
                filtered_places.append(label)

        if len(filtered_places) >= 3:
            signals.append(WeakSignal(
                signal_type="geographic_cluster",
                description=(
                    f"{len(filtered_places)} lieux identifiés"
                    " — concentration patrimoniale potentielle"
                ),
                entities=filtered_places[:10],
                importance=min(1.0, len(filtered_places) / 10),
            ))

        lot_nodes = [
            n for n in self.graph.nodes()
            if self.graph.nodes[n].get("node_type") == "lot"
        ]

        # 3. Heritage alert — lots mentioning protected heritage keywords
        heritage_keywords = re.compile(
            r"\b(monument\s+historique|classé(?:\s+MH)?|inscrit|abbaye|\bMH\b|"
            r"arrêté[^\w]|patrimoine\s+national)\b",
            re.IGNORECASE,
        )
        heritage_lots = []
        for lot in lot_nodes:
            data = self.graph.nodes[lot]
            text = (
                f"{data.get('full_title', '')} {data.get('label', '')} "
                f"{data.get('description', '')}"
            )
            if heritage_keywords.search(text):
                heritage_lots.append(data.get("label", lot))
        if heritage_lots:
            signals.append(WeakSignal(
                signal_type="heritage_alert",
                description=(
                    f"{len(heritage_lots)} lot(s) mentionnant du patrimoine protégé"
                    " — vérification prioritaire recommandée"
                ),
                entities=heritage_lots,
                importance=1.0,
            ))

        # 4. Collection dispersal — 2+ lots with same provenance
        provenance_re = re.compile(
            r"(?:collection|provenance|ancienne\s+collection)\s+([A-ZÀ-Ü][\w\s\-']{2,30})",
            re.IGNORECASE,
        )
        provenance_counter: Counter = Counter()
        provenance_lots: dict[str, list[str]] = {}
        for lot in lot_nodes:
            data = self.graph.nodes[lot]
            text = (
                f"{data.get('full_title', '')} {data.get('label', '')} "
                f"{data.get('description', '')}"
            )
            match = provenance_re.search(text)
            if match:
                prov = match.group(1).strip()
                provenance_counter[prov] += 1
                provenance_lots.setdefault(prov, []).append(
                    data.get("label", lot)
                )
        for prov, count in provenance_counter.items():
            if count >= 2:
                signals.append(WeakSignal(
                    signal_type="collection_dispersal",
                    description=(
                        f"Dispersion potentielle : {count} lots de la"
                        f" collection {prov}"
                    ),
                    entities=provenance_lots[prov],
                    importance=min(1.0, count / 3),
                ))

        # 5b. Archive dispersion risk — lots containing archives/manuscripts keywords
        archive_keywords = re.compile(
            r"\b(registre\s+paroissial|manuscrit|correspondance|succession|"
            r"fonds\s+de\s+(?:la\s+)?famille|papiers\s+(?:de|du)|lettres\s+autographes|"
            r"archives\s+(?:de|du)|acte\s+notarié|livre\s+de\s+raison)\b",
            re.IGNORECASE,
        )
        archive_risk_lots = []
        for lot in lot_nodes:
            data = self.graph.nodes[lot]
            text = (
                f"{data.get('full_title', '')} "
                f"{data.get('description', '')}"
            )
            if archive_keywords.search(text):
                archive_risk_lots.append(data.get("label", lot))
        if archive_risk_lots:
            signals.append(WeakSignal(
                signal_type="archive_dispersion_risk",
                description=(
                    f"{len(archive_risk_lots)} lot(s) contenant des archives ou manuscrits"
                    " — risque de dispersion de fonds cohérents"
                ),
                entities=archive_risk_lots,
                importance=0.9,
            ))

        # 6. Archive gaps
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
                    "nodes": {
                        "font": {"size": 14, "face": "arial"}
                    },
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

            # Prevent [Errno 17] File exists: 'lib' from Pyvis
            lib_dir = os.path.join(os.path.dirname(output_path), "lib")
            if os.path.exists(lib_dir) and not os.path.isdir(lib_dir):
                os.remove(lib_dir)

            try:
                net.write_html(output_path)
            except AttributeError:
                net.show(output_path, notebook=False)
            except OSError as e:
                if e.errno == 17:  # File exists
                    import shutil
                    if os.path.exists(lib_dir):
                        shutil.rmtree(lib_dir)
                    try:
                        net.write_html(output_path)
                    except AttributeError:
                        net.show(output_path, notebook=False)
                else:
                    raise

            # Inject color legend into the HTML file
            legend_html = """
<div style="position:fixed;bottom:10px;left:10px;background:white;padding:10px;border:1px solid #ccc;border-radius:5px;z-index:1000;font-family:arial;font-size:13px">
  <b>Légende</b><br>
  <span style="color:#4CAF50">&#9679;</span> Personne (E21)<br>
  <span style="color:#2196F3">&#9679;</span> Lieu (E53)<br>
  <span style="color:#FF9800">&#9679;</span> Objet (E22)<br>
  <span style="color:#9C27B0">&#9679;</span> Organisation (E74)<br>
  <span style="color:#F44336">&#9679;</span> Lot d&#39;enchères<br>
</div>
"""
            try:
                with open(output_path, "r", encoding="utf-8") as f:
                    html_content = f.read()
                html_content = html_content.replace("</body>", legend_html + "</body>")
                with open(output_path, "w", encoding="utf-8") as f:
                    f.write(html_content)
            except Exception as e:
                logger.warning(f"Could not inject legend: {e}")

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
