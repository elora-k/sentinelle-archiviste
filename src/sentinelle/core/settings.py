"""Typed configuration for Sentinelle — replaces raw dict access."""

import logging
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# ── MLX / LLM ────────────────────────────────────────────────────────────────


class MLXSettings(BaseModel):
    model_path: str = "mlx-community/Qwen2.5-3B-Instruct-4bit"
    quantization: str = "q4_k_m"
    max_tokens: int = 2048
    temperature: float = 0.7


# ── Collecteur ───────────────────────────────────────────────────────────────


class ScraperSiteSettings(BaseModel):
    enabled: bool = True
    base_url: str = ""
    rate_limit: float = 1.0
    timeout: int = 30
    keywords: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    search_path: str = ""
    headless: bool = True
    extract_timeout: int = 10
    max_sales: int = 3
    max_lots_per_sale: int = 50


class CollecteurSettings(BaseModel):
    max_react_iterations: int = 5
    rate_limit_delay: float = 2.0
    interencheres: ScraperSiteSettings = Field(
        default_factory=lambda: ScraperSiteSettings(
            base_url="https://www.interencheres.com",
            search_path="/ventes-aux-encheres",
            categories=["art-objets", "mobilier-objets-art", "tableaux", "livres-manuscrits"],
            keywords=["patrimoine", "monument historique", "oeuvre art", "batiment ancien"],
        )
    )
    drouot: ScraperSiteSettings = Field(
        default_factory=lambda: ScraperSiteSettings(
            base_url="https://drouot.com",
            keywords=[
                "tableau ancien patrimoine",
                "mobilier objets art",
                "manuscrit autographe",
            ],
        )
    )
    gazette_drouot: ScraperSiteSettings = Field(
        default_factory=lambda: ScraperSiteSettings(
            base_url="https://www.gazette-drouot.com",
        )
    )


# ── NER / Analyste ──────────────────────────────────────────────────────────


class CIDOCSettings(BaseModel):
    version: str = "7.2"
    enable_relationship_inference: bool = True
    relationship_distance_chars: int = 200
    entity_class_mappings: dict[str, str] = Field(default_factory=lambda: {
        "PERSON": "E21_Person",
        "PLACE": "E53_Place",
        "ORG": "E74_Group",
        "EVENT": "E5_Event",
        "DATE": "E52_Time-Span",
        "ARTIFACT": "E22_Human-Made_Object",
    })
    properties: dict[str, str] = Field(default_factory=dict)


class NERSettings(BaseModel):
    spacy_model: str = "fr_core_news_sm"
    confidence_threshold: float = 0.7
    max_react_iterations: int = 4
    entity_types: list[str] = Field(
        default_factory=lambda: ["PERSON", "PLACE", "ORG", "EVENT", "DATE", "ARTIFACT"]
    )
    cidoc: CIDOCSettings = Field(default_factory=CIDOCSettings)


# ── Croiseur / Reconciliation ────────────────────────────────────────────────


class GallicaSettings(BaseModel):
    enabled: bool = True
    sru_endpoint: str = "https://gallica.bnf.fr/SRU"
    timeout: int = 5
    max_records: int = 10
    version: str = "1.2"
    operation: str = "searchRetrieve"
    record_schema: str = "info:srw/schema/1/dcxml-v1.1"
    boost_titles: bool = True
    title_weight: float = 2.0


class BnFSparqlSettings(BaseModel):
    enabled: bool = True
    endpoint: str = "https://data.bnf.fr/sparql"
    timeout: int = 15


class POPSettings(BaseModel):
    enabled: bool = True
    endpoint: str = "https://api.pop.culture.gouv.fr"
    timeout: int = 5
    bases: list[str] = Field(default_factory=lambda: ["joconde", "palissy"])


class ReconciliationSettings(BaseModel):
    match_threshold: float = 0.8
    max_results_per_source: int = 10
    max_react_iterations: int = 3
    gallica: GallicaSettings = Field(default_factory=GallicaSettings)
    bnf_sparql: BnFSparqlSettings = Field(default_factory=BnFSparqlSettings)
    pop: POPSettings = Field(default_factory=POPSettings)
    francearchives: dict[str, Any] = Field(default_factory=dict)


# ── Grapheur / Knowledge Graph ───────────────────────────────────────────────


class VisualizationSettings(BaseModel):
    enable: bool = True
    engine: str = "pyvis"
    height: str = "800px"
    width: str = "100%"
    node_size_by: str = "degree"
    edge_width_by: str = "confidence"
    physics: dict[str, Any] = Field(default_factory=dict)


class WeakSignalSettings(BaseModel):
    recurring_entity_threshold: int = 3
    geographic_cluster_min_places: int = 5
    archive_gap_threshold: float = 0.5


class KnowledgeGraphSettings(BaseModel):
    graph_type: str = "MultiDiGraph"
    weak_signals: WeakSignalSettings = Field(default_factory=WeakSignalSettings)
    visualization: VisualizationSettings = Field(default_factory=VisualizationSettings)


# ── Report ───────────────────────────────────────────────────────────────────


class ReportSettings(BaseModel):
    output_dir: str = "outputs/reports"
    language: str = "fr"
    include_graph_visualization: bool = True
    include_weak_signals: bool = True
    estimation_threshold: float = 10_000.0
    urgency_red_days: int = 7
    urgency_orange_days: int = 14


# ── Root ─────────────────────────────────────────────────────────────────────


class AppSettings(BaseModel):
    """Root settings — loaded from agents.yaml + environment variables."""

    mlx: MLXSettings = Field(default_factory=MLXSettings)
    collecteur: CollecteurSettings = Field(default_factory=CollecteurSettings)
    ner: NERSettings = Field(default_factory=NERSettings)
    reconciliation: ReconciliationSettings = Field(default_factory=ReconciliationSettings)
    knowledge_graph: KnowledgeGraphSettings = Field(default_factory=KnowledgeGraphSettings)
    report: ReportSettings = Field(default_factory=ReportSettings)

    class Config:
        extra = "ignore"  # Tolerate unused YAML keys (htr, workflow, human_loop)

    @classmethod
    def from_yaml(cls, path: str = "config/agents.yaml") -> "AppSettings":
        """Load from YAML file, validate, return typed settings."""
        config_file = Path(path)
        if not config_file.exists():
            logger.warning("Config file %s not found, using defaults", path)
            return cls()

        data = yaml.safe_load(config_file.read_text(encoding="utf-8")) or {}
        return cls(**data)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dict for backward compatibility with existing code."""
        return self.model_dump()
