"""
Prometheus Integration Layer

Core integration modules:
- cip_minerva_integration: CIP + Minerva V2 fusion
- evolution_memory: 3-tier evolution memory system
- direction_selector: 3-direction smart selector
- guided_evolution: Complete guided evolution loop
- twelve_layer: 12-layer evolution engine
"""

from .cip_minerva_integration import CIPMinervaIntegration, EvolutionRecord, EvolutionEventType, create_cip_minerva_integration
from .evolution_memory import EvolutionMemory, EvolutionMemoryEntry, MemoryTier, create_evolution_memory
from .direction_selector import DirectionSelector, DirectionContext, DirectionType, create_direction_selector
from .guided_evolution import GuidedEvolutionLoop, EvolutionGoal, EvolutionResult, EvolutionPhase, create_guided_evolution
from .twelve_layer import (
    EvolutionStratum, LayerEvolutionState, LayerMutator, LayerValidator,
    TwelveLayerEvolutionEngine, create_twelve_layer_engine
)

__all__ = [
    "CIPMinervaIntegration",
    "EvolutionRecord",
    "EvolutionEventType",
    "create_cip_minerva_integration",
    "EvolutionMemory",
    "EvolutionMemoryEntry",
    "MemoryTier",
    "create_evolution_memory",
    "DirectionSelector",
    "DirectionContext",
    "DirectionType",
    "create_direction_selector",
    "GuidedEvolutionLoop",
    "EvolutionGoal",
    "EvolutionResult",
    "EvolutionPhase",
    "create_guided_evolution",
    "EvolutionStratum",
    "LayerEvolutionState",
    "LayerMutator",
    "LayerValidator",
    "TwelveLayerEvolutionEngine",
    "create_twelve_layer_engine",
]

__version__ = "2.0.0"
