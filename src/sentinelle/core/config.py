"""Configuration loader for YAML files."""

import logging
from pathlib import Path
from typing import Any, Dict

import yaml

from sentinelle.core.settings import AppSettings

logger = logging.getLogger(__name__)


def load_config(config_path: str) -> Dict[str, Any]:
    """Load configuration from YAML file as a raw dict (legacy interface).

    Prefer ``load_settings()`` for typed access.
    """
    config_file = Path(config_path)

    if not config_file.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    logger.info("Loading configuration from %s", config_path)

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
        return config if config else {}
    except yaml.YAMLError as e:
        logger.error("Error parsing YAML configuration: %s", e)
        raise


def load_settings(config_path: str = "config/agents.yaml") -> AppSettings:
    """Load and validate configuration as typed ``AppSettings``."""
    return AppSettings.from_yaml(config_path)
