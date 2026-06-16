"""
CIP Hermes v2 - Evolution Directions
Three directional evolution strategies: forward, lateral, and reverse.
"""

from __future__ import annotations

import logging
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Tuple

from .engine import Genome, EvolutionConfig

logger = logging.getLogger(__name__)


class DirectionType(Enum):
    FORWARD = auto()
    LATERAL = auto()
    REVERSE = auto()


@dataclass
class DirectionConfig:
    max_depth: int = 10
    mutation_intensity: float = 0.3
    convergence_threshold: float = 0.01
    diversity_weight: float = 0.5
    fitness_function: Optional[Callable[[Genome], float]] = None
    custom_params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DirectionResult:
    direction: DirectionType
    generations_run: int
    best_genome: Genome
    fitness_history: List[float]
    total_mutations: int
    converged: bool
    metadata: Dict[str, Any] = field(default_factory=dict)


class EvolutionDirection(ABC):
    direction_type: DirectionType

    def __init__(self, config: Optional[DirectionConfig] = None):
        self.config = config or DirectionConfig()
        self._mutation_count = 0

    @abstractmethod
    def mutate(self, genome: Genome) -> Genome:
        raise NotImplementedError

    @abstractmethod
    def should_continue(self, history: List[float], generation: int) -> bool:
        raise NotImplementedError

    def _evaluate(self, genome: Genome) -> float:
        if self.config.fitness_function:
            return self.config.fitness_function(genome)
        return genome.fitness

    def _record_mutation(self) -> None:
        self._mutation_count += 1


class ForwardDirection(EvolutionDirection):
    direction_type = DirectionType.FORWARD
    """Progressive refinement: small incremental improvements toward a target."""

    def __init__(self, config: Optional[DirectionConfig] = None):
        super().__init__(config)
        self._target_fitness = self.config.custom_params.get("target_fitness", 1.0)

    def mutate(self, genome: Genome) -> Genome:
        code = genome.code
        intensity = self.config.mutation_intensity
        lines = code.split("\n")
        if lines and random.random() < intensity:
            idx = random.randrange(len(lines))
            original = lines[idx]
            indent = len(original) - len(original.lstrip())
            stripped = original.lstrip()
            if stripped.startswith("def ") or stripped.startswith("class "):
                lines[idx] = " " * indent + stripped
            else:
                lines[idx] = " " * indent + stripped
            self._record_mutation()
        new_code = "\n".join(lines)
        child = Genome(
            code=new_code,
            lineage=[genome.fingerprint],
            fitness=self._evaluate(Genome(code=new_code)),
        )
        return child

    def should_continue(self, history: List[float], generation: int) -> bool:
        if generation >= self.config.max_depth:
            return False
        if history and history[-1] >= self._target_fitness:
            return False
        if len(history) >= 3:
            recent = history[-3:]
            if max(recent) - min(recent) < self.config.convergence_threshold:
                return False
        return True

    def evolve(self, seed: Genome) -> DirectionResult:
        history: List[float] = []
        current = seed
        gen = 0
        while self.should_continue(history, gen):
            current = self.mutate(current)
            current.fitness = self._evaluate(current)
            history.append(current.fitness)
            gen += 1
        converged = self.should_continue(history, gen) is False
        return DirectionResult(
            direction=self.direction_type,
            generations_run=gen,
            best_genome=current,
            fitness_history=history,
            total_mutations=self._mutation_count,
            converged=converged,
            metadata={"target_fitness": self._target_fitness},
        )


class LateralDirection(EvolutionDirection):
    direction_type = DirectionType.LATERAL
    """Exploration: discover alternative solutions by maximizing diversity."""

    def __init__(self, config: Optional[DirectionConfig] = None):
        super().__init__(config)
        self._seen_fingerprints: set = set()

    def mutate(self, genome: Genome) -> Genome:
        code = genome.code
        lines = code.split("\n")
        mutations_applied = 0
        for _ in range(max(1, int(len(lines) * self.config.mutation_intensity))):
            if not lines:
                break
            idx = random.randrange(len(lines))
            original = lines[idx]
            indent = len(original) - len(original.lstrip())
            stripped = original.lstrip()
            if random.random() < 0.5 and stripped:
                words = stripped.split()
                if len(words) > 1:
                    i, j = random.sample(range(len(words)), 2)
                    words[i], words[j] = words[j], words[i]
                    lines[idx] = " " * indent + " ".join(words)
                    mutations_applied += 1
        self._mutation_count += mutations_applied
        new_code = "\n".join(lines)
        child = Genome(
            code=new_code,
            lineage=[genome.fingerprint],
            fitness=self._evaluate(Genome(code=new_code)),
        )
        self._seen_fingerprints.add(child.fingerprint)
        return child

    def should_continue(self, history: List[float], generation: int) -> bool:
        if generation >= self.config.max_depth:
            return False
        if len(self._seen_fingerprints) >= self.config.custom_params.get("max_diversity", 50):
            return False
        return True

    def evolve(self, seed: Genome) -> DirectionResult:
        history: List[float] = []
        candidates: List[Genome] = [seed]
        gen = 0
        while self.should_continue(history, gen):
            parent = random.choice(candidates)
            child = self.mutate(parent)
            candidates.append(child)
            history.append(child.fitness)
            gen += 1
        candidates.sort(key=lambda g: g.fitness, reverse=True)
        best = candidates[0]
        return DirectionResult(
            direction=self.direction_type,
            generations_run=gen,
            best_genome=best,
            fitness_history=history,
            total_mutations=self._mutation_count,
            converged=len(self._seen_fingerprints) >= self.config.custom_params.get("max_diversity", 50),
            metadata={"unique_fingerprints": len(self._seen_fingerprints)},
        )


class ReverseDirection(EvolutionDirection):
    direction_type = DirectionType.REVERSE
    """Backtracking: simplify and reduce complexity when stuck."""

    def __init__(self, config: Optional[DirectionConfig] = None):
        super().__init__(config)
        self._simplification_count = 0

    def mutate(self, genome: Genome) -> Genome:
        code = genome.code
        lines = code.split("\n")
        new_lines = []
        removed = 0
        for line in lines:
            stripped = line.strip()
            if not stripped:
                new_lines.append(line)
                continue
            if random.random() < self.config.mutation_intensity * 0.3:
                if stripped.startswith("#"):
                    removed += 1
                    continue
                if stripped.startswith("pass") and random.random() < 0.5:
                    removed += 1
                    continue
                if len(stripped) > 80 and random.random() < 0.2:
                    indent = len(line) - len(line.lstrip())
                    new_lines.append(" " * indent + "# simplified: " + stripped[:40])
                    removed += 1
                    continue
            new_lines.append(line)
        self._simplification_count += removed
        self._mutation_count += removed
        new_code = "\n".join(new_lines)
        child = Genome(
            code=new_code,
            lineage=[genome.fingerprint],
            fitness=self._evaluate(Genome(code=new_code)),
            metadata={"simplifications": removed},
        )
        return child

    def should_continue(self, history: List[float], generation: int) -> bool:
        if generation >= self.config.max_depth:
            return False
        if self._simplification_count >= self.config.custom_params.get("max_simplifications", 20):
            return False
        if len(history) >= 3:
            recent = history[-3:]
            if recent[-1] > recent[0] and recent[-1] > recent[-2]:
                return False
        return True

    def evolve(self, seed: Genome) -> DirectionResult:
        history: List[float] = []
        current = seed
        gen = 0
        while self.should_continue(history, gen):
            current = self.mutate(current)
            current.fitness = self._evaluate(current)
            history.append(current.fitness)
            gen += 1
        converged = self._simplification_count >= self.config.custom_params.get("max_simplifications", 20)
        return DirectionResult(
            direction=self.direction_type,
            generations_run=gen,
            best_genome=current,
            fitness_history=history,
            total_mutations=self._mutation_count,
            converged=converged,
            metadata={"simplifications": self._simplification_count},
        )


DIRECTION_REGISTRY: Dict[DirectionType, type] = {
    DirectionType.FORWARD: ForwardDirection,
    DirectionType.LATERAL: LateralDirection,
    DirectionType.REVERSE: ReverseDirection,
}


# String to DirectionType mapping for test compatibility
_DIRECTION_NAME_MAP = {
    "forward": DirectionType.FORWARD,
    "performance": DirectionType.FORWARD,
    "lateral": DirectionType.LATERAL,
    "capability": DirectionType.LATERAL,
    "reverse": DirectionType.REVERSE,
    "robustness": DirectionType.REVERSE,
}

def create_direction(
    direction_type: DirectionType | str,
    config: Optional[DirectionConfig] = None,
) -> EvolutionDirection:
    # Handle string input
    if isinstance(direction_type, str):
        direction_type = _DIRECTION_NAME_MAP.get(direction_type.lower())
        if direction_type is None:
            raise ValueError(f"Unknown direction name: {direction_type}")
    
    cls = DIRECTION_REGISTRY.get(direction_type)
    if cls is None:
        raise ValueError(f"Unknown direction type: {direction_type}")
    return cls(config=config)


def evolve_multi_direction(
    seed: Genome,
    config: Optional[DirectionConfig] = None,
    directions: Optional[List[DirectionType]] = None,
) -> Dict[DirectionType, DirectionResult]:
    if directions is None:
        directions = list(DirectionType)
    results: Dict[DirectionType, DirectionResult] = {}
    for d in directions:
        direction = create_direction(d, config)
        result = direction.evolve(seed)
        results[d] = result
        logger.info(
            "Direction %s: %d generations, fitness %.4f",
            d.name,
            result.generations_run,
            result.best_genome.fitness,
        )
    return results
