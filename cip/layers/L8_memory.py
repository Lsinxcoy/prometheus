"""L8: Memory evolution layer.

Manages the agent's memory systems including short-term, long-term,
episodic, and semantic memory with consolidation and retrieval optimization.
"""

import random
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .base import EvolutionLayer, EvaluationResult, MutationResult, ValidationResult


@dataclass
class MemoryEntry:
    key: str
    content: Any
    memory_type: str = "episodic"
    strength: float = 0.5
    access_count: int = 0
    last_accessed: float = field(default_factory=time.time)
    created_at: float = field(default_factory=time.time)
    tags: List[str] = field(default_factory=list)
    associations: List[str] = field(default_factory=list)


MEMORY_TYPES = ["short_term", "long_term", "episodic", "semantic", "procedural"]


class MemoryLayer(EvolutionLayer):
    """Layer 8: Evolves memory management, consolidation, and retrieval."""

    MAX_MEMORIES = 200
    DECAY_RATE = 0.01
    CONSOLIDATION_THRESHOLD = 0.7

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(layer_id=8, name="Memory", config=config)
        self.memories: Dict[str, MemoryEntry] = {}
        self._retrieval_accuracy: List[float] = []
        self._consolidation_count: int = 0

    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        op = random.choice(["store", "consolidate", "prune", "associate", "decay"])
        mutated = {k: MemoryEntry(**v.__dict__) for k, v in self.memories.items()}

        if op == "store":
            entry = MemoryEntry(
                key=f"mem_{self._iteration}_{random.randint(0, 999)}",
                content=state.get("new_content", "evolved memory"),
                memory_type=random.choice(MEMORY_TYPES),
                strength=random.uniform(0.3, 0.7),
                tags=[random.choice(MEMORY_TYPES)],
            )
            if len(mutated) < self.MAX_MEMORIES:
                mutated[entry.key] = entry
            delta = 0.1

        elif op == "consolidate" and mutated:
            weak = [k for k, v in mutated.items() if v.strength < self.CONSOLIDATION_THRESHOLD]
            if weak:
                key = random.choice(weak)
                mutated[key].strength = min(1.0, mutated[key].strength + 0.15)
                mutated[key].memory_type = "long_term"
                self._consolidation_count += 1
            delta = 0.08

        elif op == "prune" and mutated:
            weakest = min(mutated, key=lambda k: mutated[k].strength)
            if mutated[weakest].strength < 0.2:
                del mutated[weakest]
            delta = 0.03

        elif op == "associate" and len(mutated) >= 2:
            keys = random.sample(list(mutated.keys()), 2)
            mutated[keys[0]].associations.append(keys[1])
            mutated[keys[1]].associations.append(keys[0])
            delta = 0.05

        else:
            for entry in mutated.values():
                age = time.time() - entry.last_accessed
                decay = self.DECAY_RATE * (age / 3600)
                entry.strength = max(0.01, entry.strength - decay)
            delta = 0.02

        self.compute_hash({k: v.__dict__ for k, v in mutated.items()})
        return MutationResult(success=True, payload=mutated, delta=delta, metadata={"op": op})

    def validate(self, candidate: Any) -> ValidationResult:
        errors = []
        if not isinstance(candidate, dict):
            return ValidationResult(valid=False, errors=["Must be dict"])

        for key, entry in candidate.items():
            if not isinstance(entry, MemoryEntry):
                errors.append(f"{key}: must be MemoryEntry")
                continue
            if entry.strength < 0 or entry.strength > 1.0:
                errors.append(f"{key}: strength out of [0,1]")
            if entry.memory_type not in MEMORY_TYPES:
                errors.append(f"{key}: invalid memory_type")

        return ValidationResult(valid=len(errors) == 0, errors=errors, score=1.0 - len(errors) * 0.3)

    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        base_score = self._memory_score(baseline) if isinstance(baseline, dict) else 0.5
        cand_score = self._memory_score(candidate)

        metrics = {
            "memory_score": cand_score,
            "avg_strength": self._avg_strength(candidate),
            "type_diversity": self._type_diversity(candidate),
            "consolidation_rate": self._consolidation_count / max(self._iteration, 1),
            "association_density": self._association_density(candidate),
        }
        return EvaluationResult(score=cand_score, metrics=metrics, improved=cand_score > base_score + 0.02)

    def _memory_score(self, memories: Dict[str, MemoryEntry]) -> float:
        if not memories:
            return 0.0
        avg_str = sum(m.strength for m in memories.values()) / len(memories)
        diversity = len(set(m.memory_type for m in memories.values())) / len(MEMORY_TYPES)
        assoc_density = self._association_density(memories)
        return avg_str * 0.4 + diversity * 0.3 + assoc_density * 0.2 + 0.1

    def _avg_strength(self, memories: Dict[str, MemoryEntry]) -> float:
        if not memories:
            return 0
        return sum(m.strength for m in memories.values()) / len(memories)

    def _type_diversity(self, memories: Dict[str, MemoryEntry]) -> float:
        if not memories:
            return 0
        types = set(m.memory_type for m in memories.values())
        return len(types) / len(MEMORY_TYPES)

    def _association_density(self, memories: Dict[str, MemoryEntry]) -> float:
        if not memories:
            return 0
        total_assocs = sum(len(m.associations) for m in memories.values())
        max_assocs = len(memories) * (len(memories) - 1)
        return min(1.0, total_assocs / max(max_assocs, 1))

    def recall(self, query: str, top_k: int = 5) -> List[MemoryEntry]:
        scored = []
        for entry in self.memories.values():
            relevance = sum(1 for tag in entry.tags if tag in query.lower())
            score = entry.strength * 0.7 + relevance * 0.3
            scored.append((score, entry))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [entry for _, entry in scored[:top_k]]

    def get_stats(self) -> Dict[str, Any]:
        base = super().get_stats()
        base.update({
            "total_memories": len(self.memories),
            "consolidations": self._consolidation_count,
            "avg_strength": self._avg_strength(self.memories),
        })
        return base
