"""Named Entity Recognition extractors using spaCy and LLM."""

import asyncio
import json
import re
from typing import List, Optional

import spacy
import structlog

from sentinelle.agents.ner.cidoc import CIDOCMapper, MappedEntity
from sentinelle.core.mlx_client import MLXClient
from sentinelle.core.state import Entity

logger = structlog.get_logger(__name__)


class SpacyNERExtractor:
    """Extract named entities using spaCy French NER model."""

    def __init__(self, model_name: str = "fr_core_news_lg"):
        """
        Initialize spaCy NER extractor.

        Args:
            model_name: spaCy model identifier (French)
        """
        self.model_name = model_name
        self.nlp = None

    async def load_model(self) -> None:
        """Load spaCy model."""
        logger.info("Loading spaCy model", model=self.model_name)
        try:
            self.nlp = await asyncio.to_thread(spacy.load, self.model_name)
            logger.info("spaCy model loaded successfully")
        except OSError:
            logger.error(f"Model {self.model_name} not found. Installing...")
            import subprocess

            await asyncio.to_thread(
                subprocess.check_call,
                ["python", "-m", "spacy", "download", self.model_name],
            )
            self.nlp = await asyncio.to_thread(spacy.load, self.model_name)

    async def extract(self, text: str, confidence_threshold: float = 0.0) -> List[Entity]:
        """
        Extract named entities from text using spaCy.

        Args:
            text: Input text to process
            confidence_threshold: Minimum confidence score to include

        Returns:
            List of Entity objects
        """
        if self.nlp is None:
            raise RuntimeError("Model not loaded. Call load_model() first.")

        logger.info("Extracting entities from text", text_length=len(text))

        try:
            doc = await asyncio.to_thread(self.nlp, text)

            entities = []
            for ent in doc.ents:
                # Map spaCy entity types to our types
                entity_type = self._map_spacy_type(ent.label_)

                entity = Entity(
                    text=ent.text,
                    type=entity_type,
                    start_char=ent.start_char,
                    end_char=ent.end_char,
                    confidence=0.85,  # spaCy doesn't provide per-entity confidence
                    cidoc_class=None,  # To be filled by CIDOCMapper
                )
                entities.append(entity)

            logger.info("Extracted entities", count=len(entities))
            return entities

        except Exception as e:
            logger.error("Error extracting entities", error=str(e))
            return []

    def _map_spacy_type(self, spacy_label: str) -> str:
        """
        Map spaCy entity types to our entity types.

        Args:
            spacy_label: spaCy entity label (e.g., PERSON, LOC, ORG)

        Returns:
            Mapped entity type
        """
        mapping = {
            "PER": "PERSON",
            "LOC": "PLACE",
            "ORG": "ORG",
            "MISC": "ARTIFACT",
        }
        return mapping.get(spacy_label, "ARTIFACT")


class LLMNERDisambiguator:
    """Use LLM to disambiguate and verify NER results."""

    def __init__(self, llm_client: MLXClient):
        """
        Initialize LLM disambiguator.

        Args:
            llm_client: MLX LLM client
        """
        self.llm = llm_client

    async def disambiguate(
        self, text: str, entity: Entity, context_chars: int = 100
    ) -> Optional[Entity]:
        """
        Use LLM to verify and disambiguate entity type.

        Args:
            text: Full document text
            entity: Entity to disambiguate
            context_chars: Characters of context on each side

        Returns:
            Updated Entity with verified confidence, or None if rejected
        """
        # Extract context around entity
        start = max(0, entity.start_char - context_chars)
        end = min(len(text), entity.end_char + context_chars)
        context = text[start:end]

        prompt = f"""Verify the entity type and importance of this text fragment.

Full context:
{context}

Entity in question: "{entity.text}"
Current classification: {entity.type}

Determine:
1. Is this classification correct?
2. How confident are you (0.0-1.0)?
3. Should this entity be included?

Respond with JSON:
{{
  "correct": true|false,
  "confidence": 0.0-1.0,
  "should_include": true|false,
  "reasoning": "brief explanation"
}}"""

        try:
            result = await asyncio.to_thread(
                self.llm.generate,
                prompt,
                max_tokens=200,
                temperature=0.3,
            )

            # Parse JSON response
            match = re.search(r"\{.*\}", result, re.DOTALL)
            if match:
                data = json.loads(match.group(0))
                if data.get("should_include", True):
                    entity.confidence = data.get("confidence", entity.confidence)
                    return entity

            return None

        except Exception as e:
            logger.warning(
                "Error disambiguating entity",
                entity=entity.text,
                error=str(e),
            )
            return entity  # Return original if LLM fails


class HybridNERExtractor:
    """Combine spaCy NER with LLM disambiguation."""

    def __init__(
        self,
        llm_client: MLXClient,
        spacy_model: str = "fr_core_news_lg",
        use_llm_verification: bool = True,
        confidence_threshold: float = 0.7,
    ):
        """
        Initialize hybrid NER extractor.

        Args:
            llm_client: MLX LLM client
            spacy_model: spaCy model name
            use_llm_verification: Whether to use LLM for disambiguation
            confidence_threshold: Minimum confidence to include entities
        """
        self.spacy_extractor = SpacyNERExtractor(spacy_model)
        self.llm_disambiguator = LLMNERDisambiguator(llm_client)
        self.use_llm_verification = use_llm_verification
        self.confidence_threshold = confidence_threshold
        self.cidoc_mapper = CIDOCMapper()

    async def load_models(self) -> None:
        """Load spaCy model."""
        await self.spacy_extractor.load_model()

    async def extract_and_map(
        self, text: str
    ) -> tuple[List[Entity], List[MappedEntity]]:
        """
        Extract entities with spaCy and map to CIDOC-CRM.

        Args:
            text: Input text

        Returns:
            Tuple of (raw Entity list, CIDOC-mapped Entity list)
        """
        if self.spacy_extractor.nlp is None:
            await self.load_models()

        # Extract with spaCy
        raw_entities = await self.spacy_extractor.extract(text)
        logger.info("Extracted raw entities", count=len(raw_entities))

        # Optional: Disambiguate with LLM
        if self.use_llm_verification:
            verified_entities = []
            for entity in raw_entities:
                verified = await self.llm_disambiguator.disambiguate(text, entity)
                if verified and verified.confidence >= self.confidence_threshold:
                    verified_entities.append(verified)
            raw_entities = verified_entities
            logger.info("Verified entities", count=len(raw_entities))

        # Map to CIDOC-CRM
        mapped_entities = [
            self.cidoc_mapper.map_entity(
                entity.text,
                entity.type,
                entity.confidence,
                entity.start_char,
                entity.end_char,
            )
            for entity in raw_entities
        ]

        logger.info("Mapped entities to CIDOC-CRM", count=len(mapped_entities))

        return raw_entities, mapped_entities

    async def extract_relationships(
        self,
        text: str,
        entities: List[MappedEntity],
        max_distance: int = 200,
    ) -> List:
        """
        Extract relationships between entities.

        Args:
            text: Document text
            entities: Mapped entities
            max_distance: Max character distance for relationships

        Returns:
            List of relationship triples
        """
        relationships = self.cidoc_mapper.infer_relationships(
            entities, text, max_distance
        )
        logger.info("Extracted relationships", count=len(relationships))
        return relationships
