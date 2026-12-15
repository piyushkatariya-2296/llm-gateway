"""Configuration loader that reads YAML config and environment variables."""

import os
from pathlib import Path
from typing import Optional
import yaml
from dotenv import load_dotenv

from app.models.config import GatewayConfig

# Load environment variables from .env file
load_dotenv()


def load_config(config_path: Optional[str] = None) -> GatewayConfig:
    """Load configuration from YAML file and environment variables.

    Args:
        config_path: Path to config YAML file. If None, uses CONFIG_PATH env var
                    or defaults to 'config/config.yaml'

    Returns:
        GatewayConfig: Validated configuration object

    Raises:
        FileNotFoundError: If config file doesn't exist
        ValueError: If configuration is invalid
    """
    # Determine config file path
    if config_path is None:
        config_path = os.getenv("CONFIG_PATH", "config/config.yaml")

    config_file = Path(config_path)
    if not config_file.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    # Load YAML config
    with open(config_file, "r", encoding="utf-8") as f:
        config_dict = yaml.safe_load(f)

    # Override database URL from environment if set
    if "DATABASE_URL" in os.environ:
        config_dict["database_url"] = os.environ["DATABASE_URL"]

    # Override log level from environment if set
    if "LOG_LEVEL" in os.environ:
        config_dict["log_level"] = os.environ["LOG_LEVEL"]

    # Validate and create config object
    try:
        config = GatewayConfig(**config_dict)
    except Exception as e:
        raise ValueError(f"Invalid configuration: {e}")

    return config


def get_api_key(api_key_env: str) -> str:
    """Get API key from environment variable.

    Args:
        api_key_env: Name of environment variable containing API key

    Returns:
        str: API key value

    Raises:
        ValueError: If API key not found in environment
    """
    api_key = os.getenv(api_key_env)
    if not api_key:
        raise ValueError(f"API key not found in environment: {api_key_env}")
    return api_key


def get_gateway_api_key() -> str:
    """Get the gateway's own API key for client authentication.

    Returns:
        str: Gateway API key

    Raises:
        ValueError: If GATEWAY_API_KEY not set
    """
    return get_api_key("GATEWAY_API_KEY")
