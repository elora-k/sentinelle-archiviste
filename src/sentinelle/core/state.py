"""State schema for Sentinelle Archivistique workflow"""

from typing import Annotated, TypedDict, List, Optional, Dict, Any
from pydantic import BaseModel, Field
from enum import Enum
import operator
from datetime import datetime


class WorkflowStatus(str, Enum):
    """Workflow execution status"""
    PENDING = "pending"
    SCRAPING = "scraping"
    HTR_PROCESSING = "htr_processing"
    HTR_REVIEW = "htr_review"
    NER_PROCESSING = "ner_processing"
    NER_REVIEW = "ner_review"
    RECONCILING = "reconciling"
    GRAPH_BUILDING = "graph_building"
    COMPLETED = "completed"
    FAILED = "failed"


class ScrapedDocument(BaseModel):
    """Structured data from web scraping"""
    source_url: str
    lot_id: str
    title: str
    description: str = ""
    estimation_min: Optional[float] = None
    estimation_max: Optional[float] = None
    location: Optional[str] = None
    date: Optional[str] = None
    image_urls: List[str] = Field(default_factory=list)
    raw_html: str = ""
    scraped_at: str = Field(default_factory=lambda: datetime.now().isoformat())

    class Config:
        """Pydantic config"""
        json_schema_extra = {
            "example": {
                "source_url": "https://www.interencheres.com/lot/123",
                "lot_id": "INT-2026-123",
                "title": "Manuscrit autographe du XIXe siècle",
                "description": "Lettre autographe signée d'une personnalité historique",
                "estimation_min": 500.0,
                "estimation_max": 1000.0,
                "location": "Dijon, Bourgogne",
                "date": "2026-04-15",
                "image_urls": ["https://example.com/image1.jpg"],
                "scraped_at": "2026-03-25T10:00:00"
            }
        }


class HTRResult(BaseModel):
    """Handwritten text recognition result"""
    document_id: str
    image_path: str
    transcription: str
    confidence_score: float
    segmented_lines: List[Dict[str, Any]] = Field(default_factory=list)
    needs_review: bool = False
    reviewed: bool = False
    human_corrected: bool = False

    class Config:
        """Pydantic config"""
        json_schema_extra = {
            "example": {
                "document_id": "INT-2026-123",
                "image_path": "/data/raw/images/INT-2026-123.jpg",
                "transcription": "Cher ami, Je vous écris pour vous informer...",
                "confidence_score": 0.87,
                "needs_review": False,
                "reviewed": True
            }
        }


class Entity(BaseModel):
    """Named entity extracted from text"""
    text: str
    type: str  # PERSON, PLACE, ORG, EVENT, DATE
    start_char: int
    end_char: int
    confidence: float
    cidoc_class: Optional[str] = None  # E21, E53, E52, etc.

    class Config:
        """Pydantic config"""
        json_schema_extra = {
            "example": {
                "text": "Victor Hugo",
                "type": "PERSON",
                "start_char": 10,
                "end_char": 22,
                "confidence": 0.95,
                "cidoc_class": "E21_Person"
            }
        }


class NERResult(BaseModel):
    """Named entity recognition processing result"""
    document_id: str
    entities: List[Entity] = Field(default_factory=list)
    cidoc_triples: List[Dict[str, str]] = Field(default_factory=list)  # subject, predicate, object

    class Config:
        """Pydantic config"""
        json_schema_extra = {
            "example": {
                "document_id": "INT-2026-123",
                "entities": [
                    {
                        "text": "Victor Hugo",
                        "type": "PERSON",
                        "start_char": 10,
                        "end_char": 22,
                        "confidence": 0.95,
                        "cidoc_class": "E21_Person"
                    }
                ],
                "cidoc_triples": [
                    {
                        "subject": "sentinelle:entity/Victor_Hugo",
                        "predicate": "rdf:type",
                        "object": "crm:E21_Person"
                    }
                ]
            }
        }


class ReconciliationMatch(BaseModel):
    """Archive reconciliation match"""
    source_id: str
    archive_id: str
    archive_name: str  # "Gallica", "FranceArchives"
    match_score: float
    ark_id: Optional[str] = None
    ead_reference: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        """Pydantic config"""
        json_schema_extra = {
            "example": {
                "source_id": "INT-2026-123",
                "archive_id": "bpt6k1234567",
                "archive_name": "Gallica",
                "match_score": 0.92,
                "ark_id": "ark:/12148/bpt6k1234567",
                "ead_reference": None,
                "metadata": {
                    "title": "Manuscrit",
                    "date": "1850",
                    "creator": "Victor Hugo"
                }
            }
        }


class GraphState(TypedDict):
    """LangGraph state schema - represents complete workflow state

    Uses Annotated[List[...], operator.add] for fields that accumulate results
    across multiple agent invocations.
    """

    # Workflow metadata
    workflow_id: str
    status: WorkflowStatus
    current_agent: Optional[str]

    # Agent outputs (accumulated lists)
    scraped_documents: Annotated[List[ScrapedDocument], operator.add]
    htr_results: Annotated[List[HTRResult], operator.add]
    ner_results: Annotated[List[NERResult], operator.add]
    reconciliation_matches: Annotated[List[ReconciliationMatch], operator.add]

    # Human-in-the-loop
    pending_review: List[Dict[str, Any]]
    human_feedback: Dict[str, Any]

    # Knowledge graph
    graph_nodes: List[Dict[str, Any]]
    graph_edges: List[Dict[str, Any]]

    # Error handling
    errors: Annotated[List[str], operator.add]
    retry_count: int

    # Configuration
    config: Dict[str, Any]
