"""CIP Hermes v2 - Advanced Evolution System."""

__version__ = "2.0.0"
__author__ = "CIP Hermes Team"

from .config import settings, layers_config, directions_config
from .core import integration, goal_system, goal_driven

__all__ = [
    "settings",
    "layers_config",
    "directions_config",
    "integration",
    "goal_system",
    "goal_driven",
]
