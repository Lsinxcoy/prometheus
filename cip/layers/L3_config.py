"""L3: Configuration evolution layer.

Evolves runtime configuration parameters, feature flags, and
environment settings for optimal system performance.
"""

import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union

from .base import EvolutionLayer, EvaluationResult, MutationResult, ValidationResult


ConfigValue = Union[str, int, float, bool, List[str], Dict[str, Any]]


@dataclass
class ConfigEntry:
    key: str
    value: ConfigValue
    category: str = "general"
    description: str = ""
    constraints: Dict[str, Any] = field(default_factory=dict)
    changed_count: int = 0
    stable_count: int = 0


CONFIG_CATEGORIES = ["performance", "memory", "io", "logging", "security", "general"]

DEFAULT_CONFIGS = {
    "max_context_tokens": ConfigEntry("max_context_tokens", 8192, "performance", constraints={"min": 1024, "max": 65536}),
    "batch_size": ConfigEntry("batch_size", 32, "performance", constraints={"min": 1, "max": 256}),
    "temperature": ConfigEntry("temperature", 0.7, "performance", constraints={"min": 0.0, "max": 2.0}),
    "top_p": ConfigEntry("top_p", 0.9, "performance", constraints={"min": 0.0, "max": 1.0}),
    "cache_enabled": ConfigEntry("cache_enabled", True, "memory"),
    "retry_count": ConfigEntry("retry_count", 3, "io", constraints={"min": 0, "max": 10}),
    "log_level": ConfigEntry("log_level", "INFO", "logging", constraints={"options": ["DEBUG", "INFO", "WARNING", "ERROR"]}),
}


class ConfigLayer(EvolutionLayer):
    """Layer 3: Evolves system configuration for optimal performance."""

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(layer_id=3, name="Config", config=config)
        self.entries: Dict[str, ConfigEntry] = dict(DEFAULT_CONFIGS)
        self._stability_window: List[Dict[str, Any]] = []

    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        mutated = {k: ConfigEntry(**v.__dict__) for k, v in self.entries.items()}
        target_key = random.choice(list(mutated.keys()))
        entry = mutated[target_key]

        if isinstance(entry.value, bool):
            entry.value = not entry.value
        elif isinstance(entry.value, int):
            lo = entry.constraints.get("min", 1)
            hi = entry.constraints.get("max", 100)
            entry.value = max(lo, min(hi, entry.value + random.randint(-5, 5)))
        elif isinstance(entry.value, float):
            lo = entry.constraints.get("min", 0.0)
            hi = entry.constraints.get("max", 1.0)
            entry.value = max(lo, min(hi, entry.value + random.gauss(0, 0.05)))
        elif isinstance(entry.value, str):
            options = entry.constraints.get("options", [])
            if options:
                entry.value = random.choice(options)

        entry.changed_count += 1
        entry.stable_count = 0

        delta = abs(hash(str(entry.value)) % 100) / 1000.0
        self.compute_hash({k: v.__dict__ for k, v in mutated.items()})
        return MutationResult(success=True, payload=mutated, delta=delta, metadata={"key": target_key})

    def validate(self, candidate: Any) -> ValidationResult:
        errors = []
        warnings = []
        if not isinstance(candidate, dict):
            return ValidationResult(valid=False, errors=["Must be dict"])

        for key, entry in candidate.items():
            if not isinstance(entry, ConfigEntry):
                errors.append(f"{key}: must be ConfigEntry")
                continue
            constraints = entry.constraints
            if "min" in constraints and isinstance(entry.value, (int, float)):
                if entry.value < constraints["min"]:
                    errors.append(f"{key}: value {entry.value} below min {constraints['min']}")
            if "max" in constraints and isinstance(entry.value, (int, float)):
                if entry.value > constraints["max"]:
                    errors.append(f"{key}: value {entry.value} above max {constraints['max']}")
            if "options" in constraints and entry.value not in constraints["options"]:
                errors.append(f"{key}: value '{entry.value}' not in options {constraints['options']}")

        return ValidationResult(valid=len(errors) == 0, errors=errors, warnings=warnings, score=1.0 - len(errors) * 0.25)

    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        base_score = self._score_config(baseline) if isinstance(baseline, dict) else 0.5
        cand_score = self._score_config(candidate)

        perf_entries = [e for e in candidate.values() if e.category == "performance"]
        stability = sum(e.stable_count for e in candidate.values()) / (len(candidate) + 1)

        metrics = {
            "config_coherence": cand_score,
            "stability": stability / 10.0,
            "perf_entries": len(perf_entries),
        }
        return EvaluationResult(score=cand_score, metrics=metrics, improved=cand_score > base_score + 0.01)

    def _score_config(self, entries: Dict[str, ConfigEntry]) -> float:
        if not entries:
            return 0.0
        score = 0.5
        for entry in entries.values():
            if entry.category == "performance":
                if isinstance(entry.value, float) and 0.5 <= entry.value <= 1.0:
                    score += 0.05
            if entry.stable_count > entry.changed_count:
                score += 0.02
        return min(1.0, score)

    def apply_stability_tick(self):
        for entry in self.entries.values():
            entry.stable_count += 1

    def get_config_dict(self) -> Dict[str, Any]:
        return {k: v.value for k, v in self.entries.items()}
