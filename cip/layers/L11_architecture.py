"""L11: Architecture evolution layer.

Evolves the overall system architecture including module boundaries,
dependency management, and architectural patterns.
"""

import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from .base import EvolutionLayer, EvaluationResult, MutationResult, ValidationResult


@dataclass
class Module:
    name: str
    layer: int = 0
    responsibilities: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    cohesion: float = 0.5
    coupling: float = 0.3
    size: int = 0
    active: bool = True


@dataclass
class Architecture:
    modules: Dict[str, Module] = field(default_factory=dict)
    patterns: List[str] = field(default_factory=list)
    abstraction_level: float = 0.5
    modularity: float = 0.5
    extensibility: float = 0.5
    version: int = 1


ARCHITECTURE_PATTERNS = [
    "layered", "microkernel", "pipeline", "event_driven",
    "plugin", "mvc", "repository", "strategy",
]


class ArchitectureLayer(EvolutionLayer):
    """Layer 11: Evolves system architecture for modularity and extensibility."""

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(layer_id=11, name="Architecture", config=config)
        self.architecture = Architecture()
        self._module_graph: Dict[str, Set[str]] = {}
        self._complexity_history: List[float] = []

    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        arch = Architecture(
            modules={k: Module(**v.__dict__) for k, v in self.architecture.modules.items()},
            patterns=list(self.architecture.patterns),
            abstraction_level=self.architecture.abstraction_level,
            modularity=self.architecture.modularity,
            extensibility=self.architecture.extensibility,
            version=self.architecture.version + 1,
        )

        op = random.choice(["add_module", "refactor_boundary", "add_pattern", "optimize_coupling", "split_module"])

        if op == "add_module":
            module = Module(
                name=f"module_{self._iteration}",
                layer=random.randint(0, 11),
                responsibilities=[state.get("responsibility", "new_feature")],
                cohesion=random.uniform(0.3, 0.7),
                coupling=random.uniform(0.1, 0.5),
                size=random.randint(50, 500),
            )
            arch.modules[module.name] = module
            delta = 0.1

        elif op == "refactor_boundary" and arch.modules:
            key = random.choice(list(arch.modules.keys()))
            module = arch.modules[key]
            module.cohesion = min(1.0, module.cohesion + 0.1)
            module.coupling = max(0.0, module.coupling - 0.05)
            module.responsibilities.append(f"refactored_responsibility_{self._iteration}")
            delta = 0.08

        elif op == "add_pattern":
            new_pattern = random.choice(ARCHITECTURE_PATTERNS)
            if new_pattern not in arch.patterns:
                arch.patterns.append(new_pattern)
            arch.modularity = min(1.0, arch.modularity + 0.03)
            delta = 0.06

        elif op == "optimize_coupling" and arch.modules:
            for module in arch.modules.values():
                if module.coupling > 0.5:
                    module.coupling = max(0.1, module.coupling - 0.05)
            delta = 0.05

        else:
            if len(arch.modules) > 3:
                candidates = [k for k, v in arch.modules.items() if v.size > 200]
                if candidates:
                    key = random.choice(candidates)
                    parent = arch.modules[key]
                    child = Module(
                        name=f"{parent.name}_split",
                        layer=parent.layer,
                        responsibilities=[parent.responsibilities[-1]],
                        cohesion=0.7,
                        coupling=0.2,
                        size=parent.size // 2,
                    )
                    parent.size = parent.size // 2
                    parent.responsibilities = parent.responsibilities[:-1]
                    arch.modules[child.name] = child
            delta = 0.07

        self.compute_hash(arch.__dict__)
        return MutationResult(success=True, payload=arch, delta=delta, metadata={"op": op})

    def validate(self, candidate: Any) -> ValidationResult:
        errors = []
        if not isinstance(candidate, Architecture):
            return ValidationResult(valid=False, errors=["Must be Architecture"])

        for name, module in candidate.modules.items():
            if not isinstance(module, Module):
                errors.append(f"{name}: must be Module")
                continue
            if module.cohesion < 0 or module.cohesion > 1.0:
                errors.append(f"{name}: cohesion out of [0,1]")
            if module.coupling < 0 or module.coupling > 1.0:
                errors.append(f"{name}: coupling out of [0,1]")
            if module.layer < 0 or module.layer > 11:
                errors.append(f"{name}: layer out of [0,11]")

        return ValidationResult(valid=len(errors) == 0, errors=errors, score=1.0 - len(errors) * 0.25)

    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        base_score = self._arch_score(baseline) if isinstance(baseline, Architecture) else 0.5
        cand_score = self._arch_score(candidate)
        self._complexity_history.append(cand_score)

        metrics = {
            "arch_score": cand_score,
            "modularity": candidate.modularity,
            "extensibility": candidate.extensibility,
            "module_count": len(candidate.modules),
            "pattern_diversity": len(candidate.patterns) / len(ARCHITECTURE_PATTERNS),
            "avg_cohesion": self._avg_cohesion(candidate),
            "avg_coupling": self._avg_coupling(candidate),
        }
        return EvaluationResult(score=cand_score, metrics=metrics, improved=cand_score > base_score + 0.02)

    def _arch_score(self, arch: Architecture) -> float:
        if isinstance(arch, dict):
            return 0.5
        cohesion = self._avg_cohesion(arch)
        coupling_penalty = self._avg_coupling(arch)
        modularity = arch.modularity
        pattern_bonus = min(1.0, len(arch.patterns) / 3) * 0.2

        return cohesion * 0.3 + (1 - coupling_penalty) * 0.25 + modularity * 0.25 + pattern_bonus + 0.1

    def _avg_cohesion(self, arch: Architecture) -> float:
        if not arch.modules:
            return 0
        return sum(m.cohesion for m in arch.modules.values()) / len(arch.modules)

    def _avg_coupling(self, arch: Architecture) -> float:
        if not arch.modules:
            return 0
        return sum(m.coupling for m in arch.modules.values()) / len(arch.modules)

    def get_layer_summary(self) -> Dict[int, List[str]]:
        summary: Dict[int, List[str]] = {}
        for module in self.architecture.modules.values():
            summary.setdefault(module.layer, []).append(module.name)
        return summary
