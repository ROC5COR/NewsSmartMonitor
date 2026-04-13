"""
Configuration loader — reads config/config.yaml.
"""
import yaml
from pathlib import Path
from typing import Any, Dict

_config: Dict[str, Any] = {}
_loaded = False


def load_config(path: str = "config/config.yaml") -> Dict[str, Any]:
    global _config, _loaded
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with open(cfg_path) as f:
        _config = yaml.safe_load(f)
    _loaded = True
    return _config


def get_config() -> Dict[str, Any]:
    global _loaded
    if not _loaded:
        load_config()
    return _config
