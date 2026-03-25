"""CIDOC-CRM ontology mapping for semantic entity representation."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

import structlog

logger = structlog.get_logger(__name__)


class CIDOCClass(str, Enum):
    """CIDOC-CRM classes for entity typing."""

    E21_PERSON = "E21_Person"
    E53_PLACE = "E53_Place"
    E74_GROUP = "E74_Group"
    E5_EVENT = "E5_Event"
    E52_TIMESPAN = "E52_Time-Span"
    E22_OBJECT = "E22_Human-Made_Object"
    E31_DOCUMENT = "E31_Document"


class CIDOCProperty(str, Enum):
    """CIDOC-CRM properties for relationships."""

    P1_IDENTIFIED_BY = "P1_is_identified_by"
    P53_HAS_LOCATION = "P53_has_former_or_current_location"
    P4_HAS_TIMESPAN = "P4_has_time-span"
    P11_PARTICIPATED = "P11_had_participant"
    P108_PRODUCED = "P108_has_produced"
    P52_OWNER = "P52_has_current_owner"
    P2_HAS_TYPE = "P2_has_type"


@dataclass
class CIDOCTriple:
    """RDF-like triple in CIDOC-CRM."""

    subject: str  # Entity identifier or URI
    subject_cidoc_class: CIDOCClass
    predicate: CIDOCProperty
    object: str  # Target entity or value
    object_cidoc_class: Optional[CIDOCClass] = None
    confidence: float = 1.0

    def to_dict(self) -> Dict:
        """Convert to dictionary representation."""
        return {
            "subject": self.subject,
            "subject_class": self.subject_cidoc_class.value,
            "predicate": self.predicate.value,
            "object": self.object,
            "object_class": self.object_cidoc_class.value
            if self.object_cidoc_class
            else None,
            "confidence": self.confidence,
        }


@dataclass
class MappedEntity:
    """Entity mapped to CIDOC-CRM classes and properties."""

    text: str  # Original entity text
    entity_type: str  # NER type (PERSON, PLACE, ORG, EVENT, DATE, ARTIFACT)
    cidoc_class: CIDOCClass
    preferred_label: str  # Standardized name/identifier
    alternative_labels: List[str] = field(default_factory=list)
    confidence: float = 1.0
    start_char: int = 0
    end_char: int = 0

    def to_dict(self) -> Dict:
        """Convert to dictionary representation."""
        return {
            "text": self.text,
            "entity_type": self.entity_type,
            "cidoc_class": self.cidoc_class.value,
            "preferred_label": self.preferred_label,
            "alternative_labels": self.alternative_labels,
            "confidence": self.confidence,
            "start_char": self.start_char,
            "end_char": self.end_char,
        }


class CIDOCMapper:
    """Map NER entities to CIDOC-CRM ontology."""

    # Default mappings from NER types to CIDOC classes
    DEFAULT_ENTITY_MAPPINGS = {
        "PERSON": CIDOCClass.E21_PERSON,
        "PLACE": CIDOCClass.E53_PLACE,
        "ORG": CIDOCClass.E74_GROUP,
        "EVENT": CIDOCClass.E5_EVENT,
        "DATE": CIDOCClass.E52_TIMESPAN,
        "ARTIFACT": CIDOCClass.E22_OBJECT,
    }

    # Properties for common relationships
    RELATIONSHIP_PATTERNS = {
        ("PERSON", "PLACE"): CIDOCProperty.P53_HAS_LOCATION,
        ("PERSON", "DATE"): CIDOCProperty.P4_HAS_TIMESPAN,
        ("EVENT", "PLACE"): CIDOCProperty.P53_HAS_LOCATION,
        ("EVENT", "DATE"): CIDOCProperty.P4_HAS_TIMESPAN,
        ("EVENT", "PERSON"): CIDOCProperty.P11_PARTICIPATED,
        ("PERSON", "ARTIFACT"): CIDOCProperty.P108_PRODUCED,
    }

    def __init__(self, custom_mappings: Optional[Dict[str, CIDOCClass]] = None):
        """
        Initialize CIDOC mapper.

        Args:
            custom_mappings: Override default entity type mappings
        """
        self.entity_mappings = self.DEFAULT_ENTITY_MAPPINGS.copy()
        if custom_mappings:
            self.entity_mappings.update(custom_mappings)

        logger.info("CIDOC Mapper initialized", mappings=len(self.entity_mappings))

    def map_entity(
        self,
        entity_text: str,
        entity_type: str,
        confidence: float = 1.0,
        start_char: int = 0,
        end_char: int = 0,
    ) -> MappedEntity:
        """
        Map a single NER entity to CIDOC-CRM.

        Args:
            entity_text: Recognized entity text
            entity_type: NER entity type (PERSON, PLACE, ORG, EVENT, DATE, ARTIFACT)
            confidence: Confidence score from NER model
            start_char: Character position in document
            end_char: Character position in document

        Returns:
            MappedEntity with CIDOC class and metadata
        """
        # Get CIDOC class
        cidoc_class = self.entity_mappings.get(
            entity_type, CIDOCClass.E22_OBJECT
        )

        # Standardize label (remove accents, normalize whitespace)
        preferred_label = self._normalize_label(entity_text)

        # Generate alternative labels (variations)
        alternatives = self._generate_alternatives(entity_text)

        logger.debug(
            "Mapped entity",
            text=entity_text,
            type=entity_type,
            cidoc_class=cidoc_class.value,
        )

        return MappedEntity(
            text=entity_text,
            entity_type=entity_type,
            cidoc_class=cidoc_class,
            preferred_label=preferred_label,
            alternative_labels=alternatives,
            confidence=confidence,
            start_char=start_char,
            end_char=end_char,
        )

    def infer_relationships(
        self,
        entities: List[MappedEntity],
        document_text: str,
        max_distance_chars: int = 200,
    ) -> List[CIDOCTriple]:
        """
        Infer relationships between entities based on proximity and type patterns.

        Args:
            entities: List of MappedEntity objects
            document_text: Full document text for context
            max_distance_chars: Max character distance to consider related

        Returns:
            List of CIDOCTriple relationships
        """
        triples = []

        # For each pair of entities, check if they might be related
        for i, entity1 in enumerate(entities):
            for entity2 in entities[i + 1 :]:
                # Check if entities are close enough in document
                distance = min(
                    abs(entity1.end_char - entity2.start_char),
                    abs(entity2.end_char - entity1.start_char),
                )

                if distance > max_distance_chars:
                    continue

                # Check if relationship pattern exists
                pattern = (entity1.entity_type, entity2.entity_type)
                if pattern in self.RELATIONSHIP_PATTERNS:
                    predicate = self.RELATIONSHIP_PATTERNS[pattern]
                    confidence = 1.0 - (distance / max_distance_chars)  # Higher confidence if closer

                    triple = CIDOCTriple(
                        subject=entity1.preferred_label,
                        subject_cidoc_class=entity1.cidoc_class,
                        predicate=predicate,
                        object=entity2.preferred_label,
                        object_cidoc_class=entity2.cidoc_class,
                        confidence=confidence,
                    )
                    triples.append(triple)
                    logger.debug(
                        "Inferred relationship",
                        subject=entity1.text,
                        predicate=predicate.value,
                        object=entity2.text,
                        confidence=confidence,
                    )

        return triples

    def build_knowledge_triples(
        self, entities: List[MappedEntity], relationships: List[CIDOCTriple]
    ) -> Dict[str, List]:
        """
        Build complete knowledge representation with entities and relationships.

        Args:
            entities: List of MappedEntity objects
            relationships: List of CIDOCTriple relationships

        Returns:
            Dictionary with 'entities' and 'relationships' keys
        """
        return {
            "entities": [e.to_dict() for e in entities],
            "relationships": [r.to_dict() for r in relationships],
        }

    def _normalize_label(self, text: str) -> str:
        """Normalize entity text to standardized label."""
        # Remove extra whitespace
        text = " ".join(text.split())
        # Convert to title case (for persons, places)
        return text.title()

    def _generate_alternatives(self, text: str) -> List[str]:
        """Generate alternative forms of entity name."""
        alternatives = []

        # Handle common name patterns
        if "," in text:
            # Reverse "Smith, John" to "John Smith"
            parts = text.split(",")
            if len(parts) == 2:
                alternatives.append(f"{parts[1].strip()} {parts[0].strip()}")

        # Store abbreviations for names
        words = text.split()
        if len(words) > 1:
            # "Victor Hugo" -> "V. Hugo", "V.H."
            initials = "".join(w[0] + "." for w in words[:-1]) + " " + words[-1]
            alternatives.append(initials)

        return alternatives

    @staticmethod
    def create_uri(entity_text: str, cidoc_class: CIDOCClass) -> str:
        """
        Create a persistent URI for an entity (simplified ARK format).

        Args:
            entity_text: Entity name
            cidoc_class: CIDOC class

        Returns:
            URI string
        """
        # Simplified: normalize text for URI
        slug = entity_text.lower().replace(" ", "-")
        return f"ark:/{cidoc_class.value}/{slug}"
