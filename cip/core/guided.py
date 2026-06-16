"""
CIP Hermes v2 - Goal-Driven Evolution
Guided evolution with explicit objectives, constraints, and milestones.
"""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .engine import Genome, EvolutionConfig, EvolutionEngine

logger = logging.getLogger(__name__)


class GoalStatus(Enum):
    PENDING = auto()
    IN_PROGRESS = auto()
    ACHIEVED = auto()
    FAILED = auto()
    SKIPPED = auto()


@dataclass
class Constraint:
    name: str
    description: str
    check: Callable[[Genome], bool]
    weight: float = 1.0
    hard: bool = True

    def is_satisfied(self, genome: Genome) -> bool:
        return self.check(genome)


@dataclass
class Objective:
    name: str
    description: str
    evaluate: Callable[[Genome], float]
    target_value: float = 1.0
    weight: float = 1.0
    status: GoalStatus = GoalStatus.PENDING
    best_score: float = 0.0
    history: List[float] = field(default_factory=list)

    def score(self, genome: Genome) -> float:
        raw = self.evaluate(genome)
        self.best_score = max(self.best_score, raw)
        self.history.append(raw)
        return raw * self.weight

    def is_achieved(self) -> bool:
        return self.best_score >= self.target_value

    def progress(self) -> float:
        if self.target_value <= 0:
            return 1.0 if self.best_score > 0 else 0.0
        return min(1.0, self.best_score / self.target_value)


@dataclass
class Milestone:
    name: str
    objectives: List[str]
    target_progress: float = 0.8
    status: GoalStatus = GoalStatus.PENDING
    achieved_at_generation: Optional[int] = None


@dataclass
class GoalConfig:
    objectives: List[Objective] = field(default_factory=list)
    constraints: List[Constraint] = field(default_factory=list)
    milestones: List[Milestone] = field(default_factory=list)
    population_size: int = 50
    max_generations: int = 100
    penalty_for_constraint_violation: float = 0.5
    reward_for_milestone: float = 0.1
    fitness_function: Optional[Callable[[Genome], float]] = None
    layer_configs: Dict[str, Dict[str, Any]] = field(default_factory=dict)


@dataclass
class GoalEvolutionResult:
    best_genome: Genome
    generations_run: int
    objectives_achieved: int
    objectives_total: int
    milestones_achieved: int
    milestones_total: int
    constraint_violations: int
    fitness_history: List[float]
    objective_progress: Dict[str, float]
    elapsed_seconds: float


class GuidedEvolutionEngine:
    def __init__(self, config: Optional[GoalConfig] = None):
        self.config = config or GoalConfig()
        self._setup_engine()
        self._constraint_violation_count = 0
        self._generation = 0

    def _setup_engine(self) -> None:
        def composite_fitness(genome: Genome) -> float:
            score = 0.0
            for obj in self.config.objectives:
                score += obj.score(genome)
            for constraint in self.config.constraints:
                if not constraint.is_satisfied(genome):
                    score -= self.config.penalty_for_constraint_violation * constraint.weight
                    self._constraint_violation_count += 1
            if self.config.fitness_function:
                score += self.config.fitness_function(genome)
            return score

        self.engine = EvolutionEngine(
            EvolutionConfig(
                population_size=self.config.population_size,
                generations=self.config.max_generations,
                fitness_function=composite_fitness,
                layer_configs=self.config.layer_configs,
            )
        )

    def _check_milestones(self, generation: int) -> None:
        for milestone in self.config.milestones:
            if milestone.status != GoalStatus.PENDING:
                continue
            obj_map = {obj.name: obj for obj in self.config.objectives}
            relevant = [obj_map[name] for name in milestone.objectives if name in obj_map]
            if not relevant:
                continue
            avg_progress = sum(obj.progress() for obj in relevant) / len(relevant)
            if avg_progress >= milestone.target_progress:
                milestone.status = GoalStatus.ACHIEVED
                milestone.achieved_at_generation = generation
                logger.info("Milestone '%s' achieved at generation %d", milestone.name, generation)
                for obj in relevant:
                    obj.status = GoalStatus.ACHIEVED

    def _update_objective_statuses(self) -> None:
        for obj in self.config.objectives:
            if obj.is_achieved():
                obj.status = GoalStatus.ACHIEVED
            elif obj.history:
                obj.status = GoalStatus.IN_PROGRESS

    def seed(self, code: str) -> None:
        self.engine.seed_population(code)

    def run(self) -> GoalEvolutionResult:
        t0 = time.monotonic()
        fitness_history: List[float] = []
        logger.info(
            "Starting guided evolution: %d objectives, %d constraints, %d milestones",
            len(self.config.objectives),
            len(self.config.constraints),
            len(self.config.milestones),
        )
        for gen in range(self.config.max_generations):
            self._generation = gen
            self._constraint_violation_count = 0
            self.engine.evolve_generation()
            self._update_objective_statuses()
            self._check_milestones(gen)
            if self.engine.population:
                best = max(self.engine.population, key=lambda g: g.fitness)
                fitness_history.append(best.fitness)
            all_achieved = all(obj.is_achieved() for obj in self.config.objectives) if self.config.objectives else False
            if all_achieved:
                logger.info("All objectives achieved at generation %d", gen + 1)
                break
            all_milestones_done = all(
                m.status == GoalStatus.ACHIEVED for m in self.config.milestones
            ) if self.config.milestones else False
            if all_milestones_done and gen > 0:
                logger.info("All milestones achieved at generation %d", gen + 1)
                break
        self.engine.evaluate_population()
        self.engine.population.sort(key=lambda g: g.fitness, reverse=True)
        best_genome = self.engine.population[0] if self.engine.population else Genome(code="")
        elapsed = time.monotonic() - t0
        obj_progress = {obj.name: obj.progress() for obj in self.config.objectives}
        return GoalEvolutionResult(
            best_genome=best_genome,
            generations_run=self._generation + 1,
            objectives_achieved=sum(1 for obj in self.config.objectives if obj.is_achieved()),
            objectives_total=len(self.config.objectives),
            milestones_achieved=sum(1 for m in self.config.milestones if m.status == GoalStatus.ACHIEVED),
            milestones_total=len(self.config.milestones),
            constraint_violations=self._constraint_violation_count,
            fitness_history=fitness_history,
            objective_progress=obj_progress,
            elapsed_seconds=elapsed,
        )

    def add_objective(self, objective: Objective) -> None:
        self.config.objectives.append(objective)

    def add_constraint(self, constraint: Constraint) -> None:
        self.config.constraints.append(constraint)

    def add_milestone(self, milestone: Milestone) -> None:
        self.config.milestones.append(milestone)

    def get_status(self) -> Dict[str, Any]:
        return {
            "generation": self._generation,
            "objectives": [
                {
                    "name": obj.name,
                    "status": obj.status.name,
                    "progress": obj.progress(),
                    "best_score": obj.best_score,
                }
                for obj in self.config.objectives
            ],
            "milestones": [
                {
                    "name": m.name,
                    "status": m.status.name,
                    "achieved_at": m.achieved_at_generation,
                }
                for m in self.config.milestones
            ],
            "constraint_violations": self._constraint_violation_count,
        }

    def suggest_focus(self) -> Optional[str]:
        unachieved = [obj for obj in self.config.objectives if not obj.is_achieved()]
        if not unachieved:
            return None
        weakest = min(unachieved, key=lambda o: o.progress())
        return weakest.name
