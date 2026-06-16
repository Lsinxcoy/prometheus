"""Goal management system for CIP Hermes v2."""

from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


class GoalStatus(Enum):
    """Goal status enumeration."""
    PENDING = "pending"
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class GoalPriority(Enum):
    """Goal priority levels."""
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4


@dataclass
class Goal:
    """Goal definition."""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    description: str = ""
    status: GoalStatus = GoalStatus.PENDING
    priority: GoalPriority = GoalPriority.MEDIUM
    
    # Target metrics
    target_metrics: Dict[str, float] = field(default_factory=dict)
    current_metrics: Dict[str, float] = field(default_factory=dict)
    
    # Associated layers and directions
    target_layers: List[int] = field(default_factory=list)
    target_directions: List[int] = field(default_factory=list)
    
    # Progress tracking
    progress: float = 0.0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    
    # Constraints
    max_iterations: int = 1000
    timeout_seconds: int = 3600
    resource_budget: Dict[str, float] = field(default_factory=dict)


class GoalManager:
    """Goal management system."""
    
    def __init__(self, max_active_goals: int = 10):
        self.max_active_goals = max_active_goals
        self.goals: Dict[str, Goal] = {}
        self.completed_goals: List[Goal] = []
    
    def create_goal(
        self,
        name: str,
        description: str = "",
        priority: GoalPriority = GoalPriority.MEDIUM,
        target_metrics: Optional[Dict[str, float]] = None,
        target_layers: Optional[List[int]] = None,
        target_directions: Optional[List[int]] = None,
    ) -> Goal:
        """Create a new goal."""
        goal = Goal(
            name=name,
            description=description,
            priority=priority,
            target_metrics=target_metrics or {},
            target_layers=target_layers or [],
            target_directions=target_directions or [],
        )
        self.goals[goal.id] = goal
        return goal
    
    def activate_goal(self, goal_id: str) -> bool:
        """Activate a pending goal."""
        if goal_id not in self.goals:
            return False
        
        goal = self.goals[goal_id]
        if goal.status != GoalStatus.PENDING:
            return False
        
        active_count = sum(
            1 for g in self.goals.values()
            if g.status == GoalStatus.ACTIVE
        )
        if active_count >= self.max_active_goals:
            return False
        
        goal.status = GoalStatus.ACTIVE
        goal.updated_at = time.time()
        return True
    
    def update_progress(
        self,
        goal_id: str,
        current_metrics: Dict[str, float],
    ) -> bool:
        """Update goal progress with current metrics."""
        if goal_id not in self.goals:
            return False
        
        goal = self.goals[goal_id]
        if goal.status != GoalStatus.ACTIVE:
            return False
        
        goal.current_metrics.update(current_metrics)
        goal.updated_at = time.time()
        
        # Calculate progress based on target metrics
        if goal.target_metrics:
            completed = sum(
                1 for metric, target in goal.target_metrics.items()
                if metric in goal.current_metrics and goal.current_metrics[metric] >= target
            )
            goal.progress = completed / len(goal.target_metrics)
        
        return True
    
    def complete_goal(self, goal_id: str, success: bool = True) -> bool:
        """Complete or fail a goal."""
        if goal_id not in self.goals:
            return False
        
        goal = self.goals[goal_id]
        if goal.status != GoalStatus.ACTIVE:
            return False
        
        if success:
            goal.status = GoalStatus.COMPLETED
        else:
            goal.status = GoalStatus.FAILED
        
        goal.completed_at = time.time()
        goal.updated_at = time.time()
        
        # Move to completed list
        self.completed_goals.append(goal)
        del self.goals[goal_id]
        
        return True
    
    def cancel_goal(self, goal_id: str) -> bool:
        """Cancel a goal."""
        if goal_id not in self.goals:
            return False
        
        goal = self.goals[goal_id]
        if goal.status not in (GoalStatus.PENDING, GoalStatus.ACTIVE):
            return False
        
        goal.status = GoalStatus.CANCELLED
        goal.updated_at = time.time()
        
        # Move to completed list
        self.completed_goals.append(goal)
        del self.goals[goal_id]
        
        return True
    
    def get_active_goals(self) -> List[Goal]:
        """Get all active goals."""
        return [g for g in self.goals.values() if g.status == GoalStatus.ACTIVE]
    
    def get_pending_goals(self) -> List[Goal]:
        """Get all pending goals sorted by priority."""
        pending = [g for g in self.goals.values() if g.status == GoalStatus.PENDING]
        return sorted(pending, key=lambda g: g.priority.value, reverse=True)
    
    def get_goal_by_id(self, goal_id: str) -> Optional[Goal]:
        """Get goal by ID."""
        return self.goals.get(goal_id) or next(
            (g for g in self.completed_goals if g.id == goal_id), None
        )
    
    def evaluate_goals(self) -> List[Dict[str, Any]]:
        """Evaluate all active goals and return status."""
        evaluations = []
        for goal in self.get_active_goals():
            # Check timeout
            if time.time() - goal.created_at > goal.timeout_seconds:
                self.complete_goal(goal.id, success=False)
                evaluations.append({
                    "goal_id": goal.id,
                    "name": goal.name,
                    "status": "timeout",
                    "progress": goal.progress,
                })
                continue
            
            evaluations.append({
                "goal_id": goal.id,
                "name": goal.name,
                "status": goal.status.value,
                "progress": goal.progress,
                "current_metrics": goal.current_metrics,
            })
        
        return evaluations
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get goal management statistics."""
        active = len(self.get_active_goals())
        pending = len(self.get_pending_goals())
        completed = len([g for g in self.completed_goals if g.status == GoalStatus.COMPLETED])
        failed = len([g for g in self.completed_goals if g.status == GoalStatus.FAILED])
        
        return {
            "active_goals": active,
            "pending_goals": pending,
            "completed_goals": completed,
            "failed_goals": failed,
            "total_created": len(self.completed_goals) + active + pending,
        }
