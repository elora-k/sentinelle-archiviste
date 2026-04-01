"""Data models for Sentinelle Archivistique."""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class AuctionLot(BaseModel):
    """A lot from an auction site."""

    lot_id: str
    title: str
    description: str = ""
    estimation_min: Optional[float] = None
    estimation_max: Optional[float] = None
    location: Optional[str] = None
    auction_date: Optional[str] = None
    days_until_sale: Optional[int] = None  # computed from auction_date
    urgency_level: Optional[str] = None  # "red" (<7j), "orange" (7-14j), "green" (>14j), "past"
    image_urls: list[str] = Field(default_factory=list)
    source_url: str = ""
    source_site: str = ""  # "interencheres", "drouot"
    scraped_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class EntityType(str, Enum):
    PERSON = "PERSON"
    PLACE = "PLACE"
    ORG = "ORG"
    EVENT = "EVENT"
    DATE = "DATE"
    ARTIFACT = "ARTIFACT"


class CIDOCClass(str, Enum):
    E21_PERSON = "E21_Person"
    E53_PLACE = "E53_Place"
    E74_GROUP = "E74_Group"
    E5_EVENT = "E5_Event"
    E52_TIMESPAN = "E52_Time-Span"
    E22_OBJECT = "E22_Human-Made_Object"
    E10_TRANSFER = "E10_Transfer_of_Custody"
    E78_HOLDING = "E78_Curated_Holding"


ENTITY_TO_CIDOC: dict[str, CIDOCClass] = {
    "PERSON": CIDOCClass.E21_PERSON,
    "PLACE": CIDOCClass.E53_PLACE,
    "ORG": CIDOCClass.E74_GROUP,
    "EVENT": CIDOCClass.E5_EVENT,
    "DATE": CIDOCClass.E52_TIMESPAN,
    "ARTIFACT": CIDOCClass.E22_OBJECT,
}


class NamedEntity(BaseModel):
    """An entity extracted from text."""

    text: str
    type: EntityType
    cidoc_class: CIDOCClass
    confidence: float = 0.85
    start_char: int = 0
    end_char: int = 0
    verified_by_llm: bool = False


class CIDOCTriple(BaseModel):
    """A CIDOC-CRM relationship triple."""

    subject: str
    subject_class: str
    predicate: str
    object: str
    object_class: str = ""
    confidence: float = 0.5


class ArchiveMatch(BaseModel):
    """A match from a public archive."""

    archive_name: str  # "Gallica", "FranceArchives", "data.bnf.fr"
    archive_title: str = ""
    archive_creator: str = ""
    archive_date: str = ""
    match_score: float
    ark_id: Optional[str] = None
    url: str = ""
    query_used: str = ""
    authority_uri: Optional[str] = None  # BnF/VIAF/ISNI URI
    birth_year: Optional[str] = None
    death_year: Optional[str] = None


class LotAnalysis(BaseModel):
    """Complete analysis of a single auction lot."""

    lot: AuctionLot
    entities: list[NamedEntity] = Field(default_factory=list)
    triples: list[CIDOCTriple] = Field(default_factory=list)
    archive_matches: list[ArchiveMatch] = Field(default_factory=list)


class WeakSignal(BaseModel):
    """A detected weak signal from the knowledge graph."""

    signal_type: str  # "recurring_entity", "geographic_cluster", "archive_gap"
    description: str
    entities: list[str] = Field(default_factory=list)
    importance: float = 0.5  # 0-1


class AgentMetric(BaseModel):
    """Execution metrics for one agent step in a pipeline run."""

    agent_name: str
    duration_ms: int
    input_count: int = 0
    output_count: int = 0
    error_count: int = 0


class PipelineRun(BaseModel):
    """Result of a complete pipeline execution."""

    run_id: str
    started_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    completed_at: Optional[str] = None
    status: str = "running"  # running, completed, failed
    lots: list[AuctionLot] = Field(default_factory=list)
    analyses: list[LotAnalysis] = Field(default_factory=list)
    weak_signals: list[WeakSignal] = Field(default_factory=list)
    graph_html_path: Optional[str] = None
    report_path: Optional[str] = None
    errors: list[str] = Field(default_factory=list)
    stats: dict[str, Any] = Field(default_factory=dict)
    agent_metrics: list[AgentMetric] = Field(default_factory=list)


# ── Agent I/O envelope models ────────────────────────────────────────────────


class CollecteurInput(BaseModel):
    """Input for the Collecteur agent."""

    demo: bool = True


class CollecteurOutput(BaseModel):
    """Output from the Collecteur agent."""

    lots: list[AuctionLot] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class AnalysteInput(BaseModel):
    """Input for the Analyste agent."""

    lots: list[AuctionLot]


class AnalysteOutput(BaseModel):
    """Output from the Analyste agent."""

    analyses: list[LotAnalysis] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class CroiseurInput(BaseModel):
    """Input for the Croiseur agent."""

    analyses: list[LotAnalysis]


class CroiseurOutput(BaseModel):
    """Output from the Croiseur agent (analyses enriched with archive matches)."""

    analyses: list[LotAnalysis] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class GrapheurInput(BaseModel):
    """Input for the Grapheur agent."""

    analyses: list[LotAnalysis]


class GrapheurOutput(BaseModel):
    """Output from the Grapheur agent."""

    weak_signals: list[WeakSignal] = Field(default_factory=list)
    graph_html_path: Optional[str] = None
    stats: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
