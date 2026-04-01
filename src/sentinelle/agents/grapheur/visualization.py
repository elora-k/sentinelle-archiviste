"""Pyvis HTML visualization for the knowledge graph."""

import logging
import os
from typing import Optional

import networkx as nx

logger = logging.getLogger(__name__)


def render_html(
    graph: nx.MultiDiGraph,
    output_path: str = "outputs/graphs/knowledge_graph.html",
) -> Optional[str]:
    """Export graph as interactive Pyvis HTML."""
    if graph.number_of_nodes() == 0:
        return None

    try:
        from pyvis.network import Network

        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        net = Network(
            directed=True, height="700px", width="100%", notebook=False
        )

        for node in graph.nodes():
            data = graph.nodes[node]
            net.add_node(
                node,
                label=data.get("label", node),
                color=data.get("color", "#cccccc"),
                size=data.get("size", 20),
                title=_node_tooltip(node, data),
            )

        for src, dst, data in graph.edges(data=True):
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
  <b>Legende</b><br>
  <span style="color:#4CAF50">&#9679;</span> Personne (E21)<br>
  <span style="color:#2196F3">&#9679;</span> Lieu (E53)<br>
  <span style="color:#FF9800">&#9679;</span> Objet (E22)<br>
  <span style="color:#9C27B0">&#9679;</span> Organisation (E74)<br>
  <span style="color:#F44336">&#9679;</span> Lot d&#39;encheres<br>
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


def _node_tooltip(node_id: str, data: dict) -> str:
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
