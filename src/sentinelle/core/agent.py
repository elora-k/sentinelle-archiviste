"""Base agent protocol for Sentinelle multi-agent system."""

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

from pydantic import BaseModel

Input = TypeVar("Input", bound=BaseModel)
Output = TypeVar("Output", bound=BaseModel)


class Agent(ABC, Generic[Input, Output]):
    """Base protocol for all Sentinelle agents.

    Each agent declares its input/output types as Pydantic models,
    receives its typed configuration via constructor, and
    implements a single ``run()`` entry point.
    """

    @abstractmethod
    async def run(self, input: Input) -> Output:
        """Execute the agent's task."""
        ...
