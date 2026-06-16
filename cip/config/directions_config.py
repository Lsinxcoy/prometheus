"""3 direction configurations for CIP Hermes v2."""

from typing import List, Dict, Any
from .settings import DirectionConfig


# Direction definitions
DIRECTION_DEFINITIONS = [
    {
        "id": 0,
        "name": "performance",
        "description": "Optimize system performance and efficiency",
        "target_layers": [0, 1, 2, 3, 4],
        "strategies": ["speed_optimization", "resource_efficiency", "parallel_processing"],
    },
    {
        "id": 1,
        "name": "capability",
        "description": "Expand system capabilities and features",
        "target_layers": [5, 6, 7, 8, 9],
        "strategies": ["feature_expansion", "skill_acquisition", "knowledge_integration"],
    },
    {
        "id": 2,
        "name": "robustness",
        "description": "Improve system resilience and fault tolerance",
        "target_layers": [10, 11, 0, 1, 2],
        "strategies": ["error_handling", "redundancy", "graceful_degradation"],
    },
]

# Default parameters for each direction
DEFAULT_DIRECTION_PARAMS = {
    0: {
        "target_improvement": 0.15,
        "resource_budget": 0.3,
        "priority": "high",
    },
    1: {
        "target_improvement": 0.20,
        "resource_budget": 0.4,
        "priority": "medium",
    },
    2: {
        "target_improvement": 0.10,
        "resource_budget": 0.2,
        "priority": "high",
    },
}


def get_direction_config(direction_id: int) -> DirectionConfig:
    """Get configuration for a specific direction."""
    direction_def = next((d for d in DIRECTION_DEFINITIONS if d["id"] == direction_id), None)
    if not direction_def:
        raise ValueError(f"Direction with id {direction_id} not found")
    
    params = DEFAULT_DIRECTION_PARAMS.get(direction_id, {})
    return DirectionConfig(
        id=direction_def["id"],
        name=direction_def["name"],
        target_layers=direction_def["target_layers"],
        strategies=direction_def["strategies"],
        parameters=params,
    )


def get_all_direction_configs() -> List[DirectionConfig]:
    """Get configurations for all 3 directions."""
    return [get_direction_config(i) for i in range(3)]


def get_direction_by_name(name: str) -> DirectionConfig:
    """Get direction configuration by name."""
    direction_def = next((d for d in DIRECTION_DEFINITIONS if d["name"] == name), None)
    if not direction_def:
        raise ValueError(f"Direction with name '{name}' not found")
    return get_direction_config(direction_def["id"])


# Export all directions
ALL_DIRECTIONS = get_all_direction_configs()

# Alias for test compatibility
DIRECTIONS_CONFIG = ALL_DIRECTIONS
