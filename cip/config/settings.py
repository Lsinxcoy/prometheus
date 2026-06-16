"""All configuration with Pydantic for CIP Hermes v2."""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class LayerConfig(BaseModel):
    """Configuration for a single evolution layer."""
    id: int
    name: str
    enabled: bool = True
    mutation_rate: float = 0.1
    validation_rules: List[str] = Field(default_factory=list)
    evaluation_metrics: List[str] = Field(default_factory=list)
    parameters: Dict[str, Any] = Field(default_factory=dict)


class DirectionConfig(BaseModel):
    """Configuration for an evolution direction."""
    id: int
    name: str
    weight: float = 1.0
    target_layers: List[int] = Field(default_factory=list)
    strategies: List[str] = Field(default_factory=list)
    parameters: Dict[str, Any] = Field(default_factory=dict)


class SystemSettings(BaseModel):
    """System-wide settings for CIP Hermes v2."""
    # Core system settings
    system_name: str = "CIP Hermes v2"
    version: str = "2.0.0"
    debug: bool = False
    log_level: str = "INFO"
    
    # Evolution settings
    max_iterations: int = 1000
    convergence_threshold: float = 1e-6
    population_size: int = 50
    
    # Integration settings
    minerva_v2_enabled: bool = True
    minerva_v2_endpoint: str = "http://localhost:8000"
    minerva_v2_api_key: Optional[str] = None
    
    # Resource limits
    max_memory_mb: int = 4096
    max_cpu_cores: int = 8
    timeout_seconds: int = 300
    
    # Paths
    data_dir: str = "./data"
    logs_dir: str = "./logs"
    models_dir: str = "./models"
    
    # Layer configurations
    layers: List[LayerConfig] = Field(default_factory=list)
    
    # Direction configurations
    directions: List[DirectionConfig] = Field(default_factory=list)
    
    class Config:
        env_prefix = "CIP_HERMES_"
        env_nested_delimiter = "__"


class GoalSettings(BaseModel):
    """Goal management settings."""
    enabled: bool = True
    max_active_goals: int = 10
    goal_evaluation_interval: int = 100
    priority_weights: Dict[str, float] = Field(default_factory=dict)


class SafetySettings(BaseModel):
    """Safety and monitoring settings."""
    safety_checks_enabled: bool = True
    max_resource_usage: float = 0.8
    alert_threshold: float = 0.9
    monitoring_interval: int = 30


def load_settings() -> SystemSettings:
    """Load settings from environment and files."""
    return SystemSettings()


def get_default_layer_configs() -> List[LayerConfig]:
    """Get default configurations for all 12 layers."""
    return [
        LayerConfig(id=i, name=f"Layer_{i}")
        for i in range(12)
    ]


def get_default_direction_configs() -> List[DirectionConfig]:
    """Get default configurations for 3 directions."""
    return [
        DirectionConfig(id=i, name=f"Direction_{i}")
        for i in range(3)
    ]
