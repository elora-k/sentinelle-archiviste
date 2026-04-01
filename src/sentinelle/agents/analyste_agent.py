"""Backward compatibility re-export — use sentinelle.agents.analyste instead."""

# Re-export for any external code that imports from here
from sentinelle.agents.analyste.agent import Analyste  # noqa: F401
from sentinelle.agents.analyste.noise import is_noise_entity as _is_noise_entity  # noqa: F401
