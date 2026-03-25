"""NER Agent - Named Entity Recognition with CIDOC-CRM mapping."""

import json
from typing import Any, Dict, List, Optional

import structlog

from sentinelle.agents.base import BaseAgent
from sentinelle.agents.ner.extractors import HybridNERExtractor
from sentinelle.core.mlx_client import MLXClient
from sentinelle.core.state import Entity, NERResult

logger = structlog.get_logger(__name__)


class NERAgent(BaseAgent):
    """
    Agent NER - Named Entity Recognition and CIDOC-CRM Mapping.

    Extracts entities from transcribed text and maps them to cultural
    heritage ontology (CIDOC-CRM) with relationship inference.
    """

    def __init__(
        self,
        llm_client: MLXClient,
        config: Dict[str, Any],
    ):
        """
        Initialize NER Agent.

        Args:
            llm_client: MLX LLM client
            config: Agent configuration from agents.yaml
        """
        super().__init__(llm_client, config)
        self.agent_name = "NER"

        # Initialize hybrid NER extractor
        ner_config = config.get("ner", {})
        self.extractor = HybridNERExtractor(
            llm_client=llm_client,
            spacy_model=ner_config.get("spacy_model", "fr_core_news_lg"),
            use_llm_verification=True,
            confidence_threshold=ner_config.get("confidence_threshold", 0.7),
        )
        self.confidence_threshold = ner_config.get("confidence_threshold", 0.7)

        logger.info(
            "NER Agent initialized",
            spacy_model=ner_config.get("spacy_model"),
            threshold=self.confidence_threshold,
        )

    async def load_models(self) -> None:
        """Load spaCy model."""
        await self.extractor.load_models()

    async def process(self, htr_results: List[Any]) -> List[NERResult]:
        """
        Execute NER workflow using ReAct loop.

        Args:
            htr_results: List of HTRResult objects from HTR Agent

        Returns:
            List of NERResult objects ready for reconciliation
        """
        # Load models if not already loaded
        if self.extractor.spacy_extractor.nlp is None:
            await self.load_models()

        task = f"""Extract named entities from {len(htr_results)} transcribed documents and map to CIDOC-CRM ontology.

Documents to process:
{json.dumps([{'id': getattr(r, 'document_id', 'unknown'), 'text_length': len(getattr(r, 'transcription', ''))} for r in htr_results[:3]], indent=2)}

Objectives:
1. Extract entities (PERSON, PLACE, ORG, EVENT, DATE, ARTIFACT) from each transcription
2. Map entities to CIDOC-CRM classes (E21_Person, E53_Place, E52_Time-Span, etc.)
3. Infer relationships between entities using CIDOC properties
4. Return NER results ready for reconciliation with public archives"""

        context = {
            "documents": htr_results,
            "ner_results": [],
            "errors": [],
            "previous_observations": [],
        }

        max_iterations = self.config.get("ner", {}).get("max_react_iterations", 4)
        await self._react_loop(task, context, max_iterations)

        return context.get("ner_results", [])

    async def _decide_action(self, context: Dict[str, Any], thought: str) -> str:
        """Decide next NER action."""
        documents_processed = len(context.get("ner_results", []))
        total_documents = len(context.get("documents", []))

        if documents_processed < total_documents:
            return "extract_entities"
        else:
            return "complete"

    async def _execute_action(
        self, action: str, context: Dict[str, Any]
    ) -> str:
        """Execute NER action."""
        if action == "extract_entities":
            return await self._extract_entities(context)
        elif action == "complete":
            return f"NER complete. Processed {len(context.get('ner_results', []))} documents."
        else:
            return f"Unknown action: {action}"

    async def _extract_entities(self, context: Dict[str, Any]) -> str:
        """Extract entities from all documents."""
        try:
            documents = context.get("documents", [])
            logger.info("Starting entity extraction", num_documents=len(documents))

            for doc in documents:
                # Get transcription text
                text = getattr(doc, "transcription", None)
                if not text:
                    logger.warning("No transcription found", doc_id=getattr(doc, "document_id", "unknown"))
                    continue

                ner_result = await self._extract_document_entities(doc, text)
                if ner_result:
                    context["ner_results"].append(ner_result)

            return f"Extracted entities from {len(context.get('ner_results', []))} documents."

        except Exception as e:
            error_msg = f"Error extracting entities: {str(e)}"
            logger.error(error_msg)
            context["errors"].append(error_msg)
            return error_msg

    async def _extract_document_entities(
        self, document: Any, text: str
    ) -> Optional[NERResult]:
        """
        Extract entities from a single document transcription.

        Args:
            document: HTRResult or document object with document_id
            text: Transcribed text to process

        Returns:
            NERResult object or None if processing fails
        """
        try:
            doc_id = getattr(document, "document_id", "unknown")
            logger.info("Extracting entities", doc_id=doc_id, text_length=len(text))

            # Extract with spaCy and CIDOC mapping
            raw_entities, mapped_entities = await self.extractor.extract_and_map(text)

            if not raw_entities:
                logger.info("No entities found", doc_id=doc_id)
                return None

            # Extract relationships
            relationships = await self.extractor.extract_relationships(
                text, mapped_entities
            )

            # Build CIDOC triples
            cidoc_triples = [r.to_dict() for r in relationships]

            # Convert to Entity objects for state
            entities = []
            for entity in raw_entities:
                entities.append(
                    Entity(
                        text=entity.text,
                        type=entity.type,
                        start_char=entity.start_char,
                        end_char=entity.end_char,
                        confidence=entity.confidence,
                        cidoc_class=None,  # Will be added during mapping
                    )
                )

            # Create NERResult
            result = NERResult(
                document_id=doc_id,
                entities=entities,
                cidoc_triples=cidoc_triples,
                num_entities=len(raw_entities),
                needs_review=any(e.confidence < self.confidence_threshold for e in raw_entities),
                human_corrected=False,
            )

            logger.info(
                "Document entities extracted",
                doc_id=doc_id,
                entities=len(raw_entities),
                relationships=len(relationships),
                needs_review=result.needs_review,
            )

            return result

        except Exception as e:
            logger.error(
                "Error extracting document entities",
                doc_id=getattr(document, "document_id", "unknown"),
                error=str(e),
            )
            return None
