"""Base agent class implementing ReAct (Reasoning and Acting) pattern"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
import logging

from sentinelle.core.mlx_client import MLXClient


logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """
    Base class for all Sentinelle agents

    Implements ReAct (Reasoning and Acting) loop where agent:
    1. Reasons about task using LLM
    2. Decides action based on reasoning
    3. Executes action (tool call or function)
    4. Observes results
    5. Iterates until task complete

    Subclasses must implement:
    - process(): Main processing method
    - _decide_action(): Determine action based on reasoning
    - _execute_action(): Execute the decided action
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize agent

        Args:
            config: Configuration dictionary
        """
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)

        # Initialize MLX client for LLM calls
        mlx_config = config.get("mlx", {})
        if mlx_config and mlx_config.get("model_path"):
            self.llm = MLXClient(
                model_path=mlx_config["model_path"],
                quantization=mlx_config.get("quantization", "q4_k_m"),
                max_tokens=mlx_config.get("max_tokens", 2048),
                temperature=mlx_config.get("temperature", 0.7),
            )
        else:
            self.logger.warning("MLX client not configured. LLM calls will fail.")
            self.llm = None

    @abstractmethod
    async def process(self, input_data: Any) -> Any:
        """
        Main processing method - implement in subclasses

        Args:
            input_data: Input to process

        Returns:
            Processed output
        """
        pass

    def _react_loop(
        self, task: str, context: Dict[str, Any], max_iterations: int = 5
    ) -> str:
        """
        ReAct (Reasoning and Acting) loop

        Agent reasons about task, decides action, executes, observes,
        and iterates until task complete.

        Args:
            task: Task description
            context: Context information
            max_iterations: Maximum iterations (default: 5)

        Returns:
            Final observation/result
        """
        self.logger.info(f"Starting ReAct loop for task: {task}")

        observation = None

        for iteration in range(max_iterations):
            self.logger.debug(f"ReAct iteration {iteration + 1}/{max_iterations}")

            # Step 1: Reasoning
            thought = self._reason(task, context)
            self.logger.debug(f"Thought: {thought[:100]}...")

            # Step 2: Decide action
            action = self._decide_action(thought, context)
            self.logger.debug(f"Action: {action}")

            # Step 3: Execute action
            try:
                observation = self._execute_action(action, context)
                self.logger.debug(f"Observation: {observation[:100]}...")
            except Exception as e:
                self.logger.error(f"Action execution failed: {e}")
                observation = f"Error: {str(e)}"

            # Step 4: Check if task is complete
            if self._is_complete(observation, task):
                self.logger.info(f"Task completed at iteration {iteration + 1}")
                return observation

            # Step 5: Update context with observation
            if "previous_observations" not in context:
                context["previous_observations"] = []
            context["previous_observations"].append(observation)

        self.logger.warning(
            f"ReAct loop reached max iterations ({max_iterations}) without completing task"
        )
        return observation or "Task incomplete after maximum iterations"

    def _reason(self, task: str, context: Dict[str, Any]) -> str:
        """
        Use LLM to reason about the task

        Args:
            task: Task description
            context: Context information

        Returns:
            LLM reasoning output
        """
        if not self.llm or not self.llm.is_available():
            self.logger.warning("LLM not available for reasoning")
            return "LLM not available"

        prompt = self._build_reasoning_prompt(task, context)

        try:
            response = self.llm.generate(
                prompt, temperature=0.7, max_tokens=500
            )
            return response
        except Exception as e:
            self.logger.error(f"Reasoning failed: {e}")
            return f"Reasoning error: {str(e)}"

    def _build_reasoning_prompt(self, task: str, context: Dict[str, Any]) -> str:
        """
        Build prompt for reasoning step

        Args:
            task: Task description
            context: Context information

        Returns:
            Prompt for reasoning
        """
        prompt = f"""Task: {task}

Context: {context}

Think step-by-step about how to accomplish this task.
What is your next action?"""
        return prompt

    @abstractmethod
    def _decide_action(self, thought: str, context: Dict[str, Any]) -> Dict:
        """
        Decide what action to take based on reasoning

        Must be implemented by subclasses.

        Args:
            thought: LLM reasoning output
            context: Context information

        Returns:
            Action dictionary with action details
        """
        pass

    @abstractmethod
    def _execute_action(self, action: Dict, context: Dict[str, Any]) -> str:
        """
        Execute the decided action

        Must be implemented by subclasses.

        Args:
            action: Action to execute
            context: Context information

        Returns:
            Observation/result of action
        """
        pass

    def _is_complete(self, observation: str, task: str) -> bool:
        """
        Check if task is complete

        Args:
            observation: Last observation
            task: Task description

        Returns:
            True if task is complete
        """
        # Simple heuristic - can be enhanced in subclasses
        if observation is None:
            return False
        return "COMPLETE" in observation.upper() or "SUCCESS" in observation.upper()

    def _log_react_iteration(
        self, iteration: int, thought: str, action: Dict, observation: str
    ):
        """Log a single ReAct iteration"""
        self.logger.debug(
            f"Iteration {iteration}: "
            f"Thought={thought[:50]}... "
            f"Action={action.get('action')} "
            f"Observation={observation[:50]}..."
        )
