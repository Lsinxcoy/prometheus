"""
CIP Hermes v2 - Parallel Evolution Engine
Concurrent evolution across multiple populations with migration.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, Future, as_completed
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .engine import Genome, EvolutionConfig, EvolutionEngine, Layer

logger = logging.getLogger(__name__)


@dataclass
class IslandConfig:
    population_size: int = 25
    generations: int = 50
    migration_interval: int = 10
    migration_count: int = 3
    mutation_rate: float = 0.1
    fitness_function: Optional[Callable[[Genome], float]] = None
    layer_configs: Dict[str, Dict[str, Any]] = field(default_factory=dict)


@dataclass
class MigrationEvent:
    source_island: int
    target_island: int
    migrants: List[Genome]
    generation: int
    timestamp: float = field(default_factory=time.monotonic)


@dataclass
class IslandResult:
    island_id: int
    best_genome: Genome
    generations_run: int
    fitness_history: List[float]
    migrations_sent: int
    migrations_received: int
    total_mutations: int


class Island:
    def __init__(self, island_id: int, config: IslandConfig):
        self.island_id = island_id
        self.config = config
        self.engine = EvolutionEngine(
            EvolutionConfig(
                population_size=config.population_size,
                generations=config.generations,
                mutation_rate=config.mutation_rate,
                fitness_function=config.fitness_function,
                layer_configs=config.layer_configs,
            )
        )
        self.migrations_sent = 0
        self.migrations_received = 0
        self._lock = threading.Lock()

    def seed(self, code: str) -> None:
        self.engine.seed_population(code)

    def inject_migrants(self, migrants: List[Genome]) -> None:
        with self._lock:
            self.engine.population.extend(migrants)
            if len(self.engine.population) > self.config.population_size * 2:
                self.engine.population.sort(key=lambda g: g.fitness, reverse=True)
                self.engine.population = self.engine.population[: self.config.population_size]
            self.migrations_received += len(migrants)

    def extract_migrants(self, count: int) -> List[Genome]:
        with self._lock:
            self.engine.population.sort(key=lambda g: g.fitness, reverse=True)
            elite_count = max(1, count)
            migrants = [
                Genome(code=g.code, fitness=g.fitness, lineage=list(g.lineage))
                for g in self.engine.population[:elite_count]
            ]
            self.migrations_sent += len(migrants)
            return migrants

    def evolve_single(self) -> Dict[str, Any]:
        results = self.engine.evolve_generation()
        return {
            "generation": self.engine.generation,
            "best_fitness": self.engine.population[0].fitness if self.engine.population else 0.0,
            "mutations": sum(len(r.mutations) for r in results),
        }

    def run(self) -> IslandResult:
        history: List[float] = []
        total_mutations = 0
        for gen in range(self.config.generations):
            result = self.evolve_single()
            history.append(result["best_fitness"])
            total_mutations += result["mutations"]
        self.engine.evaluate_population()
        self.engine.population.sort(key=lambda g: g.fitness, reverse=True)
        return IslandResult(
            island_id=self.island_id,
            best_genome=self.engine.population[0] if self.engine.population else Genome(code=""),
            generations_run=self.config.generations,
            fitness_history=history,
            migrations_sent=self.migrations_sent,
            migrations_received=self.migrations_received,
            total_mutations=total_mutations,
        )


class ParallelEvolutionEngine:
    def __init__(
        self,
        island_config: Optional[IslandConfig] = None,
        num_islands: int = 4,
        max_workers: Optional[int] = None,
    ):
        self.island_config = island_config or IslandConfig()
        self.num_islands = num_islands
        self.max_workers = max_workers or min(num_islands, 4)
        self.islands: List[Island] = []
        self.migration_history: List[MigrationEvent] = []
        self._stop_event = threading.Event()
        self._init_islands()

    def _init_islands(self) -> None:
        for i in range(self.num_islands):
            cfg = IslandConfig(
                population_size=self.island_config.population_size,
                generations=self.island_config.generations,
                migration_interval=self.island_config.migration_interval,
                migration_count=self.island_config.migration_count,
                mutation_rate=self.island_config.mutation_rate * (1.0 + i * 0.05),
                fitness_function=self.island_config.fitness_function,
                layer_configs=self.island_config.layer_configs,
            )
            self.islands.append(Island(i, cfg))
        logger.info("Initialized %d islands", self.num_islands)

    def seed_all(self, code: str) -> None:
        for island in self.islands:
            island.seed(code)

    def _perform_migration(self, generation: int) -> None:
        if self.num_islands < 2:
            return
        for i, island in enumerate(self.islands):
            if generation % island.config.migration_interval != 0:
                continue
            migrants = island.extract_migrants(island.config.migration_count)
            target_idx = (i + 1) % self.num_islands
            self.islands[target_idx].inject_migrants(migrants)
            event = MigrationEvent(
                source_island=i,
                target_island=target_idx,
                migrants=migrants,
                generation=generation,
            )
            self.migration_history.append(event)
            logger.debug(
                "Migration: island %d -> %d (%d migrants) at gen %d",
                i, target_idx, len(migrants), generation,
            )

    def evolve_round(self) -> List[Dict[str, Any]]:
        round_results: List[Dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures: Dict[Future, Island] = {}
            for island in self.islands:
                future = executor.submit(island.evolve_single)
                futures[future] = island
            for future in as_completed(futures):
                island = futures[future]
                try:
                    result = future.result()
                    result["island_id"] = island.island_id
                    round_results.append(result)
                except Exception as e:
                    logger.error("Island %d failed: %s", island.island_id, e)
                    round_results.append({
                        "island_id": island.island_id,
                        "error": str(e),
                    })
        return round_results

    def run(self, max_rounds: Optional[int] = None) -> List[IslandResult]:
        rounds = max_rounds or (self.island_config.generations // max(1, self.island_config.migration_interval))
        rounds = max(1, rounds)
        logger.info("Starting parallel evolution: %d islands, %d rounds", self.num_islands, rounds)
        for rnd in range(rounds):
            if self._stop_event.is_set():
                logger.info("Stop signal received at round %d", rnd)
                break
            gen = rnd * self.island_config.migration_interval
            self._perform_migration(gen)
            self.evolve_round()
            best_fitness = max(
                (island.engine.population[0].fitness for island in self.islands if island.engine.population),
                default=0.0,
            )
            logger.info("Round %d/%d: best_fitness=%.4f", rnd + 1, rounds, best_fitness)
        results: List[IslandResult] = []
        for island in self.islands:
            island.engine.evaluate_population()
            island.engine.population.sort(key=lambda g: g.fitness, reverse=True)
            history = [
                island.engine.population[0].fitness
            ] if island.engine.population else []
            results.append(IslandResult(
                island_id=island.island_id,
                best_genome=island.engine.population[0] if island.engine.population else Genome(code=""),
                generations_run=island.engine.generation,
                fitness_history=history,
                migrations_sent=island.migrations_sent,
                migrations_received=island.migrations_received,
                total_mutations=0,
            ))
        results.sort(key=lambda r: r.best_genome.fitness, reverse=True)
        return results

    def stop(self) -> None:
        self._stop_event.set()

    def get_global_best(self) -> Optional[Genome]:
        best: Optional[Genome] = None
        for island in self.islands:
            if island.engine.population:
                island_best = max(island.engine.population, key=lambda g: g.fitness)
                if best is None or island_best.fitness > best.fitness:
                    best = island_best
        return best

    def get_stats(self) -> Dict[str, Any]:
        stats = {
            "num_islands": self.num_islands,
            "total_migrations": len(self.migration_history),
            "islands": [],
        }
        for island in self.islands:
            s = island.engine.get_stats()
            s["island_id"] = island.island_id
            s["migrations_sent"] = island.migrations_sent
            s["migrations_received"] = island.migrations_received
            stats["islands"].append(s)
        return stats
