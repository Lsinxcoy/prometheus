"""L4: Code evolution layer.

Manages code quality evolution through structural mutations,
refactoring suggestions, and complexity optimization.
"""

import random
import hashlib
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .base import EvolutionLayer, EvaluationResult, MutationResult, ValidationResult


@dataclass
class CodeFragment:
    name: str
    language: str
    content: str
    complexity: float = 0.0
    readability: float = 0.5
    test_coverage: float = 0.0
    dependencies: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CodeMetrics:
    lines: int = 0
    functions: int = 0
    avg_complexity: float = 0.0
    duplication_ratio: float = 0.0
    modularity_score: float = 0.0


class CodeLayer(EvolutionLayer):
    """Layer 4: Evolves code quality through structural refinement."""

    REFACTOR_OPS = ["extract_function", "rename", "simplify_condition", "reduce_depth", "inline"]

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(layer_id=4, name="Code", config=config)
        self.fragments: Dict[str, CodeFragment] = {}
        self._quality_history: List[float] = []

    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        if not self.fragments:
            fragment = CodeFragment(
                name=f"module_{self._iteration}",
                language=state.get("language", "python"),
                content="# evolved module\n",
            )
            self.fragments[fragment.name] = fragment
            return MutationResult(success=True, payload=dict(self.fragments), delta=0.1)

        target_key = random.choice(list(self.fragments.keys()))
        fragment = CodeFragment(**self.fragments[target_key].__dict__)
        op = random.choice(self.REFACTOR_OPS)

        if op == "extract_function":
            fragment.complexity = max(0, fragment.complexity - 0.1)
            fragment.readability = min(1.0, fragment.readability + 0.05)
        elif op == "rename":
            fragment.readability = min(1.0, fragment.readability + 0.03)
        elif op == "simplify_condition":
            fragment.complexity = max(0, fragment.complexity - 0.15)
        elif op == "reduce_depth":
            fragment.complexity = max(0, fragment.complexity - 0.08)
            fragment.metadata["depth_reduced"] = True
        elif op == "inline":
            fragment.readability = min(1.0, fragment.readability + 0.02)

        fragment.metadata["last_op"] = op
        mutated = dict(self.fragments)
        mutated[target_key] = fragment

        delta = abs(fragment.readability - self.fragments[target_key].readability)
        self.compute_hash({k: v.__dict__ for k, v in mutated.items()})
        return MutationResult(success=True, payload=mutated, delta=delta, metadata={"op": op, "target": target_key})

    def validate(self, candidate: Any) -> ValidationResult:
        errors = []
        if not isinstance(candidate, dict):
            return ValidationResult(valid=False, errors=["Must be dict of CodeFragments"])

        for name, frag in candidate.items():
            if not isinstance(frag, CodeFragment):
                errors.append(f"{name}: must be CodeFragment")
                continue
            if frag.complexity < 0 or frag.complexity > 10.0:
                errors.append(f"{name}: complexity out of range")
            if frag.readability < 0 or frag.readability > 1.0:
                errors.append(f"{name}: readability out of range")

        return ValidationResult(valid=len(errors) == 0, errors=errors, score=1.0 - len(errors) * 0.3)

    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        base_score = self._code_quality_score(baseline) if isinstance(baseline, dict) else 0.5
        cand_score = self._code_quality_score(candidate)
        metrics = self._compute_metrics(candidate)

        final_score = cand_score * 0.5 + metrics.modularity_score * 0.3 + (1 - metrics.duplication_ratio) * 0.2
        self._quality_history.append(final_score)

        return EvaluationResult(
            score=final_score,
            metrics={**metrics.__dict__, "raw_quality": cand_score},
            improved=final_score > base_score + 0.02,
        )

    def _code_quality_score(self, fragments: Dict[str, CodeFragment]) -> float:
        if not fragments:
            return 0.0
        avg_read = sum(f.readability for f in fragments.values()) / len(fragments)
        avg_cplx = sum(f.complexity for f in fragments.values()) / len(fragments)
        complexity_penalty = min(1.0, avg_cplx / 5.0) * 0.3
        return avg_read * 0.7 + (1 - complexity_penalty) + 0.15

    def _compute_metrics(self, fragments: Dict[str, Any]) -> CodeMetrics:
        if not fragments:
            return CodeMetrics()
        frags = [f for f in fragments.values() if isinstance(f, CodeFragment)]
        if not frags:
            return CodeMetrics()

        total_lines = sum(f.content.count("\n") + 1 for f in frags)
        avg_cplx = sum(f.complexity for f in frags) / len(frags)
        names = [f.name for f in frags]
        unique_ratio = len(set(names)) / max(len(names), 1)

        return CodeMetrics(
            lines=total_lines,
            functions=len(frags),
            avg_complexity=avg_cplx,
            duplication_ratio=1 - unique_ratio,
            modularity_score=min(1.0, len(frags) / 10.0),
        )

    def add_fragment(self, name: str, content: str, language: str = "python"):
        self.fragments[name] = CodeFragment(name=name, language=language, content=content)

    def get_quality_trend(self) -> List[float]:
        return list(self._quality_history)
