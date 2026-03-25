"""Configuration loader for YAML files"""

import yaml
import logging
from pathlib import Path
from typing import Dict, Any

logger = logging.getLogger(__name__)


def load_config(config_path: str) -> Dict[str, Any]:
    """
    Load configuration from YAML file

    Args:
        config_path: Path to YAML configuration file

    Returns:
        Configuration dictionary
    """
    config_file = Path(config_path)

    if not config_file.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    logger.info(f"Loading configuration from {config_path}")

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)

        if config is None:
            config = {}

        logger.info(f"Configuration loaded successfully")
        return config
    except yaml.YAMLError as e:
        logger.error(f"Error parsing YAML configuration: {e}")
        raise
    except Exception as e:
        logger.error(f"Error loading configuration: {e}")
        raise


def load_all_configs(config_dir: str = "config") -> Dict[str, Any]:
    """
    Load all YAML files from configuration directory

    Args:
        config_dir: Path to configuration directory

    Returns:
        Merged configuration dictionary
    """
    config_path = Path(config_dir)

    if not config_path.exists():
        logger.warning(f"Configuration directory not found: {config_dir}")
        return {}

    merged_config = {}

    for yaml_file in config_path.glob("*.yaml"):
        logger.info(f"Loading {yaml_file.name}")
        config = load_config(str(yaml_file))

        # Merge into overall config
        key = yaml_file.stem
        merged_config[key] = config

    return merged_config
