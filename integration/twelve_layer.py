"""
12-Layer Evolution Integration for Prometheus

Integrates Minerva V2's 12-layer BEAM architecture with CIP's guided evolution loop.
Each layer has specific evolution parameters, validators, and mutators.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from enum import Enum
from abc import ABC, abstractmethod

from prometheus.cip.config.layers_config import (
    LayerConfig, LAYER_DEFINITIONS, DEFAULT_LAYER_PARAMS,
    get_layer_config, get_all_layer_configs, get_layer_by_name
)
from prometheus.cip.core.direction import DirectionType

# Import Minerva types
try:
    from minerva import (
        get_store, get_hybrid_search, get_event_bus,
        Node, Edge, NodeType, EdgeType, Modality,
        MemoryScope, MemoryLayer, Provenance,
        create_episode_node, generate_uuidv7
    )
    from minerva.schema import VectorBackend
    MINERVA_AVAILABLE = True
except ImportError:
    MINERVA_AVAILABLE = False


class EvolutionStratum(Enum):
    """Evolution strata matching Minerva's 12 layers"""
    META_PARAMS = 0      # L0: Meta-parameter evolution
    STRATEGY = 1         # L1: Strategy evolution
    SKILL = 2            # L2: Skill acquisition
    CONFIG = 3           # L3: Configuration evolution
    CODE = 4             # L4: Code generation
    MEMORY = 5           # L5: Memory management
    COMMUNICATION = 6    # L6: Communication protocol
    PERCEPTION = 7       # L7: Perception/sensing
    REASONING = 8        # L8: Reasoning/logic
    LEARNING = 9         # L9: ML evolution
    ADAPTATION = 10      # L10: Adaptation/resilience
    INTEGRATION = 11     # L11: Integration/orchestration


@dataclass
class LayerEvolutionState:
    """Runtime state for a single evolution layer"""
    stratum: EvolutionStratum
    config: Any  # LayerConfig
    current_fitness: float = 0.0
    best_fitness: float = 0.0
    generations_since_improvement: int = 0
    total_mutations: int = 0
    successful_mutations: int = 0
    last_direction: Optional[Any] = None
    frozen: bool = False  # If True, layer stops evolving


class LayerMutator(ABC):
    """Abstract base for layer-specific mutation operators"""
    
    @abstractmethod
    def mutate(self, genome: Any, params: Dict[str, Any]) -> Any:
        """Apply mutation to genome"""
        pass
    
    @abstractmethod
    def validate(self, candidate: Any, params: Dict[str, Any]) -> bool:
        """Validate mutation candidate"""
        pass


class LayerValidator(ABC):
    """Abstract base for layer-specific validators"""
    
    @abstractmethod
    def evaluate(self, candidate: Any, baseline: Any) -> float:
        """Evaluate fitness of candidate vs baseline"""
        pass


class TwelveLayerEvolutionEngine:
    """
    Orchestrates evolution across all 12 layers.
    
    Each layer operates semi-independently with:
    - Layer-specific mutator/validator
    - Layer-specific fitness function
    - Cross-layer dependency management
    - Promotion/demotion between layers
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.layers: Dict[int, LayerEvolutionState] = {}
        self.mutators: Dict[int, LayerMutator] = {}
        self.validators: Dict[int, LayerValidator] = {}
        self.cross_layer_edges: Dict[int, List[int]] = {}  # layer -> [dependent_layers]
        
        # Initialize all 12 layers
        for layer_cfg in get_all_layer_configs():
            stratum = EvolutionStratum(layer_cfg.id)
            self.layers[layer_cfg.id] = LayerEvolutionState(
                stratum=stratum,
                config=layer_cfg,
            )
            self._init_layer_components(layer_cfg.id)
        
        # Define cross-layer dependencies
        self._init_cross_layer_dependencies()
    
    def _init_layer_components(self, layer_id: int):
        """Initialize mutator and validator for a layer"""
        if layer_id == 0:  # META_PARAMS
            self.mutators[0] = MetaParamsMutator()
            self.validators[0] = MetaParamsValidator()
        elif layer_id == 1:  # STRATEGY
            self.mutators[1] = StrategyMutator()
            self.validators[1] = StrategyValidator()
        elif layer_id == 2:  # SKILL
            self.mutators[2] = SkillMutator()
            self.validators[2] = SkillValidator()
        elif layer_id == 3:  # CONFIG
            self.mutators[3] = ConfigMutator()
            self.validators[3] = ConfigValidator()
        elif layer_id == 4:  # CODE
            self.mutators[4] = CodeMutator()
            self.validators[4] = CodeValidator()
        # ... other layers would be implemented similarly
    
    def _init_cross_layer_dependencies(self):
        """Define cross-layer dependencies for coordinated evolution"""
        # L0 (meta) affects all layers
        # L1 (strategy) affects L2, L3, L4
        # L2 (skill) affects L4 (code)
        # L5 (memory) affects all
        # L11 (integration) depends on all
        self.cross_layer_edges = {
            0: list(range(1, 12)),  # Meta params affect all
            1: [2, 3, 4],           # Strategy -> Skill, Config, Code
            2: [4],                  # Skill -> Code
            3: [4],                  # Config -> Code
            4: [6, 11],              # Code -> Communication, Integration
            5: list(range(12)),     # Memory affects all
            6: [11],                 # Communication -> Integration
            7: [8, 9],               # Perception -> Reasoning, Learning
            8: [9, 10],              # Reasoning -> Learning, Adaptation
            9: [10, 11],             # Learning -> Adaptation, Integration
            10: [11],                 # Adaptation -> Integration
            11: [],                  # Integration is sink
        }
    
    def evolve_layer(self, layer_id: int, current_genome: Any, direction: str) -> Any:
        """Evolve a specific layer"""
        if layer_id not in self.layers:
            raise ValueError(f"Layer {layer_id} not found")
        
        state = self.layers[layer_id]
        if state.frozen:
            return current_genome
        
        mutator = self.mutators.get(layer_id)
        if not mutator:
            raise ValueError(f"No mutator for layer {layer_id}")
        
        params = DEFAULT_LAYER_PARAMS.get(layer_id, {})
        mutated = mutator.mutate(current_genome, {**params, "direction": direction})
        
        # Validate
        validator = self.validators.get(layer_id)
        if validator and not validator.validate(mutated, {}):
            return current_genome  # Reject invalid mutation
        
        state.total_mutations += 1
        return mutated
    
    def evaluate_layer(self, layer_id: int, candidate: Any, baseline: Any = None) -> float:
        """Evaluate fitness for a layer"""
        state = self.layers[layer_id]
        validator = self.validators.get(layer_id)
        if not validator:
            return 0.0
        
        fitness = validator.evaluate(candidate, baseline)
        state.current_fitness = fitness
        
        if fitness > state.best_fitness:
            state.best_fitness = fitness
            state.generations_since_improvement = 0
        else:
            state.generations_since_improvement += 1
        
        return fitness
    
    def get_layer_status(self, layer_id: int) -> Dict[str, Any]:
        state = self.layers[layer_id]
        return {
            "layer_id": layer_id,
            "name": LAYER_DEFINITIONS[layer_id]["name"] if layer_id < len(LAYER_DEFINITIONS) else f"L{layer_id}",
            "fitness": state.current_fitness,
            "best_fitness": state.best_fitness,
            "generations": state.generations_since_improvement,
            "total_mutations": state.total_mutations,
            "success_rate": state.successful_mutations / max(state.total_mutations, 1),
            "frozen": state.frozen,
            "direction": state.last_direction,
        }
    
    def get_all_status(self) -> Dict[int, Dict[str, Any]]:
        return {lid: self.get_layer_status(lid) for lid in self.layers}
    
    def freeze_layer(self, layer_id: int):
        """Freeze a layer to stop evolution"""
        if layer_id in self.layers:
            self.layers[layer_id].frozen = True
    
    def unfreeze_layer(self, layer_id: int):
        """Unfreeze a layer to resume evolution"""
        if layer_id in self.layers:
            self.layers[layer_id].frozen = False
    
    def check_promotion_readiness(self, layer_id: int) -> bool:
        """Check if layer is ready for promotion to next tier"""
        state = self.layers[layer_id]
        # Promote if fitness > 0.8 and stable for 10 generations
        return state.current_fitness > 0.8 and state.generations_since_improvement < 10
    
    def get_evolution_plan(self, target_layer: Optional[int] = None) -> Dict[str, Any]:
        """Generate evolution plan for specified or all layers"""
        plan = {"layers": {}, "sequence": []}
        
        layers_to_evolve = [target_layer] if target_layer is not None else list(self.layers.keys())
        
        for layer_id in layers_to_evolve:
            state = self.layers[layer_id]
            plan["layers"][layer_id] = {
                "name": LAYER_DEFINITIONS[layer_id]["name"] if layer_id < len(LAYER_DEFINITIONS) else f"L{layer_id}",
                "current_fitness": state.current_fitness,
                "target_fitness": 0.9,
                "ready_for_promotion": self.check_promotion_readiness(layer_id),
                "recommended_direction": self._recommend_direction(state),
            }
        
        # Determine evolution sequence based on dependencies
        plan["sequence"] = self._topological_sort(target_layer)
        return plan
    
    def _recommend_direction(self, state: LayerEvolutionState) -> str:
        """Recommend evolution direction based on state"""
        if state.current_fitness < 0.3:
            return "reverse"  # Roll back
        elif state.generations_since_improvement > 20:
            return "lateral"  # Explore new paths
        else:
            return "forward"  # Continue optimizing
    
    def _topological_sort(self, target: Optional[int]) -> List[int]:
        """Topological sort of layers based on dependencies"""
        # Simple implementation - in practice use proper topological sort
        if target is None:
            return list(range(12))
        else:
            # Return path from L0 to target
            return list(range(target + 1))


# ==================== Layer-Specific Mutators ====================

class MetaParamsMutator(LayerMutator):
    """Mutates meta-evolution parameters (L0)"""
    def mutate(self, genome: Any, params: Dict) -> Any:
        # Mutate mutation rates, selection pressures, etc.
        return genome
    
    def validate(self, candidate: Any, params: Dict) -> bool:
        # Validate meta-params are in valid ranges
        return True


class MetaParamsValidator(LayerValidator):
    def evaluate(self, candidate: Any, baseline: Any = None) -> float:
        return 0.5  # Placeholder


class StrategyMutator(LayerMutator):
    """Mutates strategy parameters (L1)"""
    def mutate(self, genome: Any, params: Dict) -> Any:
        # Mutate strategy types, depths, etc.
        return genome
    
    def validate(self, candidate: Any, params: Dict) -> bool:
        return True


class StrategyValidator(LayerValidator):
    def evaluate(self, candidate: Any, baseline: Any = None) -> float:
        return 0.5


class SkillMutator(LayerMutator):
    """Mutates skill definitions (L2)"""
    def mutate(self, genome: Any, params: Dict) -> Any:
        # Mutate skill definitions, triggers, workflows
        return genome
    
    def validate(self, candidate: Any, params: Dict) -> bool:
        return True


class SkillValidator(LayerValidator):
    def evaluate(self, candidate: Any, baseline: Any = None) -> float:
        # Evaluate based on task performance improvement
        return 0.5


class ConfigMutator(LayerMutator):
    """Mutates configuration parameters (L3)"""
    def mutate(self, genome: Any, params: Dict) -> Any:
        # Mutate config YAML, profiles, env vars
        return genome
    
    def validate(self, candidate: Any, params: Dict) -> bool:
        return True


class ConfigValidator(LayerValidator):
    def evaluate(self, candidate: Any, baseline: Any = None) -> float:
        return 0.5


class CodeMutator(LayerMutator):
    """Mutates code (L4) - decimal implementation in CIP organs"""
    def mutate(self, genome: Any, params: Dict) -> Any:
        # Delegate to Darwin organ (code mutation)
        return genome
    
    def validate(self, candidate: Any, params: Dict) -> bool:
        return True


class CodeValidator(LayerValidator):
    def evaluate(self, candidate: Any, baseline: Any = None) -> float:
        # Use CIP's pool (sandbox) evaluation
        return 0.5


# Factory function
def create_twelve_layer_engine(config: Optional[Dict[str, Any]] = None) -> TwelveLayerEvolutionEngine:
    return TwelveLayerEvolutionEngine(config)
