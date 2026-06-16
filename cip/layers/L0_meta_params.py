"""L0: Meta-Parameters evolution layer.

Tunes hyperparameters governing the evolution process itself,
including mutation rates, selection pressure, and layer priorities.
"""

import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .base import EvolutionLayer, EvaluationResult, MutationResult, ValidationResult


@dataclass
class MetaParams:
    mutation_rate: float = 0.1
    selection_pressure: float = 0.7
    diversity_weight: float = 0.3
    layer_weights: Dict[int, float] = field(default_factory=lambda: {i: 1.0 for i in range(12)})
    exploration_bonus: float = 0.05
    convergence_threshold: float = 0.001


class MetaParamsLayer(EvolutionLayer):
    """Layer 0: Evolves the meta-parameters that control all other layers."""

    PARAM_RANGES = {
        "mutation_rate": (0.01, 0.5),
        "selection_pressure": (0.3, 1.0),
        "diversity_weight": (0.0, 1.0),
        "exploration_bonus": (0.0, 0.2),
        "convergence_threshold": (0.0001, 0.01),
    }

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(layer_id=0, name="MetaParams", config=config)
        self.params = MetaParams(**self.config.get("params", {}))
        self._perturbation_scale = 0.05

    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        params_dict = self.params.__dict__.copy()
        param_key = random.choice(list(self.PARAM_RANGES.keys()))
        lo, hi = self.PARAM_RANGES[param_key]
        current = getattr(self.params, param_key)
        noise = random.gauss(0, self._perturbation_scale * (hi - lo))
        new_val = max(lo, min(hi, current + noise))

        mutated = MetaParams(**params_dict)
        setattr(mutated, param_key, new_val)

        weight_layer = random.randint(0, 11)
        weight_noise = random.gauss(0, 0.1)
        mutated.layer_weights[weight_layer] = max(
            0.1, mutated.layer_weights[weight_layer] + weight_noise
        )

        delta = abs(new_val - current)
        self.compute_hash(mutated.__dict__)
        return MutationResult(success=True, payload=mutated, delta=delta)

    def validate(self, candidate: Any) -> ValidationResult:
        errors = []
        warnings = []
        if not isinstance(candidate, MetaParams):
            return ValidationResult(valid=False, errors=["Candidate must be MetaParams"])

        if candidate.mutation_rate <= 0 or candidate.mutation_rate > 1.0:
            errors.append("mutation_rate out of bounds")
        if candidate.selection_pressure < 0.3 or candidate.selection_pressure > 1.0:
            errors.append("selection_pressure out of bounds")
        if sum(candidate.layer_weights.values()) < 1.0:
            warnings.append("Total layer weights unusually low")

        score = 1.0 - (len(errors) * 0.3) - (len(warnings) * 0.1)
        return ValidationResult(valid=len(errors) == 0, errors=errors, warnings=warnings, score=max(0, score))

    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        if isinstance(baseline, dict):
            base_score = baseline.get("score", 0.0)
        elif isinstance(baseline, MetaParams):
            base_score = self._score_params(baseline)
        else:
            base_score = 0.0

        cand_score = self._score_params(candidate)
        metrics = {
            "param_coherence": self._coherence_score(candidate),
            "weight_balance": self._balance_score(candidate),
        }

        return EvaluationResult(
            score=cand_score,
            metrics=metrics,
            rationale=f"Scored {cand_score:.4f} vs baseline {base_score:.4f}",
            improved=cand_score > base_score,
        )

    def _score_params(self, params: MetaParams) -> float:
        coherence = self._coherence_score(params)
        balance = self._balance_score(params)
        exploration = params.exploration_bonus * 2
        return coherence * 0.4 + balance * 0.4 + exploration * 0.2

    def _coherence_score(self, params: MetaParams) -> float:
        tension = abs(params.mutation_rate - (1 - params.selection_pressure))
        return max(0, 1.0 - tension)

    def _balance_score(self, params: MetaParams) -> float:
        weights = list(params.layer_weights.values())
        if not weights:
            return 0.0
        mean_w = sum(weights) / len(weights)
        variance = sum((w - mean_w) ** 2 for w in weights) / len(weights)
        return max(0, 1.0 - variance)
