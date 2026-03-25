"""Collecteur Agent - Web scraping agent for archival documents."""

import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import structlog

from sentinelle.agents.base import BaseAgent
from sentinelle.agents.collecteur.extractors import (
    DrouotExtractor,
    InterencheresExtractor,
)
from sentinelle.agents.collecteur.schemas import ScrapedDocument, ScrapedLot
from sentinelle.core.mlx_client import MLXClient

logger = structlog.get_logger(__name__)


class CollecteurAgent(BaseAgent):
    """
    Agent Collecteur - Intelligent web scraping for auction sites.

    Monitors Interencheres and Drouot for archival documents using
    LLM-powered extraction. Produces ScrapedDocument objects ready for HTR.
    """

    def __init__(
        self,
        llm_client: MLXClient,
        config: Dict[str, Any],
    ):
        """
        Initialize Collecteur Agent.

        Args:
            llm_client: MLX LLM client for inference
            config: Agent configuration from agents.yaml
        """
        super().__init__(llm_client, config)
        self.agent_name = "Collecteur"

        # Initialize extractors from config
        collector_config = config.get("collecteur", {})
        interencheres_config = collector_config.get("interencheres", {})
        drouot_config = collector_config.get("drouot", {})

        if interencheres_config.get("enabled", False):
            self.interencheres_extractor = InterencheresExtractor(
                llm_client=llm_client,
                rate_limit=1.0 / interencheres_config.get("rate_limit", 1),
                timeout=interencheres_config.get("timeout", 30),
            )
        else:
            self.interencheres_extractor = None

        if drouot_config.get("enabled", False):
            self.drouot_extractor = DrouotExtractor(
                llm_client=llm_client,
                rate_limit=1.0 / drouot_config.get("rate_limit", 1),
                timeout=drouot_config.get("timeout", 30),
            )
        else:
            self.drouot_extractor = None

        logger.info(
            "Collecteur Agent initialized",
            interencheres_enabled=self.interencheres_extractor is not None,
            drouot_enabled=self.drouot_extractor is not None,
        )

    async def process(
        self, documents_to_scrape: Optional[List[Dict[str, Any]]] = None
    ) -> List[ScrapedDocument]:
        """
        Execute scraping workflow using ReAct loop.

        Args:
            documents_to_scrape: List of URLs/queries to scrape.
                If None, uses default sources from config.

        Returns:
            List of ScrapedDocument objects ready for HTR
        """
        if documents_to_scrape is None:
            documents_to_scrape = self._get_default_targets()

        task = f"""Scrape auction sites for archival documents.

Target URLs/Queries:
{json.dumps(documents_to_scrape, indent=2)}

Objectives:
1. Extract manuscripts, letters, historical documents from each target
2. Verify lot information is complete (title, description, images)
3. Return structured ScrapedDocument objects for further processing
4. Report any errors encountered during scraping"""

        context = {
            "documents_to_scrape": documents_to_scrape,
            "scraped_documents": [],
            "errors": [],
            "previous_observations": [],
        }

        max_iterations = self.config.get("collecteur", {}).get(
            "max_react_iterations", 5
        )
        await self._react_loop(task, context, max_iterations)

        return context.get("scraped_documents", [])

    async def _decide_action(self, context: Dict[str, Any], thought: str) -> str:
        """
        Decide next action based on LLM reasoning.

        Actions:
        - scrape_interencheres: Search Interencheres for documents
        - scrape_drouot: Search Drouot for documents
        - validate_results: Verify scraped documents
        - complete: Finish scraping
        """
        return "scrape_interencheres"  # Default first action

    async def _execute_action(
        self, action: str, context: Dict[str, Any]
    ) -> str:
        """
        Execute scraping action.

        Args:
            action: Action to execute
            context: Current context with state

        Returns:
            Observation describing results
        """
        if action == "scrape_interencheres":
            return await self._scrape_interencheres(context)
        elif action == "scrape_drouot":
            return await self._scrape_drouot(context)
        elif action == "validate_results":
            return await self._validate_results(context)
        elif action == "complete":
            return f"Scraping complete. Collected {len(context.get('scraped_documents', []))} documents."
        else:
            return f"Unknown action: {action}"

    async def _scrape_interencheres(self, context: Dict[str, Any]) -> str:
        """Scrape Interencheres for documents."""
        if self.interencheres_extractor is None:
            return "Interencheres extractor not enabled in configuration."

        try:
            targets = context.get("documents_to_scrape", [])
            collected_lots: List[ScrapedLot] = []

            for target in targets:
                if target.get("site") != "interencheres":
                    continue

                logger.info("Scraping Interencheres", target=target)

                if "keyword" in target:
                    lots = await self.interencheres_extractor.search_keyword(
                        target["keyword"]
                    )
                else:
                    lots = await self.interencheres_extractor.search_category()

                collected_lots.extend(lots)

            # Convert to ScrapedDocument objects
            scraped_docs = await self._convert_to_documents(
                collected_lots, "interencheres"
            )
            context["scraped_documents"].extend(scraped_docs)

            return f"Scraped {len(collected_lots)} lots from Interencheres, converted to {len(scraped_docs)} documents."

        except Exception as e:
            error_msg = f"Error scraping Interencheres: {str(e)}"
            logger.error(error_msg)
            context["errors"].append(error_msg)
            return error_msg

    async def _scrape_drouot(self, context: Dict[str, Any]) -> str:
        """Scrape Drouot for documents."""
        if self.drouot_extractor is None:
            return "Drouot extractor not enabled in configuration."

        try:
            targets = context.get("documents_to_scrape", [])
            collected_lots: List[ScrapedLot] = []

            for target in targets:
                if target.get("site") != "drouot":
                    continue

                logger.info("Scraping Drouot", target=target)

                if "keyword" in target:
                    lots = await self.drouot_extractor.search_keyword(
                        target["keyword"]
                    )
                else:
                    lots = await self.drouot_extractor.search_estimates()

                collected_lots.extend(lots)

            # Convert to ScrapedDocument objects
            scraped_docs = await self._convert_to_documents(
                collected_lots, "drouot"
            )
            context["scraped_documents"].extend(scraped_docs)

            return f"Scraped {len(collected_lots)} lots from Drouot, converted to {len(scraped_docs)} documents."

        except Exception as e:
            error_msg = f"Error scraping Drouot: {str(e)}"
            logger.error(error_msg)
            context["errors"].append(error_msg)
            return error_msg

    async def _validate_results(self, context: Dict[str, Any]) -> str:
        """Validate scraped documents."""
        docs = context.get("scraped_documents", [])
        if not docs:
            return "No documents to validate."

        valid_count = 0
        invalid_count = 0

        for doc in docs:
            if doc.title and doc.description and doc.image_urls:
                valid_count += 1
            else:
                invalid_count += 1
                logger.warning("Invalid document", doc_id=doc.document_id)

        return f"Validation complete: {valid_count} valid, {invalid_count} invalid documents."

    async def _convert_to_documents(
        self, lots: List[ScrapedLot], source_site: str
    ) -> List[ScrapedDocument]:
        """
        Convert ScrapedLot objects to ScrapedDocument objects.

        Args:
            lots: List of scraped lots
            source_site: Source site identifier

        Returns:
            List of ScrapedDocument objects
        """
        documents = []
        for lot in lots:
            doc_id = f"doc_{source_site}_{lot.lot_id}_{uuid.uuid4().hex[:8]}"

            doc = ScrapedDocument(
                document_id=doc_id,
                lot_id=lot.lot_id,
                title=lot.title,
                description=lot.description,
                raw_html="",  # Not captured in this simplified version
                image_urls=lot.image_urls,
                metadata={
                    "location": lot.location,
                    "date": lot.date,
                    "estimation_min": lot.estimation_min,
                    "estimation_max": lot.estimation_max,
                },
                source_url=lot.source_url,
                source_site=source_site,
                scraped_at=datetime.utcnow(),
            )

            documents.append(doc)

        return documents

    def _get_default_targets(self) -> List[Dict[str, Any]]:
        """Get default scraping targets from configuration."""
        config = self.config.get("collecteur", {})
        targets = []

        if config.get("interencheres", {}).get("enabled", False):
            targets.append(
                {
                    "site": "interencheres",
                    "category": "livres-manuscrits",
                    "description": "Interencheres books and manuscripts",
                }
            )

        if config.get("drouot", {}).get("enabled", False):
            targets.append(
                {
                    "site": "drouot",
                    "category": "livres-manuscrits",
                    "description": "Drouot books and manuscripts",
                }
            )

        return targets

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit - cleanup extractors."""
        if self.interencheres_extractor:
            await self.interencheres_extractor._close_session()
        if self.drouot_extractor:
            await self.drouot_extractor._close_session()
