"""Knowledge graph construction from lot analyses."""

import logging

import networkx as nx

from sentinelle.core.constants import ENTITY_TYPE_COLORS
from sentinelle.core.models import LotAnalysis

logger = logging.getLogger(__name__)


def build_graph(graph: nx.MultiDiGraph, analyses: list[LotAnalysis]) -> None:
    """Add lot analyses to the knowledge graph (mutates *graph* in-place)."""
    for analysis in analyses:
        lot = analysis.lot
        lot_node = f"lot:{lot.lot_id}"

        # Add lot node
        graph.add_node(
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

            if eid not in graph:
                graph.add_node(
                    eid,
                    node_type="entity",
                    label=entity.text,
                    entity_type=entity.type.value,
                    cidoc_class=entity.cidoc_class.value,
                    confidence=entity.confidence,
                    color=ENTITY_TYPE_COLORS.get(entity.type.value, "#cccccc"),
                    size=25,
                )

            graph.add_edge(
                lot_node, eid,
                relationship="mentions",
                confidence=entity.confidence,
            )

        # Add CIDOC triples as entity-entity edges
        for triple in analysis.triples:
            s = f"entity:{triple.subject.lower().replace(' ', '_')}"
            o = f"entity:{triple.object.lower().replace(' ', '_')}"
            if s in graph and o in graph:
                graph.add_edge(
                    s, o,
                    relationship=triple.predicate,
                    confidence=triple.confidence,
                )

        # Add archive match nodes
        for match in analysis.archive_matches:
            mid = f"archive:{match.ark_id or match.archive_title[:30]}"
            if mid not in graph:
                graph.add_node(
                    mid,
                    node_type="archive",
                    label=match.archive_title[:50],
                    archive_name=match.archive_name,
                    ark_id=match.ark_id or "",
                    url=match.url,
                    color="#76a5af",
                    size=22,
                )
            graph.add_edge(
                lot_node, mid,
                relationship="matches_archive",
                confidence=match.match_score,
            )

    logger.info(
        f"Graph: {graph.number_of_nodes()} nodes, "
        f"{graph.number_of_edges()} edges"
    )
