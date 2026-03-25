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
from .graph import SentinelleWorkflow, CompiledWorkflow, create_workflow

__all__ = [
    "WorkflowStatus",
    "ScrapedDocument",
    "HTRResult",
    "Entity",
    "NERResult",
    "ReconciliationMatch",
    "GraphState",
    "SentinelleWorkflow",
    "CompiledWorkflow",
    "create_workflow",
]
