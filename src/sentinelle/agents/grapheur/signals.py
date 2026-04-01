"""Weak signal detection from the knowledge graph."""

import logging
import re
from collections import Counter

import networkx as nx

from sentinelle.core.models import WeakSignal

logger = logging.getLogger(__name__)


def detect_weak_signals(graph: nx.MultiDiGraph) -> list[WeakSignal]:
    """Detect patterns and weak signals in the graph."""
    signals: list[WeakSignal] = []

    # 1. Recurring entities (mentioned by 2+ lots)
    entity_nodes = [
        n for n in graph.nodes()
        if graph.nodes[n].get("node_type") == "entity"
    ]
    for eid in entity_nodes:
        lot_connections = [
            pred for pred in graph.predecessors(eid)
            if graph.nodes[pred].get("node_type") == "lot"
        ]
        if len(lot_connections) >= 2:
            label = graph.nodes[eid].get("label", eid)
            signals.append(WeakSignal(
                signal_type="recurring_entity",
                description=f"'{label}' apparait dans {len(lot_connections)} lots",
                entities=[label],
                importance=min(1.0, len(lot_connections) / 5),
            ))

    # 2. Geographic clusters (filter generic cities with higher threshold)
    generic_cities = {"paris", "lyon", "marseille"}
    place_nodes = [
        n for n in entity_nodes
        if graph.nodes[n].get("entity_type") == "PLACE"
    ]
    # Count lot connections per place
    filtered_places: list[str] = []
    for pid in place_nodes:
        label = graph.nodes[pid].get("label", "")
        lot_connections = [
            pred for pred in graph.predecessors(pid)
            if graph.nodes[pred].get("node_type") == "lot"
        ]
        threshold = 4 if label.lower().strip() in generic_cities else 1
        if len(lot_connections) >= threshold:
            filtered_places.append(label)

    if len(filtered_places) >= 3:
        signals.append(WeakSignal(
            signal_type="geographic_cluster",
            description=(
                f"{len(filtered_places)} lieux identifies"
                " -- concentration patrimoniale potentielle"
            ),
            entities=filtered_places[:10],
            importance=min(1.0, len(filtered_places) / 10),
        ))

    lot_nodes = [
        n for n in graph.nodes()
        if graph.nodes[n].get("node_type") == "lot"
    ]

    # 3. Heritage alert -- lots mentioning protected heritage keywords
    heritage_keywords = re.compile(
        r"\b(monument\s+historique|classe(?:\s+MH)?|inscrit|abbaye|\bMH\b|"
        r"arrete[^\w]|patrimoine\s+national)\b",
        re.IGNORECASE,
    )
    heritage_lots: list[str] = []
    for lot in lot_nodes:
        data = graph.nodes[lot]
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
                f"{len(heritage_lots)} lot(s) mentionnant du patrimoine protege"
                " -- verification prioritaire recommandee"
            ),
            entities=heritage_lots,
            importance=1.0,
        ))

    # 4. Collection dispersal -- 2+ lots with same provenance
    provenance_re = re.compile(
        r"(?:collection|provenance|ancienne\s+collection)\s+([A-Z\u00c0-\u00dc][\w\s\-']{2,30})",
        re.IGNORECASE,
    )
    provenance_counter: Counter = Counter()
    provenance_lots: dict[str, list[str]] = {}
    for lot in lot_nodes:
        data = graph.nodes[lot]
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

    # 5. Archive dispersion risk -- lots containing archives/manuscripts keywords
    archive_keywords = re.compile(
        r"\b(registre\s+paroissial|manuscrit|correspondance|succession|"
        r"fonds\s+de\s+(?:la\s+)?famille|papiers\s+(?:de|du)|lettres\s+autographes|"
        r"archives\s+(?:de|du)|acte\s+notarie|livre\s+de\s+raison)\b",
        re.IGNORECASE,
    )
    archive_risk_lots: list[str] = []
    for lot in lot_nodes:
        data = graph.nodes[lot]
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
                " -- risque de dispersion de fonds coherents"
            ),
            entities=archive_risk_lots,
            importance=0.9,
        ))

    # 6. Archive gaps
    unmatched: list[str] = []
    for lot in lot_nodes:
        has_archive = any(
            graph.nodes[succ].get("node_type") == "archive"
            for succ in graph.successors(lot)
        )
        if not has_archive:
            label = graph.nodes[lot].get("label", lot)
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
