"""Base EvolutionLayer class for the CIP Hermes v2 evolution system."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional
import hashlib
import json
import time


class LayerState(Enum):
    IDLE = "idle"
    MUTATING = "mutating"
    VALIDATING = "validating"
    EVALUATING = "evaluating"
    STABLE = "stable"


@dataclass
class MutationResult:
    success: bool
    payload: Any
    delta: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


@dataclass
class ValidationResult:
    valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    score: float = 0.0


@dataclass
class EvaluationResult:
    score: float
    metrics: Dict[str, float] = field(default_factory=dict)
    rationale: str = ""
    improved: bool = False


class EvolutionLayer(ABC):
    """Abstract base class for all evolution layers in the CIP Hermes system.

    Each layer encapsulates a specific dimension of evolution with its own
    mutation strategies, validation rules, and evaluation criteria.
    """

    def __init__(self, layer_id: int, name: str, config: Optional[Dict] = None):
        self.layer_id = layer_id
        self.name = name
        self.config = config or {}
        self.state = LayerState.IDLE
        self.history: List[Dict[str, Any]] = []
        self._best_score: float = 0.0
        self._iteration: int = 0
        self._hash: str = ""

    @property
    def layer_hash(self) -> str:
        return self._hash

    def compute_hash(self, data: Any) -> str:
        serialized = json.dumps(data, sort_keys=True, default=str).encode()
        self._hash = hashlib.sha256(serialized).hexdigest()[:16]
        return self._hash

    @abstractmethod
    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        """Apply mutation to the current layer state.

        Returns a MutationResult with the mutated payload and delta.
        """
        ...

    @abstractmethod
    def validate(self, candidate: Any) -> ValidationResult:
        """Validate a candidate mutation before acceptance.

        Returns ValidationResult indicating validity and any errors.
        """
        ...

    @abstractmethod
    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        """Evaluate a candidate against baseline.

        Returns EvaluationResult with score and improvement metrics.
        """
        ...

    def step(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute one full evolution step: mutate -> validate -> evaluate."""
        self._iteration += 1
        self.state = LayerState.MUTATING

        mutation = self.mutate(state)
        if not mutation.success:
            self.state = LayerState.IDLE
            return state

        self.state = LayerState.VALIDATING
        validation = self.validate(mutation.payload)
        if not validation.valid:
            self.state = LayerState.IDLE
            return state

        self.state = LayerState.EVALUATING
        baseline = state.get("best", state)
        evaluation = self.evaluate(mutation.payload, baseline)

        if evaluation.improved and evaluation.score > self._best_score:
            self._best_score = evaluation.score
            state["best"] = mutation.payload
            state["score"] = evaluation.score

        self.history.append({
            "iteration": self._iteration,
            "delta": mutation.delta,
            "score": evaluation.score,
            "improved": evaluation.improved,
        })

        self.state = LayerState.STABLE
        return state

    def get_history(self) -> List[Dict[str, Any]]:
        return list(self.history)

    def get_stats(self) -> Dict[str, Any]:
        improvements = sum(1 for h in self.history if h["improved"])
        return {
            "layer": self.name,
            "iterations": self._iteration,
            "best_score": self._best_score,
            "improvements": improvements,
            "improvement_rate": improvements / max(self._iteration, 1),
        }

    def reset(self):
        self.state = LayerState.IDLE
        self.history.clear()
        self._best_score = 0.0
        self._iteration = 0
