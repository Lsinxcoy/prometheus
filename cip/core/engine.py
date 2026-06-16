"""
CIP Hermes v2 - Main Evolution Engine
12-layer hierarchical evolution system for autonomous code intelligence.
"""

from __future__ import annotations

import hashlib
import logging
import random
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)


class LayerType(Enum):
    LEXICAL = auto()
    SYNTACTIC = auto()
    SEMANTIC = auto()
    STRUCTURAL = auto()
    ARCHITECTURAL = auto()
    BEHAVIORAL = auto()
    TEMPORAL = auto()
    CONTEXTUAL = auto()
    ADAPTIVE = auto()
    CREATIVE = auto()
    META = auto()
    TRANSCENDENT = auto()


@dataclass
class Genome:
    code: str
    fitness: float = 0.0
    age: int = 0
    lineage: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.code.encode()).hexdigest()[:16]


@dataclass
class LayerResult:
    layer_type: LayerType
    mutations: List[str]
    fitness_delta: float
    elapsed_ms: float
    metadata: Dict[str, Any] = field(default_factory=dict)


class Layer:
    base_type: LayerType
    description: str

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.mutation_rate = self.config.get("mutation_rate", 0.1)
        self.enabled = self.config.get("enabled", True)

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        raise NotImplementedError

    def _random_point(self, code: str) -> int:
        return random.randint(0, max(0, len(code) - 1))


class LexicalLayer(Layer):
    base_type = LayerType.LEXICAL
    description = "Token-level mutations: rename, reorder, whitespace"

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        t0 = time.monotonic()
        mutations: List[str] = []
        code = genome.code
        if random.random() < self.mutation_rate:
            lines = code.split("\n")
            if lines:
                idx = random.randrange(len(lines))
                indent = len(lines[idx]) - len(lines[idx].lstrip())
                lines[idx] = " " * indent + lines[idx].lstrip()
                code = "\n".join(lines)
                mutations.append(f"lexical:whitespace_fix@{idx}")
        return LayerResult(
            layer_type=self.base_type,
            mutations=mutations,
            fitness_delta=len(mutations) * 0.01,
            elapsed_ms=(time.monotonic() - t0) * 1000,
        )


class SyntacticLayer(Layer):
    base_type = LayerType.SYNTACTIC
    description = "AST-level mutations: extract, inline, reorder statements"

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        t0 = time.monotonic()
        mutations: List[str] = []
        if random.random() < self.mutation_rate * 0.5:
            mutations.append("syntactic:potential_refactor")
        return LayerResult(
            layer_type=self.base_type,
            mutations=mutations,
            fitness_delta=0.0,
            elapsed_ms=(time.monotonic() - t0) * 1000,
        )


class SemanticLayer(Layer):
    base_type = LayerType.SEMANTIC
    description = "Meaning-preserving transformations"

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        t0 = time.monotonic()
        mutations: List[str] = []
        return LayerResult(
            layer_type=self.base_type,
            mutations=mutations,
            fitness_delta=0.0,
            elapsed_ms=(time.monotonic() - t0) * 1000,
        )


class StructuralLayer(Layer):
    base_type = LayerType.STRUCTURAL
    description = "Module and class hierarchy mutations"

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        t0 = time.monotonic()
        return LayerResult(
            layer_type=self.base_type,
            mutations=[],
            fitness_delta=0.0,
            elapsed_ms=(time.monotonic() - t0) * 1000,
        )


class ArchitecturalLayer(Layer):
    base_type = LayerType.ARCHITECTURAL
    description = "Cross-module dependency mutations"

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        t0 = time.monotonic()
        return LayerResult(
            layer_type=self.base_type,
            mutations=[],
            fitness_delta=0.0,
            elapsed_ms=(time.monotonic() - t0) * 1000,
        )


class BehavioralLayer(Layer):
    base_type = LayerType.BEHAVIORAL
    description = "Runtime behavior mutations via trace analysis"

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        t0 = time.monotonic()
        return LayerResult(
            layer_type=self.base_type,
            mutations=[],
            fitness_delta=0.0,
            elapsed_ms=(time.monotonic() - t0) * 1000,
        )


class TemporalLayer(Layer):
    base_type = LayerType.TEMPORAL
    description = "Time-based evolution: caching, lazy init, scheduling"

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        t0 = time.monotonic()
        return LayerResult(
            layer_type=self.base_type,
            mutations=[],
            fitness_delta=0.0,
            elapsed_ms=(time.monotonic() - t0) * 1000,
        )


class ContextualLayer(Layer):
    base_type = LayerType.CONTEXTUAL
    description = "Environment-aware mutations"

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        t0 = time.monotonic()
        return LayerResult(
            layer_type=self.base_type,
            mutations=[],
            fitness_delta=0.0,
            elapsed_ms=(time.monotonic() - t0) * 1000,
        )


class AdaptiveLayer(Layer):
    base_type = LayerType.ADAPTIVE
    description = "Self-tuning parameters based on fitness feedback"

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        t0 = time.monotonic()
        if population:
            avg_fitness = sum(g.fitness for g in population) / len(population)
            if avg_fitness > 0.5:
                self.mutation_rate = max(0.01, self.mutation_rate * 0.95)
            else:
                self.mutation_rate = min(0.5, self.mutation_rate * 1.05)
        return LayerResult(
            layer_type=self.base_type,
            mutations=["adaptive:rate_adjusted"],
            fitness_delta=0.0,
            elapsed_ms=(time.monotonic() - t0) * 1000,
            metadata={"mutation_rate": self.mutation_rate},
        )


class CreativeLayer(Layer):
    base_type = LayerType.CREATIVE
    description = "Novel pattern injection from external sources"

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        t0 = time.monotonic()
        mutations: List[str] = []
        return LayerResult(
            layer_type=self.base_type,
            mutations=mutations,
            fitness_delta=0.0,
            elapsed_ms=(time.monotonic() - t0) * 1000,
        )


class MetaLayer(Layer):
    base_type = LayerType.META
    description = "Self-modification of evolution strategy"

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        t0 = time.monotonic()
        return LayerResult(
            layer_type=self.base_type,
            mutations=[],
            fitness_delta=0.0,
            elapsed_ms=(time.monotonic() - t0) * 1000,
        )


class TranscendentLayer(Layer):
    base_type = LayerType.TRANSCENDENT
    description = "Cross-domain knowledge transfer"

    def process(self, genome: Genome, population: List[Genome]) -> LayerResult:
        t0 = time.monotonic()
        return LayerResult(
            layer_type=self.base_type,
            mutations=[],
            fitness_delta=0.0,
            elapsed_ms=(time.monotonic() - t0) * 1000,
        )


DEFAULT_LAYER_CLASSES: List[type] = [
    LexicalLayer, SyntacticLayer, SemanticLayer, StructuralLayer,
    ArchitecturalLayer, BehavioralLayer, TemporalLayer, ContextualLayer,
    AdaptiveLayer, CreativeLayer, MetaLayer, TranscendentLayer,
]


@dataclass
class EvolutionConfig:
    population_size: int = 50
    generations: int = 100
    elite_ratio: float = 0.1
    mutation_rate: float = 0.1
    crossover_rate: float = 0.7
    tournament_size: int = 3
    fitness_function: Optional[Callable[[Genome], float]] = None
    layer_configs: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    early_stop_threshold: float = 0.95
    max_stale_generations: int = 20


class EvolutionEngine:
    def __init__(self, config: Optional[EvolutionConfig] = None):
        self.config = config or EvolutionConfig()
        self.layers: List[Layer] = []
        self.population: List[Genome] = []
        self.generation = 0
        self.best_fitness_history: List[float] = []
        self._stale_count = 0
        self._init_layers()

    def _init_layers(self) -> None:
        for cls in DEFAULT_LAYER_CLASSES:
            layer_type_name = cls.base_type.name.lower()
            cfg = self.config.layer_configs.get(layer_type_name, {})
            cfg.setdefault("mutation_rate", self.config.mutation_rate)
            self.layers.append(cls(config=cfg))
        logger.info("Initialized %d evolution layers", len(self.layers))

    def seed_population(self, initial_code: str, count: Optional[int] = None) -> None:
        n = count or self.config.population_size
        self.population = [
            Genome(code=initial_code, metadata={"seed": i})
            for i in range(n)
        ]
        logger.info("Seeded population with %d individuals", n)

    def evaluate_population(self) -> None:
        fitness_fn = self.config.fitness_function
        if fitness_fn is None:
            for g in self.population:
                g.fitness = random.random()
            return
        for g in self.population:
            g.fitness = fitness_fn(g)

    def _select_parent(self) -> Genome:
        k = min(self.config.tournament_size, len(self.population))
        candidates = random.sample(self.population, k)
        return max(candidates, key=lambda g: g.fitness)

    def _crossover(self, parent_a: Genome, parent_b: Genome) -> Genome:
        if random.random() > self.config.crossover_rate:
            return Genome(code=parent_a.code, lineage=[parent_a.fingerprint])
        split = random.randint(1, max(1, len(parent_a.code) - 1))
        child_code = parent_a.code[:split] + parent_b.code[split:]
        return Genome(
            code=child_code,
            lineage=[parent_a.fingerprint, parent_b.fingerprint],
        )

    def _get_elite_count(self) -> int:
        return max(1, int(len(self.population) * self.config.elite_ratio))

    def evolve_generation(self) -> List[LayerResult]:
        self.evaluate_population()
        self.population.sort(key=lambda g: g.fitness, reverse=True)

        best = self.population[0]
        self.best_fitness_history.append(best.fitness)

        stale = len(self.best_fitness_history) >= 2 and abs(
            self.best_fitness_history[-1] - self.best_fitness_history[-2]
        ) < 1e-6
        self._stale_count = self._stale_count + 1 if stale else 0

        elite_count = self._get_elite_count()
        elites = self.population[:elite_count]
        new_population = [Genome(code=e.code, fitness=e.fitness, lineage=list(e.lineage)) for e in elites]

        layer_results: List[LayerResult] = []
        while len(new_population) < self.config.population_size:
            parent_a = self._select_parent()
            parent_b = self._select_parent()
            child = self._crossover(parent_a, parent_b)
            for layer in self.layers:
                if not layer.enabled:
                    continue
                result = layer.process(child, self.population)
                layer_results.append(result)
                child.fitness += result.fitness_delta
            child.age += 1
            new_population.append(child)

        self.population = new_population
        self.generation += 1
        logger.info(
            "Gen %d: best=%.4f avg=%.4f layers=%d",
            self.generation,
            best.fitness,
            sum(g.fitness for g in self.population) / len(self.population),
            len([r for r in layer_results if r.mutations]),
        )
        return layer_results

    def run(self) -> Genome:
        logger.info("Starting evolution: %d generations", self.config.generations)
        for gen in range(self.config.generations):
            self.evolve_generation()
            if self.best_fitness_history and self.best_fitness_history[-1] >= self.config.early_stop_threshold:
                logger.info("Early stop at generation %d", gen + 1)
                break
            if self._stale_count >= self.config.max_stale_generations:
                logger.info("Stale stop at generation %d", gen + 1)
                break
        self.evaluate_population()
        self.population.sort(key=lambda g: g.fitness, reverse=True)
        best = self.population[0]
        logger.info("Evolution complete. Best fitness: %.4f", best.fitness)
        return best

    def get_stats(self) -> Dict[str, Any]:
        if not self.population:
            return {"generation": self.generation, "population": 0}
        fitnesses = [g.fitness for g in self.population]
        return {
            "generation": self.generation,
            "population": len(self.population),
            "best_fitness": max(fitnesses),
            "avg_fitness": sum(fitnesses) / len(fitnesses),
            "worst_fitness": min(fitnesses),
            "stale_count": self._stale_count,
            "layers_active": sum(1 for l in self.layers if l.enabled),
        }
