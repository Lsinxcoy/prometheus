"""L5: Meta-Evolution layer.

Evolves the evolution process itself - monitors convergence,
adjusts layer interactions, and manages evolutionary dynamics.
"""

import random
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .base import EvolutionLayer, EvaluationResult, MutationResult, ValidationResult


@dataclass
class EvolutionDynamics:
    convergence_rate: float = 0.0
    stagnation_count: int = 0
    diversity_index: float = 1.0
    momentum: float = 0.0
    active_layers: List[int] = field(default_factory=lambda: list(range(12)))
    layer_interaction_matrix: Dict[str, float] = field(default_factory=dict)
    generation: int = 0


@dataclass
class LayerInteraction:
    source: int
    target: int
    weight: float = 0.5
    synergy_type: str = "neutral"


class MetaEvolutionLayer(EvolutionLayer):
    """Layer 5: Meta-level evolution of the evolutionary process itself."""

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(layer_id=5, name="MetaEvolution", config=config)
        self.dynamics = EvolutionDynamics()
        self.interactions: List[LayerInteraction] = []
        self._performance_window: List[float] = []
        self._stagnation_threshold = self.config.get("stagnation_threshold", 5)

    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        dynamics = EvolutionDynamics(**self.dynamics.__dict__)
        dynamics.generation += 1
        mutation_type = random.choice(["adjust_interactions", "modify_dynamics", "prune_layers"])

        if mutation_type == "adjust_interactions":
            self._mutate_interactions(dynamics)
            delta = 0.08
        elif mutation_type == "modify_dynamics":
            dynamics.momentum = max(-1.0, min(1.0, dynamics.momentum + random.gauss(0, 0.1)))
            dynamics.diversity_index = max(0.0, min(1.0, dynamics.diversity_index + random.gauss(0, 0.05)))
            delta = 0.06
        else:
            if len(dynamics.active_layers) > 4 and random.random() < 0.3:
                remove = random.choice(dynamics.active_layers)
                dynamics.active_layers.remove(remove)
            delta = 0.04

        self.compute_hash(dynamics.__dict__)
        return MutationResult(success=True, payload=dynamics, delta=delta, metadata={"type": mutation_type})

    def validate(self, candidate: Any) -> ValidationResult:
        errors = []
        if not isinstance(candidate, EvolutionDynamics):
            return ValidationResult(valid=False, errors=["Must be EvolutionDynamics"])

        if candidate.diversity_index < 0 or candidate.diversity_index > 1.0:
            errors.append("diversity_index out of [0,1]")
        if abs(candidate.momentum) > 1.0:
            errors.append("momentum must be in [-1, 1]")
        if len(candidate.active_layers) < 2:
            errors.append("need at least 2 active layers")

        return ValidationResult(valid=len(errors) == 0, errors=errors, score=1.0 - len(errors) * 0.4)

    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        base_score = self._dynamics_score(baseline) if isinstance(baseline, EvolutionDynamics) else 0.5
        cand_score = self._dynamics_score(candidate)

        convergence_bonus = candidate.convergence_rate * 0.2
        diversity_bonus = candidate.diversity_index * 0.3
        final_score = cand_score * 0.4 + convergence_bonus + diversity_bonus + 0.1

        metrics = {
            "dynamics_score": cand_score,
            "convergence": candidate.convergence_rate,
            "diversity": candidate.diversity_index,
            "momentum": candidate.momentum,
            "active_layer_ratio": len(candidate.active_layers) / 12.0,
        }

        return EvaluationResult(
            score=final_score, metrics=metrics, improved=final_score > base_score + 0.02,
        )

    def _mutate_interactions(self, dynamics: EvolutionDynamics):
        if len(self.interactions) < 3:
            for _ in range(3):
                src, tgt = random.sample(range(12), 2)
                self.interactions.append(LayerInteraction(
                    source=src, target=tgt,
                    weight=random.uniform(0.1, 0.9),
                    synergy_type=random.choice(["synergistic", "inhibitory", "neutral"]),
                ))
        else:
            interaction = random.choice(self.interactions)
            interaction.weight = max(0.0, min(1.0, interaction.weight + random.gauss(0, 0.1)))

        dynamics.layer_interaction_matrix = {
            f"{i.source}->{i.target}": i.weight for i in self.interactions
        }

    def _dynamics_score(self, dynamics: EvolutionDynamics) -> float:
        momentum_score = 1.0 - abs(dynamics.momentum) * 0.3
        diversity_score = dynamics.diversity_index
        stagnation_penalty = min(1.0, dynamics.stagnation_count / self._stagnation_threshold) * 0.4
        return momentum_score * 0.4 + diversity_score * 0.4 - stagnation_penalty + 0.2

    def update_dynamics(self, layer_scores: Dict[int, float]):
        if layer_scores:
            scores = list(layer_scores.values())
            avg = sum(scores) / len(scores)
            variance = sum((s - avg) ** 2 for s in scores) / len(scores)
            self.dynamics.diversity_index = min(1.0, variance * 10)
            self.dynamics.convergence_rate = 1.0 - variance

        self._performance_window.append(sum(layer_scores.values()) / max(len(layer_scores), 1))
        if len(self._performance_window) > 20:
            self._performance_window.pop(0)

        if len(self._performance_window) > 5:
            recent = self._performance_window[-5:]
            improvement = recent[-1] - recent[0]
            if improvement < 0.001:
                self.dynamics.stagnation_count += 1
            else:
                self.dynamics.stagnation_count = 0
