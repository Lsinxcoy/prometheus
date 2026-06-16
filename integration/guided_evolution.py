"""
Guided Evolution Loop for Prometheus

Orchestrates the complete evolution cycle using Life orchestrator:
1. Goal-driven selection (which layer/direction)
2. 5-organ pipeline execution (taotie → nuwa → darwin → pool → guard)
3. Memory storage & pattern extraction
4. Direction selection & adaptation
5. Layer promotion/demotion
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from enum import Enum
from collections import deque

try:
    from minerva import get_store, get_event_bus, get_hybrid_search, get_consolidation
    MINERVA_AVAILABLE = True
except ImportError:
    MINERVA_AVAILABLE = False

try:
    from prometheus.cip.organs import Life
    from prometheus.cip.organs.base import OrganEnv
    from prometheus.cip.core.direction import DirectionType, DirectionConfig, create_direction
    from prometheus.integration.evolution_memory import EvolutionMemory, create_evolution_memory, MemoryTier
    from prometheus.integration.direction_selector import DirectionSelector, DirectionContext, DirectionType, create_direction_selector
    from prometheus.integration.cip_minerva_integration import CIPMinervaIntegration
    CIP_AVAILABLE = True
except ImportError:
    CIP_AVAILABLE = False


class EvolutionPhase(Enum):
    IDLE = "idle"
    SELECT = "select"
    INGEST = "ingest"
    CREATE = "create"
    MUTATE = "mutate"
    VALIDATE = "validate"
    DECIDE = "decide"
    MEMORIZE = "memorize"
    COMPLETE = "complete"


@dataclass
class EvolutionGoal:
    """Evolution goal for a specific layer"""
    layer_id: int
    layer_name: str
    target_metrics: Dict[str, float] = field(default_factory=dict)
    target_fitness: float = 0.8
    max_iterations: int = 100
    timeout_seconds: int = 3600
    priority: int = 1
    
    # Constraints
    allowed_directions: List[str] = field(default_factory=lambda: ["forward", "lateral"])
    forbidden_mutations: List[str] = field(default_factory=list)
    budget_tokens: int = 10000


@dataclass
class EvolutionResult:
    """Result of one evolution cycle"""
    goal: EvolutionGoal
    success: bool
    final_fitness: float
    iterations: int
    direction_used: str
    duration_seconds: float
    memory_entries: List[str] = field(default_factory=list)
    error: Optional[str] = None


class GuidedEvolutionLoop:
    """
    Complete guided evolution orchestrator using Life orchestrator (5 organs).
    
    Integrates:
    - 5 Organ pipeline (Taotie/Nuwa/Darwin/Pool/Guard) via Life
    - Evolution Memory (3-tier L1/L2/L3)
    - Direction Selector (Forward/Lateral/Reverse)
    - Minerva V2 Integration
    - Goal Management
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.logger = logging.getLogger(__name__)
        
        # Core components
        self.life: Optional[Life] = None
        self.memory = create_evolution_memory()
        self.direction_selector = create_direction_selector()
        self.minerva_integration: Optional[CIPMinervaIntegration] = None
        
        # Goal management
        self.active_goals: Dict[int, EvolutionGoal] = {}
        self.completed_goals: deque[EvolutionResult] = deque(maxlen=100)
        
        # State
        self.running = False
        self.current_phase = EvolutionPhase.IDLE
        self._phase_callbacks: Dict[EvolutionPhase, List[callable]] = {}
        
        # Stats
        self.stats = {
            "total_cycles": 0,
            "successful_cycles": 0,
            "failed_cycles": 0,
            "total_memory_entries": 0,
            "direction_usage": {d.name: 0 for d in DirectionType},
        }
        
        # Initialize components
        self._init_components()
    
    def _init_components(self):
        """Initialize all components"""
        if CIP_AVAILABLE:
            # Initialize Life (5 organs) with proper environment
            from prometheus.cip.organs.base import OrganEnv
            self.life = Life(OrganEnv())
            
            # Initialize Minerva integration
            if MINERVA_AVAILABLE:
                self.minerva_integration = CIPMinervaIntegration()
                self.memory.set_minerva_integration(self.minerva_integration)
            
            self.logger.info("Guided evolution loop components initialized")
        else:
            self.logger.warning("CIP components not available - running in demo mode")
    
    def add_phase_callback(self, phase: EvolutionPhase, callback: callable):
        """Register callback for phase transitions"""
        if phase not in self._phase_callbacks:
            self._phase_callbacks[phase] = []
        self._phase_callbacks[phase].append(callback)
    
    def _emit_phase(self, phase: EvolutionPhase, data: Dict[str, Any] = None):
        """Emit phase transition"""
        self.current_phase = phase
        for cb in self._phase_callbacks.get(phase, []):
            try:
                cb(data or {})
            except Exception as e:
                self.logger.error(f"Phase callback error: {e}")
    
    # ==================== Goal Management ====================
    
    def add_goal(self, goal: EvolutionGoal) -> int:
        """Add evolution goal for a layer"""
        goal_id = goal.layer_id  # Use layer_id as goal ID
        self.active_goals[goal_id] = goal
        self.logger.info(f"Added evolution goal for layer {goal.layer_name} (ID: {goal_id})")
        return goal_id
    
    def remove_goal(self, goal_id: int) -> bool:
        """Remove active goal"""
        if goal_id in self.active_goals:
            del self.active_goals[goal_id]
            return True
        return False
    
    def get_active_goals(self) -> List[EvolutionGoal]:
        return list(self.active_goals.values())
    
    # ==================== Main Evolution Loop ====================
    
    def run_evolution_cycle(self, goal: EvolutionGoal) -> EvolutionResult:
        """Run complete evolution cycle for a goal using Life orchestrator"""
        start_time = time.time()
        self.running = True
        
        self.logger.info(f"Starting evolution for layer {goal.layer_name} (target: {goal.target_fitness})")
        
        result = EvolutionResult(
            goal=goal,
            success=False,
            final_fitness=0.0,
            iterations=0,
            direction_used="none",
            duration_seconds=0.0,
        )
        
        try:
            # Prepare context for Life orchestrator
            raw_artifact = json.dumps({
                "target_fitness": goal.target_fitness,
                "layer_id": goal.layer_id,
                "layer_name": goal.layer_name,
            })
            
            # Run the full 5-organ pipeline via Life orchestrator
            life_result = asyncio.run(self.life.run(raw_artifact=json.dumps({
                "target_fitness": goal.target_fitness,
                "layer_id": goal.layer_id,
                "layer_name": goal.layer_name,
            })))
            
            # Extract results from life result
            ctx = life_result.get("context")
            manifest = life_result.get("manifest_dict", {})
            summary = life_result.get("summary", {})
            
            # Extract fitness from genome in context
            current_fitness = 0.0
            if ctx:
                genome = ctx.retrieve("genome")
                if genome and hasattr(genome, "fitness_score"):
                    current_fitness = float(genome.fitness_score)
                else:
                    current_fitness = ctx.retrieve("fitness", 0.0)
            else:
                current_fitness = 0.0
            
            # Extract direction from manifest
            direction_used = "FORWARD"
            manifest_dict = life_result.get("manifest_dict", {})
            if manifest.get("promoted"):
                direction_used = "FORWARD"
            elif manifest.get("held"):
                direction_used = "LATERAL"
            else:
                direction_used = "REVERSE"
            
            summary = life_result.get("summary", {})
            result = EvolutionResult(
                goal=goal,
                success=False,
                final_fitness=0.0,
                iterations=0,
                direction_used="none",
                duration_seconds=0.0,
            )
            
            result.iterations = len(summary.get("stages", []))
            result.final_fitness = current_fitness
            result.direction_used = direction_used
            result.duration_seconds = time.time() - start_time
            result.success = current_fitness >= goal.target_fitness
            
            # Memory storage
            entry_id = self.memory.store(
                layer_id=goal.layer_id,
                direction=direction_used,
                mutation_type="pipeline",
                success=result.success,
                score=current_fitness,
                fitness_improvement=current_fitness,
                generations=result.iterations,
                key_factors=["pipeline"],
                context={
                    "goal_target": goal.target_fitness,
                    "iterations": result.iterations,
                    "direction": direction_used,
                    "run_id": life_result.get("run_id"),
                },
                importance=0.8 if result.success else 0.3,
            )
            
            print(f"DEBUG: memory.store() returned entry_id='{entry_id}' (type={type(entry_id)})")
            
            # Store entry_id in result
            result.memory_entries = [entry_id] if entry_id else []
            
            # Also store in Minerva
            if self.minerva_integration:
                self.minerva_integration.record_evolution_step(
                    layer_id=goal.layer_id,
                    direction=direction_used,
                    mutation_type="pipeline",
                    input_state={"target_fitness": goal.target_fitness},
                    output_state={"fitness": current_fitness, "iterations": result.iterations},
                    success=result.success,
                    score=current_fitness,
                    fitness_improvement=current_fitness,
                    generations=result.iterations,
                )
            
            # Record direction outcome
            self.direction_selector.record_outcome(
                goal.layer_id,
                DirectionType[direction_used.upper()],
                result.success,
                current_fitness
            )
            
            self.stats["direction_usage"][direction_used] =                 self.stats["direction_usage"].get(direction_used, 0) + 1
            
            if current_fitness >= goal.target_fitness:
                self.stats["successful_cycles"] += 1
                self.logger.info(f"Evolution succeeded! Fitness: {result.final_fitness:.3f}")
            else:
                self.stats["failed_cycles"] += 1
            
            result.duration_seconds = time.time() - start_time
            result.direction_used = direction_used
            result.iterations = result.iterations
            result.final_fitness = current_fitness
            result.duration_seconds = time.time() - start_time
            result.success = current_fitness >= goal.target_fitness
            
        except Exception as e:
            result.error = str(e)
            result.duration_seconds = time.time() - start_time
            self.logger.error(f"Evolution error: {e}")
        
        finally:
            self.running = False
            self.stats["total_cycles"] += 1
            result.duration_seconds = time.time() - start_time
            self.completed_goals.append(result)
        
        self._emit_phase(EvolutionPhase.COMPLETE, {"result": result})
        return result
    
    def run_continuous(self, check_interval: int = 300):
        """Run continuous evolution for all active goals"""
        self.logger.info("Starting continuous evolution mode")
        self.running = True
        
        while self.running:
            for goal_id, goal in list(self.active_goals.items()):
                if not self.running:
                    break
                self.run_evolution_cycle(goal)
                time.sleep(1)  # Brief pause between cycles
            time.sleep(check_interval)

    def stop(self):
        """Stop evolution loop"""
        self.running = False
        self.logger.info("Evolution loop stopped")

    def get_status(self) -> Dict[str, Any]:
        return {
            "running": self.running,
            "current_phase": self.current_phase.value,
            "active_goals": len(self.active_goals),
            "stats": self.stats,
            "memory_stats": self.memory.get_stats(),
            "direction_stats": self.direction_selector.get_selection_stats(),
        }

    def get_layer_status(self, layer_id: int) -> Dict[str, Any]:
        """Get detailed status for a layer"""
        return {
            "layer_id": layer_id,
            "memory": self.memory.get_layer_memory_stats(layer_id),
            "knowledge": self.memory.export_layer_knowledge(layer_id),
        }


# Convenience function
def create_guided_evolution(config: Optional[Dict[str, Any]] = None) -> GuidedEvolutionLoop:
    return GuidedEvolutionLoop(config)
