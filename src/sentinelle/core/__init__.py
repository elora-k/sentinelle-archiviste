"""Core module - State schema, configuration, and LLM client"""

from .state import (
    WorkflowStatus,
    ScrapedDocument,
    HTRResult,
    Entity,
    NERResult,
    ReconciliationMatch,
    GraphState,
)

__all__ = [
    "WorkflowStatus",
    "ScrapedDocument",
    "HTRResult",
    "Entity",
    "NERResult",
    "ReconciliationMatch",
    "GraphState",
]
