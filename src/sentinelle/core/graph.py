"""LangGraph StateGraph orchestration for Sentinelle Archivistique workflow."""

import asyncio
from typing import Any, Dict, List, Optional, Union

import structlog
from langgraph.graph import END, StateGraph
from langgraph.checkpoint.sqlite import AsyncSqliteSaver

from sentinelle.agents.collecteur.agent import CollecteurAgent
from sentinelle.agents.htr.agent import HTRAgent
from sentinelle.agents.ner.agent import NERAgent
from sentinelle.agents.reconciliation.agent import ReconciliationAgent
from sentinelle.core.config import load_config
from sentinelle.core.mlx_client import MLXClient
from sentinelle.core.state import GraphState

logger = structlog.get_logger(__name__)


class SentinelleWorkflow:
    """
    Orchestrate multi-agent workflow for archival veille.

    Manages:
    - Agent initialization and lifecycle
    - StateGraph construction with routing logic
    - Checkpointing for resumption
    - Human-in-the-loop interruption points
    """

    def __init__(
        self,
        config: Dict[str, Any],
        llm_client: Optional[MLXClient] = None,
    ):
        """
        Initialize workflow.

        Args:
            config: Configuration dictionary from agents.yaml
            llm_client: MLXClient instance (creates if None)
        """
        self.config = config
        self.llm_client = llm_client or MLXClient(
            model_path=config.get("mlx", {}).get(
                "model_path",
                "data/models/mistral-7b-instruct-v0.3-q4_k_m",
            ),
            quantization=config.get("mlx", {}).get("quantization", "q4_k_m"),
            max_tokens=config.get("mlx", {}).get("max_tokens", 2048),
            temperature=config.get("mlx", {}).get("temperature", 0.7),
        )

        # Initialize agents
        self.collecteur_agent = CollecteurAgent(self.llm_client, config)
        self.htr_agent = HTRAgent(self.llm_client, config)
        self.ner_agent = NERAgent(self.llm_client, config)
        self.reconciliation_agent = ReconciliationAgent(self.llm_client, config)

        # Compiled graph (created in compile())
        self.compiled_graph = None

        logger.info(
            "SentinelleWorkflow initialized",
            mlx_model=config.get("mlx", {}).get("model_path"),
        )

    async def compile(
        self, checkpointer_path: str = "data/checkpoints/workflow.db"
    ) -> "CompiledWorkflow":
        """
        Build and compile the StateGraph.

        Args:
            checkpointer_path: SQLite database path for checkpointing

        Returns:
            CompiledWorkflow instance ready for invocation
        """
        logger.info("Compiling workflow graph", checkpoint_path=checkpointer_path)

        # Create StateGraph
        graph = StateGraph(GraphState)

        # Add nodes (agents)
        graph.add_node("scrape", self._scrape_node)
        graph.add_node("htr", self._htr_node)
        graph.add_node("htr_review", self._htr_review_node)
        graph.add_node("ner", self._ner_node)
        graph.add_node("ner_review", self._ner_review_node)
        graph.add_node("reconcile", self._reconcile_node)
        graph.add_node("build_graph", self._build_graph_node)

        # Add edges with conditional routing
        graph.add_edge("scrape", "htr")
        graph.add_conditional_edges(
            "htr",
            self._route_after_htr,
            {
                "htr_review": "htr_review",
                "ner": "ner",
            },
        )
        graph.add_edge("htr_review", "ner")
        graph.add_conditional_edges(
            "ner",
            self._route_after_ner,
            {
                "ner_review": "ner_review",
                "reconcile": "reconcile",
            },
        )
        graph.add_edge("ner_review", "reconcile")
        graph.add_edge("reconcile", "build_graph")
        graph.add_edge("build_graph", END)

        # Set entry point
        graph.set_entry_point("scrape")

        # Create async checkpointer
        checkpointer = AsyncSqliteSaver(checkpointer_path)

        # Compile with checkpointing and interruptions
        workflow_config = self.config.get("workflow", {})
        interrupt_before = workflow_config.get("interrupt_before", [])

        self.compiled_graph = graph.compile(
            checkpointer=checkpointer,
            interrupt_before=interrupt_before,
        )

        logger.info(
            "Workflow compiled successfully",
            interrupt_before=interrupt_before,
        )

        return CompiledWorkflow(
            graph=self.compiled_graph,
            agents={
                "collecteur": self.collecteur_agent,
                "htr": self.htr_agent,
                "ner": self.ner_agent,
                "reconciliation": self.reconciliation_agent,
            },
            config=self.config,
        )

    async def _scrape_node(self, state: GraphState) -> GraphState:
        """Execute Collecteur Agent (web scraping)."""
        logger.info("Executing scrape node")

        try:
            documents_to_scrape = state.get("scraping_targets")
            scraped_docs = await self.collecteur_agent.process(documents_to_scrape)

            # Update state
            state["scraped_documents"] = scraped_docs
            state["status"] = "HTR_PROCESSING"

            logger.info(
                "Scraping complete",
                documents=len(scraped_docs),
            )

        except Exception as e:
            logger.error("Error in scrape node", error=str(e))
            state["errors"].append(f"Scraping failed: {str(e)}")

        return state

    async def _htr_node(self, state: GraphState) -> GraphState:
        """Execute HTR Agent (handwritten text recognition)."""
        logger.info("Executing HTR node")

        try:
            scraped_docs = state.get("scraped_documents", [])
            htr_results = await self.htr_agent.process(scraped_docs)

            # Update state
            state["htr_results"] = htr_results
            state["status"] = "HTR_REVIEW" if any(
                r.needs_review for r in htr_results
            ) else "NER_PROCESSING"

            logger.info(
                "HTR complete",
                total=len(htr_results),
                needs_review=sum(1 for r in htr_results if r.needs_review),
            )

        except Exception as e:
            logger.error("Error in HTR node", error=str(e))
            state["errors"].append(f"HTR failed: {str(e)}")

        return state

    async def _htr_review_node(self, state: GraphState) -> GraphState:
        """Human review of HTR results with low confidence."""
        logger.info("HTR review node - waiting for human validation")

        htr_results = state.get("htr_results", [])
        needs_review = [r for r in htr_results if r.needs_review]

        logger.info(
            "HTR results requiring review",
            count=len(needs_review),
        )

        # In production, this would interact with Rich UI validators
        # For now, just update status
        state["status"] = "NER_PROCESSING"

        return state

    async def _ner_node(self, state: GraphState) -> GraphState:
        """Execute NER Agent (named entity recognition)."""
        logger.info("Executing NER node")

        try:
            htr_results = state.get("htr_results", [])
            ner_results = await self.ner_agent.process(htr_results)

            # Update state
            state["ner_results"] = ner_results
            state["status"] = "NER_REVIEW" if any(
                r.needs_review for r in ner_results
            ) else "RECONCILING"

            logger.info(
                "NER complete",
                total=len(ner_results),
                needs_review=sum(1 for r in ner_results if r.needs_review),
            )

        except Exception as e:
            logger.error("Error in NER node", error=str(e))
            state["errors"].append(f"NER failed: {str(e)}")

        return state

    async def _ner_review_node(self, state: GraphState) -> GraphState:
        """Human review of NER results with low confidence."""
        logger.info("NER review node - waiting for human validation")

        ner_results = state.get("ner_results", [])
        needs_review = [r for r in ner_results if r.needs_review]

        logger.info(
            "NER results requiring review",
            count=len(needs_review),
        )

        # In production, this would interact with Rich UI validators
        state["status"] = "RECONCILING"

        return state

    async def _reconcile_node(self, state: GraphState) -> GraphState:
        """Execute Reconciliation Agent (archive matching)."""
        logger.info("Executing reconciliation node")

        try:
            ner_results = state.get("ner_results", [])
            matches = await self.reconciliation_agent.process(ner_results)

            # Update state
            state["reconciliation_matches"] = matches

            logger.info(
                "Reconciliation complete",
                matches=len(matches),
            )

        except Exception as e:
            logger.error("Error in reconciliation node", error=str(e))
            state["errors"].append(f"Reconciliation failed: {str(e)}")

        state["status"] = "GRAPH_BUILDING"
        return state

    async def _build_graph_node(self, state: GraphState) -> GraphState:
        """Build knowledge graph from workflow results."""
        logger.info("Executing build_graph node")

        try:
            # Extract data for graph building
            ner_results = state.get("ner_results", [])
            reconciliation_matches = state.get("reconciliation_matches", [])

            # In Phase 5, this will use KnowledgeGraphBuilder
            # For now, collect nodes and edges
            graph_nodes = []
            graph_edges = []

            # Build node list from NER results
            for ner_result in ner_results:
                for entity in ner_result.entities:
                    graph_nodes.append(
                        {
                            "id": entity.text,
                            "type": entity.type,
                            "cidoc_class": entity.cidoc_class,
                        }
                    )

            # Build edge list from relationships
            for ner_result in ner_results:
                for triple in ner_result.cidoc_triples:
                    graph_edges.append(
                        {
                            "source": triple.get("subject"),
                            "target": triple.get("object"),
                            "predicate": triple.get("predicate"),
                            "confidence": triple.get("confidence"),
                        }
                    )

            state["graph_nodes"] = graph_nodes
            state["graph_edges"] = graph_edges

            logger.info(
                "Knowledge graph built",
                nodes=len(graph_nodes),
                edges=len(graph_edges),
            )

        except Exception as e:
            logger.error("Error building knowledge graph", error=str(e))
            state["errors"].append(f"Graph building failed: {str(e)}")

        state["status"] = "COMPLETED"
        return state

    def _route_after_htr(self, state: GraphState) -> str:
        """
        Route after HTR: send to review if low confidence, else to NER.

        Args:
            state: Current graph state

        Returns:
            Next node name: "htr_review" or "ner"
        """
        htr_results = state.get("htr_results", [])
        needs_review = any(r.needs_review for r in htr_results)

        if needs_review:
            logger.info("Routing to HTR review")
            return "htr_review"
        else:
            logger.info("Routing to NER")
            return "ner"

    def _route_after_ner(self, state: GraphState) -> str:
        """
        Route after NER: send to review if low confidence, else to reconciliation.

        Args:
            state: Current graph state

        Returns:
            Next node name: "ner_review" or "reconcile"
        """
        ner_results = state.get("ner_results", [])
        needs_review = any(r.needs_review for r in ner_results)

        if needs_review:
            logger.info("Routing to NER review")
            return "ner_review"
        else:
            logger.info("Routing to reconciliation")
            return "reconcile"


class CompiledWorkflow:
    """Wrapper around compiled LangGraph for invocation and management."""

    def __init__(
        self,
        graph: Any,
        agents: Dict[str, Any],
        config: Dict[str, Any],
    ):
        """
        Initialize compiled workflow.

        Args:
            graph: Compiled StateGraph
            agents: Dictionary of agent instances
            config: Configuration dictionary
        """
        self.graph = graph
        self.agents = agents
        self.config = config

    async def invoke(
        self,
        initial_state: GraphState,
        workflow_id: Optional[str] = None,
    ) -> GraphState:
        """
        Invoke workflow with initial state.

        Args:
            initial_state: Initial GraphState for workflow
            workflow_id: Optional workflow ID for checkpointing

        Returns:
            Final GraphState with all results
        """
        logger.info("Invoking workflow", workflow_id=workflow_id)

        config = {"configurable": {}}
        if workflow_id:
            config["configurable"]["thread_id"] = workflow_id

        try:
            # Run workflow
            final_state = await asyncio.to_thread(
                self.graph.invoke,
                initial_state,
                config,
            )

            logger.info(
                "Workflow completed successfully",
                workflow_id=workflow_id,
                status=final_state.get("status"),
            )

            return final_state

        except Exception as e:
            logger.error("Error invoking workflow", error=str(e))
            initial_state["status"] = "FAILED"
            initial_state["errors"].append(f"Workflow execution failed: {str(e)}")
            return initial_state

    async def resume(
        self,
        workflow_id: str,
    ) -> GraphState:
        """
        Resume workflow from checkpoint.

        Args:
            workflow_id: Workflow ID to resume

        Returns:
            Updated GraphState
        """
        logger.info("Resuming workflow", workflow_id=workflow_id)

        config = {"configurable": {"thread_id": workflow_id}}

        try:
            final_state = await asyncio.to_thread(
                self.graph.invoke,
                None,  # Use state from checkpoint
                config,
            )

            logger.info(
                "Workflow resumed successfully",
                workflow_id=workflow_id,
            )

            return final_state

        except Exception as e:
            logger.error("Error resuming workflow", workflow_id=workflow_id, error=str(e))
            raise

    async def get_state(self, workflow_id: str) -> Optional[Dict]:
        """
        Get current state from checkpoint.

        Args:
            workflow_id: Workflow ID

        Returns:
            Current state or None if not found
        """
        try:
            # Access checkpoint directly
            config = {"configurable": {"thread_id": workflow_id}}
            state = self.graph.get_state(config)
            return state.values if state else None

        except Exception as e:
            logger.error("Error getting workflow state", error=str(e))
            return None


async def create_workflow(
    config_path: str = "config/agents.yaml",
) -> CompiledWorkflow:
    """
    Create and compile workflow from configuration file.

    Args:
        config_path: Path to agents.yaml configuration

    Returns:
        CompiledWorkflow ready for invocation
    """
    logger.info("Creating workflow", config_path=config_path)

    # Load configuration
    config = load_config(config_path)

    # Create workflow
    workflow = SentinelleWorkflow(config)

    # Compile
    compiled = await workflow.compile()

    return compiled
