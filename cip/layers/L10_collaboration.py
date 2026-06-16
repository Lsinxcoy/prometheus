"""L10: Collaboration evolution layer.

Manages multi-agent collaboration patterns, communication protocols,
and distributed problem-solving strategies.
"""

import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .base import EvolutionLayer, EvaluationResult, MutationResult, ValidationResult


@dataclass
class Agent:
    name: str
    role: str
    capabilities: List[str] = field(default_factory=list)
    reliability: float = 0.8
    workload: float = 0.0
    active: bool = True


@dataclass
class CollaborationPattern:
    name: str
    pattern_type: str
    agents: List[str] = field(default_factory=list)
    communication_overhead: float = 0.2
    decision_mode: str = "majority"
    effectiveness: float = 0.5
    description: str = ""


PATTERN_TYPES = ["pipeline", "parallel", "hierarchical", "peer_to_peer", "hybrid"]
DECISION_MODES = ["majority", "consensus", "delegation", "voting", "expert"]


class CollaborationLayer(EvolutionLayer):
    """Layer 10: Evolves collaboration patterns for multi-agent coordination."""

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(layer_id=10, name="Collaboration", config=config)
        self.agents: Dict[str, Agent] = {}
        self.patterns: List[CollaborationPattern] = []
        self._active_pattern: int = 0
        self._task_history: List[Dict[str, Any]] = []

    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        op = random.choice(["add_agent", "evolve_pattern", "adjust_routing", "change_decision"])

        all_state = {
            "agents": {k: Agent(**v.__dict__) for k, v in self.agents.items()},
            "patterns": [CollaborationPattern(**p.__dict__) for p in self.patterns],
        }

        if op == "add_agent":
            agent = Agent(
                name=f"agent_{len(self.agents)}",
                role=random.choice(["worker", "coordinator", "reviewer", "specialist"]),
                capabilities=[random.choice(["reasoning", "coding", "planning", "validation"])],
                reliability=random.uniform(0.6, 0.95),
            )
            all_state["agents"][agent.name] = agent
            delta = 0.08

        elif op == "evolve_pattern":
            if self.patterns:
                idx = self._active_pattern % len(self.patterns)
                pattern = CollaborationPattern(**self.patterns[idx].__dict__)
                pattern.pattern_type = random.choice(PATTERN_TYPES)
                pattern.communication_overhead = max(0.05, min(0.5, pattern.communication_overhead + random.gauss(0, 0.05)))
                pattern.effectiveness = min(1.0, pattern.effectiveness + random.uniform(0.01, 0.05))
                all_state["patterns"][idx] = pattern
            else:
                all_state["patterns"].append(CollaborationPattern(
                    name=f"pattern_{self._iteration}",
                    pattern_type=random.choice(PATTERN_TYPES),
                    effectiveness=random.uniform(0.3, 0.7),
                ))
            delta = 0.1

        elif op == "adjust_routing" and self.agents:
            key = random.choice(list(all_state["agents"].keys()))
            all_state["agents"][key].workload = max(0, min(1, all_state["agents"][key].workload + random.gauss(0, 0.1)))
            delta = 0.04

        else:
            if self.patterns:
                idx = self._active_pattern % len(self.patterns)
                pattern = CollaborationPattern(**self.patterns[idx].__dict__)
                pattern.decision_mode = random.choice(DECISION_MODES)
                all_state["patterns"][idx] = pattern
            delta = 0.06

        self.compute_hash(all_state)
        return MutationResult(success=True, payload=all_state, delta=delta, metadata={"op": op})

    def validate(self, candidate: Any) -> ValidationResult:
        errors = []
        if not isinstance(candidate, dict):
            return ValidationResult(valid=False, errors=["Must be dict"])

        agents = candidate.get("agents", {})
        for name, agent in agents.items():
            if not isinstance(agent, Agent):
                errors.append(f"{name}: must be Agent")
                continue
            if agent.reliability < 0 or agent.reliability > 1.0:
                errors.append(f"{name}: reliability out of [0,1]")

        patterns = candidate.get("patterns", [])
        for i, pattern in enumerate(patterns):
            if not isinstance(pattern, CollaborationPattern):
                errors.append(f"pattern[{i}]: must be CollaborationPattern")
                continue
            if pattern.pattern_type not in PATTERN_TYPES:
                errors.append(f"pattern[{i}]: invalid type")

        return ValidationResult(valid=len(errors) == 0, errors=errors, score=1.0 - len(errors) * 0.3)

    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        base_score = self._collab_score(baseline) if isinstance(baseline, dict) else 0.5
        cand_score = self._collab_score(candidate)

        metrics = {
            "collab_score": cand_score,
            "agent_count": len(candidate.get("agents", {})),
            "pattern_count": len(candidate.get("patterns", [])),
            "avg_reliability": self._avg_reliability(candidate),
            "overhead": self._avg_overhead(candidate),
        }
        return EvaluationResult(score=cand_score, metrics=metrics, improved=cand_score > base_score + 0.02)

    def _collab_score(self, state: Dict[str, Any]) -> float:
        agents = state.get("agents", {})
        patterns = state.get("patterns", [])
        if not agents:
            return 0.0

        avg_rel = sum(a.reliability for a in agents.values()) / len(agents)
        load_balance = 1.0 - max((a.workload for a in agents.values()), default=0) + min((a.workload for a in agents.values()), default=0)
        pattern_bonus = len(patterns) * 0.05

        return avg_rel * 0.4 + load_balance * 0.3 + min(1.0, pattern_bonus) + 0.1

    def _avg_reliability(self, state: Dict[str, Any]) -> float:
        agents = state.get("agents", {})
        if not agents:
            return 0
        return sum(a.reliability for a in agents.values()) / len(agents)

    def _avg_overhead(self, state: Dict[str, Any]) -> float:
        patterns = state.get("patterns", [])
        if not patterns:
            return 0
        return sum(p.communication_overhead for p in patterns) / len(patterns)

    def assign_task(self, task_type: str) -> Optional[str]:
        available = [a for a in self.agents.values() if a.active and a.workload < 0.9]
        if not available:
            return None
        best = max(available, key=lambda a: a.reliability * (1 - a.workload))
        return best.name
