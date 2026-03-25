"""Reconciliation Agent - Archive matching with Gallica and FranceArchives."""

import json
from typing import Any, Dict, List, Optional

import structlog

from sentinelle.agents.base import BaseAgent
from sentinelle.agents.reconciliation.francearchives import (
    FranceArchivesReconciler,
)
from sentinelle.agents.reconciliation.gallica import GallicaReconciler
from sentinelle.core.mlx_client import MLXClient
from sentinelle.core.state import ReconciliationMatch

logger = structlog.get_logger(__name__)


class ReconciliationAgent(BaseAgent):
    """
    Agent Réconciliation - Archive matching and document discovery.

    Searches public archives (Gallica, FranceArchives) to find concordances
    with collected documents. Enables archivist to discover complementary
    holdings and link disparate resources.
    """

    def __init__(
        self,
        llm_client: MLXClient,
        config: Dict[str, Any],
    ):
        """
        Initialize Reconciliation Agent.

        Args:
            llm_client: MLX LLM client
            config: Agent configuration from agents.yaml
        """
        super().__init__(llm_client, config)
        self.agent_name = "Reconciliation"

        # Initialize reconcilers
        recon_config = config.get("reconciliation", {})
        self.gallica_enabled = recon_config.get("gallica", {}).get("enabled", True)
        self.francearchives_enabled = recon_config.get("francearchives", {}).get(
            "enabled", False
        )
        self.match_threshold = recon_config.get("match_threshold", 0.8)

        if self.gallica_enabled:
            self.gallica_reconciler = GallicaReconciler()
        else:
            self.gallica_reconciler = None

        if self.francearchives_enabled:
            self.francearchives_reconciler = FranceArchivesReconciler()
        else:
            self.francearchives_reconciler = None

        logger.info(
            "Reconciliation Agent initialized",
            gallica_enabled=self.gallica_enabled,
            francearchives_enabled=self.francearchives_enabled,
            threshold=self.match_threshold,
        )

    async def process(self, ner_results: List[Any]) -> List[ReconciliationMatch]:
        """
        Execute reconciliation workflow using ReAct loop.

        Args:
            ner_results: List of NERResult objects from NER Agent

        Returns:
            List of ReconciliationMatch objects
        """
        task = f"""Match {len(ner_results)} documents against public archives.

Documents to reconcile:
{json.dumps([{'id': getattr(r, 'document_id', 'unknown'), 'entities': getattr(r, 'num_entities', 0)} for r in ner_results[:3]], indent=2)}

Objectives:
1. Search Gallica (BnF digital library) for matching documents
2. Optionally search FranceArchives for regional holdings
3. Score matches based on title/creator overlap
4. Return reconciliation matches with ARK identifiers and confidence scores"""

        context = {
            "documents": ner_results,
            "matches": [],
            "errors": [],
            "previous_observations": [],
        }

        max_iterations = self.config.get("reconciliation", {}).get(
            "max_react_iterations", 3
        )
        await self._react_loop(task, context, max_iterations)

        return context.get("matches", [])

    async def _decide_action(self, context: Dict[str, Any], thought: str) -> str:
        """Decide next reconciliation action."""
        documents_processed = len(context.get("matches", []))
        total_documents = len(context.get("documents", []))

        if documents_processed < total_documents:
            return "reconcile_documents"
        else:
            return "complete"

    async def _execute_action(
        self, action: str, context: Dict[str, Any]
    ) -> str:
        """Execute reconciliation action."""
        if action == "reconcile_documents":
            return await self._reconcile_documents(context)
        elif action == "complete":
            return f"Reconciliation complete. Found {len(context.get('matches', []))} matches."
        else:
            return f"Unknown action: {action}"

    async def _reconcile_documents(self, context: Dict[str, Any]) -> str:
        """Reconcile all documents against public archives."""
        try:
            documents = context.get("documents", [])
            logger.info("Starting document reconciliation", num_documents=len(documents))

            for doc in documents:
                matches = await self._reconcile_document(doc)
                context["matches"].extend(matches)

            return f"Reconciled {len(documents)} documents, found {len(context.get('matches', []))} matches above threshold."

        except Exception as e:
            error_msg = f"Error reconciling documents: {str(e)}"
            logger.error(error_msg)
            context["errors"].append(error_msg)
            return error_msg

    async def _reconcile_document(self, ner_result: Any) -> List[ReconciliationMatch]:
        """
        Reconcile a single document against public archives.

        Args:
            ner_result: NERResult object with extracted entities

        Returns:
            List of ReconciliationMatch objects
        """
        try:
            doc_id = getattr(ner_result, "document_id", "unknown")
            logger.info("Reconciling document", doc_id=doc_id)

            # Extract title and creators from NER results
            entities = getattr(ner_result, "entities", [])
            persons = [e.text for e in entities if e.type == "PERSON"]
            places = [e.text for e in entities if e.type == "PLACE"]

            # Use first person as assumed creator
            creators = persons[:2] if persons else []

            # For simplicity, use document title if available
            # In full implementation, would reconstruct from HTR results
            title = f"Document {doc_id}"  # Placeholder

            matches = []

            # Search Gallica
            if self.gallica_enabled and self.gallica_reconciler:
                gallica_matches = await self.gallica_reconciler.reconcile_document(
                    title, creators, min_confidence=self.match_threshold
                )
                matches.extend(gallica_matches)

            # Search FranceArchives
            if self.francearchives_enabled and self.francearchives_reconciler:
                fa_matches = await self.francearchives_reconciler.reconcile_document(
                    title, creators, min_confidence=self.match_threshold
                )
                matches.extend(fa_matches)

            logger.info(
                "Document reconciliation complete",
                doc_id=doc_id,
                matches=len(matches),
            )

            return matches

        except Exception as e:
            logger.error(
                "Error reconciling document",
                doc_id=getattr(ner_result, "document_id", "unknown"),
                error=str(e),
            )
            return []

    async def close(self) -> None:
        """Close client sessions."""
        if self.gallica_reconciler:
            await self.gallica_reconciler.close()
        if self.francearchives_reconciler:
            await self.francearchives_reconciler.close()

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
