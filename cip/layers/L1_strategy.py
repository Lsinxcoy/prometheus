"""L1: Strategy evolution layer.

Manages high-level strategy selection and adaptation for the evolution
process, including multi-armed bandit exploration vs exploitation.
"""

import math
import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .base import EvolutionLayer, EvaluationResult, MutationResult, ValidationResult


@dataclass
class Strategy:
    name: str
    exploration_weight: float = 0.5
    exploitation_weight: float = 0.5
    risk_tolerance: float = 0.3
    adaptation_rate: float = 0.1
    active_contexts: List[str] = field(default_factory=list)


STRATEGY_TEMPLATES = {
    "conservative": {"exploration_weight": 0.2, "exploitation_weight": 0.8, "risk_tolerance": 0.1},
    "balanced": {"exploration_weight": 0.5, "exploitation_weight": 0.5, "risk_tolerance": 0.3},
    "aggressive": {"exploration_weight": 0.7, "exploitation_weight": 0.3, "risk_tolerance": 0.6},
    "adaptive": {"exploration_weight": 0.4, "exploitation_weight": 0.4, "risk_tolerance": 0.4},
}


class StrategyLayer(EvolutionLayer):
    """Layer 1: Evolves strategy parameters for balanced exploration/exploitation."""

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(layer_id=1, name="Strategy", config=config)
        self.strategies: Dict[str, Strategy] = {
            k: Strategy(name=k, **v) for k, v in STRATEGY_TEMPLATES.items()
        }
        self.active_strategy: str = "balanced"
        self._regret_history: List[float] = []

    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        current = self.strategies[self.active_strategy]
        mutation_type = random.choice(["tune_params", "blend", "switch_context"])

        if mutation_type == "tune_params":
            mutated = Strategy(
                name=current.name,
                exploration_weight=self._clamp(current.exploration_weight + random.gauss(0, 0.05)),
                exploitation_weight=self._clamp(current.exploitation_weight + random.gauss(0, 0.05)),
                risk_tolerance=self._clamp(current.risk_tolerance + random.gauss(0, 0.05)),
                adaptation_rate=current.adaptation_rate,
                active_contexts=list(current.active_contexts),
            )
        elif mutation_type == "blend":
            other_name = random.choice([k for k in self.strategies if k != self.active_strategy])
            other = self.strategies[other_name]
            alpha = random.uniform(0.3, 0.7)
            mutated = Strategy(
                name=current.name,
                exploration_weight=alpha * current.exploration_weight + (1 - alpha) * other.exploration_weight,
                exploitation_weight=alpha * current.exploitation_weight + (1 - alpha) * other.exploitation_weight,
                risk_tolerance=alpha * current.risk_tolerance + (1 - alpha) * other.risk_tolerance,
                adaptation_rate=current.adaptation_rate * 1.05,
            )
        else:
            contexts = state.get("available_contexts", ["code", "prompt", "memory"])
            new_context = random.choice(contexts) if contexts else "general"
            mutated = Strategy(
                name=current.name,
                exploration_weight=current.exploration_weight,
                exploitation_weight=current.exploitation_weight,
                risk_tolerance=current.risk_tolerance,
                adaptation_rate=current.adaptation_rate,
                active_contexts=sorted(set(current.active_contexts + [new_context])),
            )

        delta = self._strategy_distance(current, mutated)
        self.compute_hash(mutated.__dict__)
        return MutationResult(success=True, payload=mutated, delta=delta)

    def validate(self, candidate: Any) -> ValidationResult:
        errors = []
        if not isinstance(candidate, Strategy):
            return ValidationResult(valid=False, errors=["Must be Strategy instance"])
        total_weight = candidate.exploration_weight + candidate.exploitation_weight
        if abs(total_weight - 1.0) > 0.01:
            errors.append(f"Exploration + exploitation weights must sum to 1.0, got {total_weight:.3f}")
        if candidate.risk_tolerance < 0 or candidate.risk_tolerance > 1:
            errors.append("Risk tolerance must be in [0, 1]")
        return ValidationResult(valid=len(errors) == 0, errors=errors, score=1.0 - len(errors) * 0.4)

    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        base_score = self._evaluate_strategy(baseline) if isinstance(baseline, Strategy) else 0.5
        cand_score = self._evaluate_strategy(candidate)

        regret = base_score - cand_score
        self._regret_history.append(max(0, regret))
        avg_regret = sum(self._regret_history[-10:]) / max(len(self._regret_history[-10:]), 1)

        metrics = {
            "risk_adjusted_score": cand_score * (1 - candidate.risk_tolerance * 0.3),
            "avg_regret": avg_regret,
            "context_coverage": len(candidate.active_contexts) / 10.0,
        }

        return EvaluationResult(
            score=cand_score,
            metrics=metrics,
            improved=cand_score > base_score + 0.01,
        )

    def _evaluate_strategy(self, strategy: Strategy) -> float:
        balance = 1.0 - abs(strategy.exploration_weight - 0.5) * 2
        risk_adj = 1.0 - strategy.risk_tolerance * 0.5
        context_bonus = min(len(strategy.active_contexts) / 5.0, 1.0) * 0.2
        return balance * 0.4 + risk_adj * 0.3 + context_bonus + 0.1

    def _strategy_distance(self, a: Strategy, b: Strategy) -> float:
        return math.sqrt(
            (a.exploration_weight - b.exploration_weight) ** 2
            + (a.exploitation_weight - b.exploitation_weight) ** 2
            + (a.risk_tolerance - b.risk_tolerance) ** 2
        )

    @staticmethod
    def _clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
        return max(lo, min(hi, val))
