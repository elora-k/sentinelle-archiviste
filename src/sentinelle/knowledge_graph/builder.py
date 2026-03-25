"""Knowledge graph construction from archival data."""

from typing import Dict, List, Optional, Set

import networkx as nx
import structlog

from sentinelle.core.state import NERResult, ReconciliationMatch

logger = structlog.get_logger(__name__)


class KnowledgeGraphBuilder:
    """Build NetworkX knowledge graphs from NER and reconciliation results."""

    def __init__(self):
        """Initialize knowledge graph builder."""
        self.graph = nx.MultiDiGraph()
        self.nodes: Dict[str, Dict] = {}
        self.edges: List[Dict] = []
        self.weak_signals: Dict = {
            "recurring_entities": [],
            "geographic_clusters": [],
            "archive_gaps": [],
        }

    def add_document_nodes(
        self,
        document_ids: List[str],
        titles: Optional[List[str]] = None,
    ) -> None:
        """
        Add document nodes to graph.

        Args:
            document_ids: List of document IDs
            titles: Optional list of document titles
        """
        for i, doc_id in enumerate(document_ids):
            title = titles[i] if titles and i < len(titles) else doc_id
            self.graph.add_node(
                doc_id,
                node_type="document",
                label=title,
                color="lightblue",
                size=30,
            )
            self.nodes[doc_id] = {
                "type": "document",
                "label": title,
                "color": "lightblue",
            }

        logger.info("Added document nodes", count=len(document_ids))

    def add_entity_nodes(self, ner_results: List[NERResult]) -> None:
        """
        Add entity nodes from NER results.

        Args:
            ner_results: List of NERResult objects
        """
        entity_set: Set[str] = set()

        for ner_result in ner_results:
            for entity in ner_result.entities:
                entity_id = f"entity_{entity.text.lower().replace(' ', '_')}"

                if entity_id not in entity_set:
                    # Color by entity type
                    color_map = {
                        "PERSON": "lightyellow",
                        "PLACE": "lightgreen",
                        "ORG": "lightcoral",
                        "EVENT": "plum",
                        "DATE": "lightgray",
                        "ARTIFACT": "wheat",
                    }

                    color = color_map.get(entity.type, "lightgray")

                    self.graph.add_node(
                        entity_id,
                        node_type="entity",
                        label=entity.text,
                        entity_type=entity.type,
                        cidoc_class=entity.cidoc_class,
                        confidence=entity.confidence,
                        color=color,
                        size=25,
                    )

                    self.nodes[entity_id] = {
                        "type": "entity",
                        "label": entity.text,
                        "entity_type": entity.type,
                        "cidoc_class": entity.cidoc_class,
                        "confidence": entity.confidence,
                        "color": color,
                    }

                    entity_set.add(entity_id)

        logger.info("Added entity nodes", count=len(entity_set))

    def add_archive_nodes(self, matches: List[ReconciliationMatch]) -> None:
        """
        Add archive record nodes from reconciliation matches.

        Args:
            matches: List of ReconciliationMatch objects
        """
        archive_set: Set[str] = set()

        for match in matches:
            archive_id = f"archive_{match.archive_name}_{match.archive_title.lower().replace(' ', '_')}"

            if archive_id not in archive_set:
                self.graph.add_node(
                    archive_id,
                    node_type="archive",
                    label=match.archive_title,
                    archive_name=match.archive_name,
                    ark_id=match.ark_id,
                    match_score=match.match_score,
                    color="lightgreen",
                    size=25,
                )

                self.nodes[archive_id] = {
                    "type": "archive",
                    "label": match.archive_title,
                    "archive_name": match.archive_name,
                    "ark_id": match.ark_id,
                    "match_score": match.match_score,
                    "color": "lightgreen",
                }

                archive_set.add(archive_id)

        logger.info("Added archive nodes", count=len(archive_set))

    def link_entities_to_documents(
        self,
        ner_results: List[NERResult],
    ) -> None:
        """
        Add edges linking entities to documents.

        Args:
            ner_results: List of NERResult objects
        """
        edge_count = 0

        for ner_result in ner_results:
            doc_id = ner_result.document_id

            for entity in ner_result.entities:
                entity_id = f"entity_{entity.text.lower().replace(' ', '_')}"

                # Add edge from document to entity with confidence
                self.graph.add_edge(
                    doc_id,
                    entity_id,
                    relationship="mentions",
                    confidence=entity.confidence,
                    weight=entity.confidence,
                )

                self.edges.append(
                    {
                        "source": doc_id,
                        "target": entity_id,
                        "relationship": "mentions",
                        "confidence": entity.confidence,
                    }
                )

                edge_count += 1

        logger.info("Linked entities to documents", count=edge_count)

    def link_documents_to_archives(
        self,
        document_ids: List[str],
        matches: List[ReconciliationMatch],
    ) -> None:
        """
        Add edges linking documents to archive records.

        Args:
            document_ids: List of document IDs
            matches: List of ReconciliationMatch objects
        """
        edge_count = 0

        for match in matches:
            # Find matching document (simplified: use first document)
            doc_id = document_ids[0] if document_ids else "unknown"
            archive_id = f"archive_{match.archive_name}_{match.archive_title.lower().replace(' ', '_')}"

            self.graph.add_edge(
                doc_id,
                archive_id,
                relationship="matches_archive",
                confidence=match.match_score,
                ark_id=match.ark_id,
                weight=match.match_score,
            )

            self.edges.append(
                {
                    "source": doc_id,
                    "target": archive_id,
                    "relationship": "matches_archive",
                    "confidence": match.match_score,
                    "ark_id": match.ark_id,
                }
            )

            edge_count += 1

        logger.info("Linked documents to archives", count=edge_count)

    def link_entities(self, ner_results: List[NERResult]) -> None:
        """
        Add edges between entities based on CIDOC-CRM relationships.

        Args:
            ner_results: List of NERResult objects with cidoc_triples
        """
        edge_count = 0

        for ner_result in ner_results:
            for triple in ner_result.cidoc_triples:
                subject = f"entity_{triple.get('subject', '').lower().replace(' ', '_')}"
                obj = f"entity_{triple.get('object', '').lower().replace(' ', '_')}"
                predicate = triple.get("predicate", "related_to")
                confidence = triple.get("confidence", 0.5)

                if subject in self.graph.nodes and obj in self.graph.nodes:
                    self.graph.add_edge(
                        subject,
                        obj,
                        relationship=predicate,
                        confidence=confidence,
                        weight=confidence,
                    )

                    self.edges.append(
                        {
                            "source": subject,
                            "target": obj,
                            "relationship": predicate,
                            "confidence": confidence,
                        }
                    )

                    edge_count += 1

        logger.info("Linked entities via CIDOC-CRM", count=edge_count)

    def detect_weak_signals(self) -> None:
        """
        Detect weak signals in the graph:
        - Recurring entities (mentioned in multiple documents)
        - Geographic clusters (multiple places mentioned together)
        - Archive gaps (documents without matches)
        """
        logger.info("Detecting weak signals")

        # Detect recurring entities
        entity_doc_count: Dict[str, int] = {}
        for node in self.graph.nodes():
            if self.graph.nodes[node].get("node_type") == "entity":
                doc_count = sum(
                    1
                    for pred in self.graph.predecessors(node)
                    if self.graph.nodes[pred].get("node_type") == "document"
                )
                if doc_count >= 3:  # Threshold: mentioned in 3+ documents
                    entity_doc_count[node] = doc_count

        self.weak_signals["recurring_entities"] = entity_doc_count
        logger.info(
            "Found recurring entities",
            count=len(entity_doc_count),
        )

        # Detect geographic clusters
        places = [
            n for n in self.graph.nodes()
            if self.graph.nodes[n].get("entity_type") == "PLACE"
        ]
        if places:
            self.weak_signals["geographic_clusters"] = places

        # Detect archive gaps
        documents_with_matches = set()
        for edge in self.graph.edges():
            if (
                self.graph.nodes[edge[0]].get("node_type") == "document"
                and self.graph.nodes[edge[1]].get("node_type") == "archive"
            ):
                documents_with_matches.add(edge[0])

        all_documents = [
            n for n in self.graph.nodes()
            if self.graph.nodes[n].get("node_type") == "document"
        ]
        documents_without_matches = [d for d in all_documents if d not in documents_with_matches]
        self.weak_signals["archive_gaps"] = documents_without_matches

        logger.info(
            "Archive gap analysis",
            without_matches=len(documents_without_matches),
            total_documents=len(all_documents),
        )

    def build(
        self,
        ner_results: List[NERResult],
        reconciliation_matches: List[ReconciliationMatch],
        document_ids: Optional[List[str]] = None,
    ) -> nx.MultiDiGraph:
        """
        Build complete knowledge graph.

        Args:
            ner_results: List of NERResult objects
            reconciliation_matches: List of ReconciliationMatch objects
            document_ids: Optional list of document IDs

        Returns:
            Constructed NetworkX MultiDiGraph
        """
        if not document_ids:
            document_ids = list(set(r.document_id for r in ner_results))

        logger.info("Building knowledge graph", documents=len(document_ids))

        # Add all nodes
        self.add_document_nodes(document_ids)
        self.add_entity_nodes(ner_results)
        self.add_archive_nodes(reconciliation_matches)

        # Add all edges
        self.link_entities_to_documents(ner_results)
        self.link_documents_to_archives(document_ids, reconciliation_matches)
        self.link_entities(ner_results)

        # Detect patterns
        self.detect_weak_signals()

        logger.info(
            "Knowledge graph built",
            nodes=self.graph.number_of_nodes(),
            edges=self.graph.number_of_edges(),
        )

        return self.graph

    def export_data(self) -> Dict:
        """
        Export graph data for visualization or analysis.

        Returns:
            Dictionary with nodes, edges, and weak signals
        """
        return {
            "nodes": list(self.nodes.values()),
            "edges": self.edges,
            "weak_signals": self.weak_signals,
            "graph_stats": {
                "num_nodes": self.graph.number_of_nodes(),
                "num_edges": self.graph.number_of_edges(),
                "node_types": {
                    "documents": sum(
                        1 for n in self.graph.nodes()
                        if self.graph.nodes[n].get("node_type") == "document"
                    ),
                    "entities": sum(
                        1 for n in self.graph.nodes()
                        if self.graph.nodes[n].get("node_type") == "entity"
                    ),
                    "archives": sum(
                        1 for n in self.graph.nodes()
                        if self.graph.nodes[n].get("node_type") == "archive"
                    ),
                },
            },
        }
