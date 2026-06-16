"""12 layer configurations for CIP Hermes v2."""

from typing import List, Dict, Any
from .settings import LayerConfig


# Layer definitions with names and descriptions
LAYER_DEFINITIONS = [
    {"id": 0, "name": "meta_params", "description": "Meta-parameter evolution layer"},
    {"id": 1, "name": "strategy", "description": "Strategy evolution layer"},
    {"id": 2, "name": "skill", "description": "Skill acquisition and evolution layer"},
    {"id": 3, "name": "config", "description": "Configuration evolution layer"},
    {"id": 4, "name": "code", "description": "Code generation and evolution layer"},
    {"id": 5, "name": "memory", "description": "Memory management evolution layer"},
    {"id": 6, "name": "communication", "description": "Communication protocol evolution layer"},
    {"id": 7, "name": "perception", "description": "Perception and sensing evolution layer"},
    {"id": 8, "name": "reasoning", "description": "Reasoning and logic evolution layer"},
    {"id": 9, "name": "learning", "description": "Machine learning evolution layer"},
    {"id": 10, "name": "adaptation", "description": "Adaptation and resilience layer"},
    {"id": 11, "name": "integration", "description": "Integration and orchestration layer"},
]

# Default parameters for each layer
DEFAULT_LAYER_PARAMS = {
    0: {"param_space": 100, "mutation_strength": 0.05},
    1: {"strategy_types": ["greedy", "exploratory", "balanced"], "depth": 3},
    2: {"skill_categories": ["technical", "creative", "social"], "learning_rate": 0.1},
    3: {"config_dimensions": ["performance", "reliability", "scalability"]},
    4: {"code_languages": ["python", "javascript", "rust"], "complexity_limit": 1000},
    5: {"memory_types": ["episodic", "semantic", "procedural"], "capacity": 10000},
    6: {"protocol_types": ["sync", "async", "broadcast"], "latency_target": 100},
    7: {"sensor_modalities": ["visual", "auditory", "textual"], "resolution": 1024},
    8: {"reasoning_modes": ["deductive", "inductive", "abductive"], "depth": 5},
    9: {"learning_algorithms": ["gradient", "evolutionary", "bayesian"], "batch_size": 32},
    10: {"adaptation_rate": 0.2, "resilience_threshold": 0.7},
    11: {"integration_protocols": ["REST", "gRPC", "message_queue"], "timeout": 5000},
}


def get_layer_config(layer_id: int) -> LayerConfig:
    """Get configuration for a specific layer."""
    layer_def = next((l for l in LAYER_DEFINITIONS if l["id"] == layer_id), None)
    if not layer_def:
        raise ValueError(f"Layer with id {layer_id} not found")
    
    params = DEFAULT_LAYER_PARAMS.get(layer_id, {})
    return LayerConfig(
        id=layer_def["id"],
        name=layer_def["name"],
        parameters=params,
        validation_rules=[f"validate_{layer_def['name']}_rules"],
        evaluation_metrics=[f"evaluate_{layer_def['name']}_metrics"],
    )


def get_all_layer_configs() -> List[LayerConfig]:
    """Get configurations for all 12 layers."""
    return [get_layer_config(i) for i in range(12)]


def get_layer_by_name(name: str) -> LayerConfig:
    """Get layer configuration by name."""
    layer_def = next((l for l in LAYER_DEFINITIONS if l["name"] == name), None)
    if not layer_def:
        raise ValueError(f"Layer with name '{name}' not found")
    return get_layer_config(layer_def["id"])


# Export all layers
ALL_LAYERS = get_all_layer_configs()
