"""Knowledge graph visualization with Pyvis."""

from pathlib import Path
from typing import Dict, Optional

import networkx as nx
import structlog
from pyvis.network import Network

logger = structlog.get_logger(__name__)


class KnowledgeGraphVisualizer:
    """Generate interactive HTML visualizations of knowledge graphs."""

    def __init__(
        self,
        output_dir: str = "outputs/graphs",
        height: str = "800px",
        width: str = "100%",
        physics_enabled: bool = True,
    ):
        """
        Initialize visualizer.

        Args:
            output_dir: Directory for HTML output
            height: Canvas height
            width: Canvas width
            physics_enabled: Enable physics simulation
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.height = height
        self.width = width
        self.physics_enabled = physics_enabled

        logger.info("KnowledgeGraphVisualizer initialized", output_dir=str(self.output_dir))

    def visualize(
        self,
        graph: nx.MultiDiGraph,
        output_filename: str = "knowledge_graph.html",
        title: str = "Sentinelle Archivistique Knowledge Graph",
    ) -> str:
        """
        Create interactive Pyvis visualization.

        Args:
            graph: NetworkX graph to visualize
            output_filename: Output HTML filename
            title: Graph title

        Returns:
            Path to generated HTML file
        """
        logger.info(
            "Generating Pyvis visualization",
            nodes=graph.number_of_nodes(),
            edges=graph.number_of_edges(),
        )

        # Create Pyvis network
        net = Network(
            directed=True,
            height=self.height,
            width=self.width,
            notebook=False,
        )

        # Add nodes with attributes
        for node in graph.nodes():
            node_data = graph.nodes[node]
            net.add_node(
                node,
                label=node_data.get("label", node),
                title=self._get_node_title(node, node_data),
                color=node_data.get("color", "lightgray"),
                size=node_data.get("size", 25),
                physics=self.physics_enabled,
            )

        # Add edges with attributes
        for edge in graph.edges():
            source, target = edge[:2]
            edge_data = graph.edges[edge]
            confidence = edge_data.get("confidence", 0.5)

            net.add_edge(
                source,
                target,
                title=edge_data.get("relationship", "related"),
                label=f"{confidence:.2f}",
                width=confidence * 3,  # Width based on confidence
                arrows="to",
            )

        # Configure physics
        if self.physics_enabled:
            net.show_buttons(filter_=["physics"])
            net.toggle_physics(True)
            net.set_options(
                """
                {
                  "physics": {
                    "enabled": true,
                    "stabilization": {
                      "iterations": 200
                    },
                    "barnesHut": {
                      "gravitationalConstant": -80000,
                      "centralGravity": 0.3,
                      "springLength": 200,
                      "springConstant": 0.001
                    }
                  }
                }
                """
            )

        # Set title and configure UI
        net.set_options(f'{{  "physics": {{ "enabled": {str(self.physics_enabled).lower()} }} }}')

        # Save HTML
        output_path = self.output_dir / output_filename
        net.show(str(output_path))

        logger.info("Visualization saved", file=str(output_path))

        return str(output_path)

    def _get_node_title(self, node_id: str, node_data: Dict) -> str:
        """
        Generate HTML tooltip for node.

        Args:
            node_id: Node identifier
            node_data: Node attribute dictionary

        Returns:
            HTML formatted title
        """
        node_type = node_data.get("node_type", "unknown")
        label = node_data.get("label", node_id)

        if node_type == "document":
            return f"<b>Document</b><br/>ID: {node_id}<br/>Title: {label}"

        elif node_type == "entity":
            entity_type = node_data.get("entity_type", "ARTIFACT")
            cidoc_class = node_data.get("cidoc_class", "E22_Object")
            confidence = node_data.get("confidence", 0.0)
            return (
                f"<b>{entity_type}</b><br/>"
                f"Text: {label}<br/>"
                f"CIDOC: {cidoc_class}<br/>"
                f"Confidence: {confidence:.1%}"
            )

        elif node_type == "archive":
            archive_name = node_data.get("archive_name", "Unknown")
            ark_id = node_data.get("ark_id", "")
            match_score = node_data.get("match_score", 0.0)
            return (
                f"<b>Archive Record</b><br/>"
                f"Archive: {archive_name}<br/>"
                f"Title: {label}<br/>"
                f"Match Score: {match_score:.1%}<br/>"
                f"ARK: {ark_id}"
            )

        else:
            return f"<b>{label}</b><br/>Type: {node_type}"

    def visualize_subgraph(
        self,
        graph: nx.MultiDiGraph,
        center_node: str,
        depth: int = 2,
        output_filename: Optional[str] = None,
    ) -> str:
        """
        Create visualization of subgraph around a center node.

        Args:
            graph: Full NetworkX graph
            center_node: Central node for subgraph
            depth: Depth of neighborhood to include
            output_filename: Output HTML filename

        Returns:
            Path to generated HTML file
        """
        # Extract subgraph
        nodes = {center_node}
        current_depth = {center_node}

        for _ in range(depth):
            next_depth = set()
            for node in current_depth:
                neighbors = set(graph.successors(node)) | set(graph.predecessors(node))
                next_depth |= neighbors
            nodes |= next_depth
            current_depth = next_depth

        subgraph = graph.subgraph(nodes).copy()

        if not output_filename:
            output_filename = f"subgraph_{center_node}.html"

        return self.visualize(
            subgraph,
            output_filename=output_filename,
            title=f"Neighborhood of {center_node}",
        )

    def visualize_by_type(
        self,
        graph: nx.MultiDiGraph,
        node_type: str,
        output_filename: Optional[str] = None,
    ) -> str:
        """
        Create visualization filtered by node type.

        Args:
            graph: Full NetworkX graph
            node_type: Type of nodes to include (document, entity, archive)
            output_filename: Output HTML filename

        Returns:
            Path to generated HTML file
        """
        # Filter nodes
        filtered_nodes = [
            n for n in graph.nodes()
            if graph.nodes[n].get("node_type") == node_type
        ]

        # Include connected nodes
        all_nodes = set(filtered_nodes)
        for node in filtered_nodes:
            all_nodes |= set(graph.successors(node))
            all_nodes |= set(graph.predecessors(node))

        subgraph = graph.subgraph(all_nodes).copy()

        if not output_filename:
            output_filename = f"graph_{node_type}.html"

        return self.visualize(
            subgraph,
            output_filename=output_filename,
            title=f"Knowledge Graph - {node_type.title()}",
        )

    def generate_report(
        self,
        graph: nx.MultiDiGraph,
        weak_signals: Dict,
        output_filename: str = "graph_report.html",
    ) -> str:
        """
        Generate HTML report with graph statistics and weak signals.

        Args:
            graph: NetworkX graph
            weak_signals: Dictionary of detected weak signals
            output_filename: Output HTML filename

        Returns:
            Path to generated HTML file
        """
        output_path = self.output_dir / output_filename

        # Build HTML
        html_parts = [
            "<!DOCTYPE html>",
            "<html>",
            "<head>",
            "<meta charset='utf-8'>",
            "<title>Knowledge Graph Report</title>",
            "<style>",
            "body { font-family: Arial, sans-serif; margin: 20px; }",
            "h1, h2 { color: #333; }",
            ".stat { background-color: #f5f5f5; padding: 10px; margin: 10px 0; }",
            ".entity-list { list-style: none; padding: 0; }",
            ".entity-list li { padding: 5px; border-bottom: 1px solid #ddd; }",
            "</style>",
            "</head>",
            "<body>",
            "<h1>Sentinelle Archivistique - Knowledge Graph Report</h1>",
        ]

        # Graph statistics
        html_parts.append("<h2>Graph Statistics</h2>")
        html_parts.append(
            f"<div class='stat'>Total Nodes: {graph.number_of_nodes()}</div>"
        )
        html_parts.append(
            f"<div class='stat'>Total Edges: {graph.number_of_edges()}</div>"
        )

        # Node type breakdown
        doc_count = sum(
            1 for n in graph.nodes()
            if graph.nodes[n].get("node_type") == "document"
        )
        entity_count = sum(
            1 for n in graph.nodes()
            if graph.nodes[n].get("node_type") == "entity"
        )
        archive_count = sum(
            1 for n in graph.nodes()
            if graph.nodes[n].get("node_type") == "archive"
        )

        html_parts.append("<h3>Node Types</h3>")
        html_parts.append(f"<div class='stat'>Documents: {doc_count}</div>")
        html_parts.append(f"<div class='stat'>Entities: {entity_count}</div>")
        html_parts.append(f"<div class='stat'>Archive Records: {archive_count}</div>")

        # Weak signals
        html_parts.append("<h2>Weak Signals Analysis</h2>")

        if weak_signals.get("recurring_entities"):
            html_parts.append("<h3>Recurring Entities</h3>")
            html_parts.append("<ul class='entity-list'>")
            for entity, count in weak_signals["recurring_entities"].items():
                html_parts.append(
                    f"<li>{entity.replace('entity_', '').replace('_', ' ').title()} "
                    f"<strong>(mentioned in {count} documents)</strong></li>"
                )
            html_parts.append("</ul>")

        if weak_signals.get("geographic_clusters"):
            html_parts.append("<h3>Geographic Clusters</h3>")
            html_parts.append("<ul class='entity-list'>")
            for place in weak_signals["geographic_clusters"]:
                html_parts.append(f"<li>{place.replace('entity_', '').replace('_', ' ').title()}</li>")
            html_parts.append("</ul>")

        if weak_signals.get("archive_gaps"):
            html_parts.append("<h3>Archive Gaps</h3>")
            html_parts.append(
                f"<div class='stat'>{len(weak_signals['archive_gaps'])} documents "
                f"without archive matches</div>"
            )
            html_parts.append("<ul class='entity-list'>")
            for doc in weak_signals["archive_gaps"][:10]:  # Show first 10
                html_parts.append(f"<li>{doc}</li>")
            html_parts.append("</ul>")

        html_parts.extend([
            "</body>",
            "</html>",
        ])

        # Write HTML
        with open(output_path, "w") as f:
            f.write("\n".join(html_parts))

        logger.info("Graph report generated", file=str(output_path))

        return str(output_path)
