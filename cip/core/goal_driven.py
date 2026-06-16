"""Goal-driven evolution for CIP Hermes v2."""

from typing import Any, Dict, List, Optional
from dataclasses import dataclass
import time
import logging
from .goal_system import GoalManager, Goal, GoalPriority, GoalStatus
from prometheus.cip.config.settings import SystemSettings, load_settings
from prometheus.cip.config.layers_config import get_layer_config, ALL_LAYERS
from prometheus.cip.config.directions_config import get_direction_config, ALL_DIRECTIONS


logger = logging.getLogger(__name__)


@dataclass
class EvolutionStep:
    """Result of a single evolution step."""
    layer_id: int
    direction_id: int
    goal_id: str
    success: bool
    improvement: float
    timestamp: float
    metadata: Dict[str, Any]


class GoalDrivenEvolution:
    """Goal-driven evolution system that uses goals to guide evolution."""
    
    def __init__(self, settings: Optional[SystemSettings] = None):
        self.settings = settings or load_settings()
        self.goal_manager = GoalManager(max_active_goals=10)
        self.evolution_history: List[EvolutionStep] = []
        self.current_iteration = 0
        
        # Initialize layer and direction configs
        self.layers = ALL_LAYERS
        self.directions = ALL_DIRECTIONS
        
        # State tracking
        self.layer_states: Dict[int, Dict[str, Any]] = {}
        self.direction_states: Dict[int, Dict[str, Any]] = {}
        
        # Initialize states
        for layer in self.layers:
            self.layer_states[layer.id] = {
                "best_score": 0.0,
                "iteration": 0,
                "mutations": [],
            }
        
        for direction in self.directions:
            self.direction_states[direction.id] = {
                "progress": 0.0,
                "achievements": [],
            }
    
    def create_evolution_goal(
        self,
        name: str,
        target_metrics: Dict[str, float],
        target_layers: Optional[List[int]] = None,
        target_directions: Optional[List[int]] = None,
        priority: GoalPriority = GoalPriority.HIGH,
    ) -> Goal:
        """Create a goal for evolution."""
        goal = self.goal_manager.create_goal(
            name=name,
            description=f"Evolution goal: {name}",
            priority=priority,
            target_metrics=target_metrics,
            target_layers=target_layers or [l.id for l in self.layers],
            target_directions=target_directions or [d.id for d in self.directions],
        )
        
        # Auto-activate if possible
        self.goal_manager.activate_goal(goal.id)
        
        logger.info(f"Created evolution goal: {goal.name} (ID: {goal.id})")
        return goal
    
    def select_next_action(self) -> Optional[Dict[str, Any]]:
        """Select next evolution action based on active goals."""
        active_goals = self.goal_manager.get_active_goals()
        if not active_goals:
            return None
        
        # Select goal with highest priority
        goal = max(active_goals, key=lambda g: g.priority.value)
        
        # Select layer based on goal's target layers
        if goal.target_layers:
            layer_id = goal.target_layers[0]  # Simple selection
        else:
            layer_id = self.layers[0].id
        
        # Select direction based on goal's target directions
        if goal.target_directions:
            direction_id = goal.target_directions[0]
        else:
            direction_id = self.directions[0].id
        
        return {
            "goal_id": goal.id,
            "layer_id": layer_id,
            "direction_id": direction_id,
            "priority": goal.priority.value,
        }
    
    def execute_evolution_step(
        self,
        goal_id: str,
        layer_id: int,
        direction_id: int,
    ) -> EvolutionStep:
        """Execute a single evolution step."""
        start_time = time.time()
        
        # Get configs
        layer_config = get_layer_config(layer_id)
        direction_config = get_direction_config(direction_id)
        
        # Simulate evolution step (in real implementation, this would call layer.mutate etc.)
        success = True
        improvement = 0.1  # Simulated improvement
        
        # Update states
        self.layer_states[layer_id]["iteration"] += 1
        self.layer_states[layer_id]["mutations"].append({
            "timestamp": start_time,
            "improvement": improvement,
            "success": success,
        })
        
        # Update direction progress
        self.direction_states[direction_id]["progress"] += improvement
        
        # Create step result
        step = EvolutionStep(
            layer_id=layer_id,
            direction_id=direction_id,
            goal_id=goal_id,
            success=success,
            improvement=improvement,
            timestamp=start_time,
            metadata={
                "layer_name": layer_config.name,
                "direction_name": direction_config.name,
                "iteration": self.current_iteration,
            },
        )
        
        self.evolution_history.append(step)
        self.current_iteration += 1
        
        # Update goal progress
        self.goal_manager.update_progress(
            goal_id,
            {f"layer_{layer_id}_score": improvement},
        )
        
        logger.info(
            f"Evolution step {self.current_iteration}: "
            f"Layer {layer_config.name}, Direction {direction_config.name}, "
            f"Improvement: {improvement:.3f}"
        )
        
        return step
    
    def run_evolution_cycle(self, max_steps: int = 100) -> List[EvolutionStep]:
        """Run a complete evolution cycle."""
        steps = []
        
        for _ in range(max_steps):
            # Select next action
            action = self.select_next_action()
            if not action:
                logger.info("No active goals, stopping evolution cycle")
                break
            
            # Execute step
            step = self.execute_evolution_step(
                goal_id=action["goal_id"],
                layer_id=action["layer_id"],
                direction_id=action["direction_id"],
            )
            steps.append(step)
            
            # Check if goal is completed
            goal = self.goal_manager.get_goal_by_id(action["goal_id"])
            if goal and goal.progress >= 1.0:
                self.goal_manager.complete_goal(action["goal_id"], success=True)
                logger.info(f"Goal completed: {goal.name}")
        
        return steps
    
    def get_status(self) -> Dict[str, Any]:
        """Get current evolution status."""
        active_goals = self.goal_manager.get_active_goals()
        pending_goals = self.goal_manager.get_pending_goals()
        
        return {
            "current_iteration": self.current_iteration,
            "active_goals": len(active_goals),
            "pending_goals": len(pending_goals),
            "total_steps": len(self.evolution_history),
            "layer_stats": {
                layer.id: {
                    "name": layer.name,
                    "iterations": self.layer_states[layer.id]["iteration"],
                    "mutations": len(self.layer_states[layer.id]["mutations"]),
                }
                for layer in self.layers
            },
            "direction_stats": {
                direction.id: {
                    "name": direction.name,
                    "progress": self.direction_states[direction.id]["progress"],
                }
                for direction in self.directions
            },
        }
    
    def reset(self):
        """Reset the evolution system."""
        self.goal_manager = GoalManager(max_active_goals=10)
        self.evolution_history.clear()
        self.current_iteration = 0
        
        # Reset states
        for layer in self.layers:
            self.layer_states[layer.id] = {
                "best_score": 0.0,
                "iteration": 0,
                "mutations": [],
            }
        
        for direction in self.directions:
            self.direction_states[direction.id] = {
                "progress": 0.0,
                "achievements": [],
            }
        
        logger.info("Evolution system reset")
