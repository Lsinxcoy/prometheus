"""达尔文 (Darwin) — Variant mutation organ.

Responsibilities:
  - Take Nuwa's candidates and apply evolutionary mutations
  - Cross-over between candidates
  - Mutation operators: crossover, point-mutation, deletion, insertion
  - Produce variant offspring with fitness estimates
"""

from __future__ import annotations

import hashlib
import random
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable

from .base import BaseOrgan, OrganContext, OrganEnv, OrganState, Tool

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Variant:
    """One mutated variant derived from a candidate."""
    variant_id: str
    parent_ids: list[str]
    operators: list[str]
    code: str
    estimated_fitness: float
    generation: int
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "variant_id": self.variant_id,
            "parent_ids": self.parent_ids,
            "operators": self.operators,
            "code": self.code[:500],
            "estimated_fitness": self.estimated_fitness,
            "generation": self.generation,
        }


# ---------------------------------------------------------------------------
# Mutation operators
# ---------------------------------------------------------------------------

class Mutator:
    """Collection of named mutation operators."""

    @staticmethod
    def crossover(a: str, b: str) -> str:
        """Combine first half of a with second half of b."""
        mid_a = len(a) // 2
        mid_b = len(b) // 2
        return a[:mid_a] + b[mid_b:]

    @staticmethod
    def point_mutation(code: str) -> str:
        """Randomly toggle a character."""
        if not code:
            return code
        idx = random.randrange(len(code))
        ch = code[idx]
        new_ch = chr(ord(ch) ^ 1)
        return code[:idx] + new_ch + code[idx + 1:]

    @staticmethod
    def deletion(code: str, length: int = 1) -> str:
        """Remove a random segment."""
        if len(code) <= length:
            return code
        idx = random.randrange(len(code) - length)
        return code[:idx] + code[idx + length:]

    @staticmethod
    def insertion(code: str, snippet: str = "# mutation\n") -> str:
        """Insert a snippet at a random position."""
        idx = random.randrange(max(1, len(code)))
        return code[:idx] + snippet + code[idx:]

    @staticmethod
    def duplication(code: str) -> str:
        """Duplicate a random line."""
        lines = code.splitlines(keepends=True)
        if not lines:
            return code
        idx = random.randrange(len(lines))
        return "".join(lines[:idx] + [lines[idx]] + lines[idx:])


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

def _tool_mutate(code: str, operator: str) -> str:
    m = Mutator()
    ops = {
        "crossover": lambda: m.crossover(code, code[::-1]),
        "point_mutation": lambda: m.point_mutation(code),
        "deletion": lambda: m.deletion(code),
        "insertion": lambda: m.insertion(code),
        "duplication": lambda: m.duplication(code),
    }
    fn = ops.get(operator, lambda: code)
    return fn()


def _tool_select_parents(candidates_json: str, top_k: int = 2) -> list[str]:
    """Select parent codes using tournament selection."""
    import json
    try:
        cands = json.loads(candidates_json)
    except (json.JSONDecodeError, TypeError):
        return []
    if len(cands) < 2:
        return [c.get("patch", "") for c in cands]
    tournament = random.sample(cands, min(top_k, len(cands)))
    tournament.sort(key=lambda c: c.get("estimated_delta", 0), reverse=True)
    return [c.get("patch", "") for c in tournament[:top_k]]


# ---------------------------------------------------------------------------
# Darwin organ
# ---------------------------------------------------------------------------

class Darwin(BaseOrgan):
    """达尔文 — natural selection through mutation and crossover."""

    name = "darwin"
    description = "Mutate candidates into variants via evolutionary operators"

    MUTATE_SYSTEM_PROMPT = """\
You are 达尔文 (Darwin), the mutation organ of Hermes.

Input: a list of candidate patches from Nuwa.
Task: apply evolutionary operators to produce variant offspring.

Operators available:
  crossover    — blend two parents
  point_mutation — small random change
  deletion     — remove a segment
  insertion    — add a snippet
  duplication  — duplicate a line

Strategy:
1. Select 2–3 parent candidates (tournament selection by estimated_delta).
2. For each parent, apply 1–2 random operators.
3. Cross over the top two parents to produce one hybrid.
4. Estimate the fitness of each variant.
5. Return up to 8 variants sorted by estimated_fitness.

Every variant must carry parent_ids and the operators used.
"""

    OPERATORS = ["crossover", "point_mutation", "deletion", "insertion", "duplication"]

    def __init__(self, env: OrganEnv | None = None) -> None:
        super().__init__(env)
        self._variants: list[Variant] = []
        self._mutator = Mutator()

    def system_prompt(self) -> str:
        return self.MUTATE_SYSTEM_PROMPT

    def tools(self) -> list[Tool]:
        return [
            Tool("mutate", "Apply a mutation operator to code", _tool_mutate,
                 schema={"code": {"type": "string"}, "operator": {"type": "string"}}),
            Tool("select_parents", "Tournament-select parent candidates",
                 _tool_select_parents),
        ]

    async def process(self, ctx: OrganContext) -> OrganContext:
        self.log.info("process started", run_id=ctx.run_id)
        ctx.state = OrganState.RUNNING

        candidates = ctx.retrieve("candidates", [])
        candidates_dict = ctx.retrieve("candidates_dict", [])

        if not candidates:
            candidates_dict = self._fallback_candidates()
            candidates = candidates_dict

        self._variants = self._evolve(candidates, candidates_dict, ctx)

        ctx.store("variants", self._variants)
        ctx.store("variants_dict", [v.to_dict() for v in self._variants])
        ctx.record("darwin.complete", variant_count=len(self._variants))

        self.log.info(f"produced {len(self._variants)} variants", run_id=ctx.run_id)
        return ctx

    # ---- Internal logic ----

    def _evolve(
        self,
        candidates: list,
        candidates_dict: list[dict],
        ctx: OrganContext,
    ) -> list[Variant]:
        variants: list[Variant] = []
        parent_codes = [c.patch if hasattr(c, "patch") else c.get("patch", "") for c in candidates][:4]
        parent_ids = [c.candidate_id if hasattr(c, "candidate_id") else c.get("candidate_id", "?") for c in candidates][:4]

        gen = ctx.retrieve("generation", 0) + 1

        # Point mutations for each parent
        for i, code in enumerate(parent_codes):
            if not code:
                continue
            op = random.choice(["point_mutation", "deletion", "duplication"])
            mutated = _tool_mutate(code, op)
            fitness = self._estimate_fitness(mutated)
            variants.append(Variant(
                variant_id=f"var-{ctx.run_id}-{uuid.uuid4().hex[:6]}",
                parent_ids=[parent_ids[i]] if i < len(parent_ids) else [],
                operators=[op],
                code=mutated,
                estimated_fitness=fitness,
                generation=gen,
            ))

        # Crossover between top two parents
        if len(parent_codes) >= 2 and parent_codes[0] and parent_codes[1]:
            crossed = self._mutator.crossover(parent_codes[0], parent_codes[1])
            fitness = self._estimate_fitness(crossed)
            variants.append(Variant(
                variant_id=f"var-{ctx.run_id}-{uuid.uuid4().hex[:6]}",
                parent_ids=parent_ids[:2],
                operators=["crossover"],
                code=crossed,
                estimated_fitness=fitness,
                generation=gen,
            ))

        # One double-mutation offspring
        if parent_codes:
            code = parent_codes[0]
            for op in random.sample(self.OPERATORS[:3], 2):
                code = _tool_mutate(code, op)
            fitness = self._estimate_fitness(code)
            variants.append(Variant(
                variant_id=f"var-{ctx.run_id}-{uuid.uuid4().hex[:6]}",
                parent_ids=[parent_ids[0]] if parent_ids else [],
                operators=["point_mutation", "insertion"],
                code=code,
                estimated_fitness=fitness,
                generation=gen,
            ))

        variants.sort(key=lambda v: v.estimated_fitness, reverse=True)
        return variants[:8]

    @staticmethod
    def _estimate_fitness(code: str) -> float:
        """Simple heuristic fitness for a code variant."""
        if not code:
            return 0.0
        lines = code.splitlines()
        loc = len(lines)
        has_docstring = any('"""' in l or "'''" in l for l in lines)
        has_types = any(":" in l and "->" in l for l in lines)
        fitness = 0.3
        if has_docstring:
            fitness += 0.2
        if has_types:
            fitness += 0.2
        if 10 < loc < 100:
            fitness += 0.15
        fitness += 0.15 * ((hash(code) % 100) / 100)
        return round(min(1.0, fitness), 4)

    @staticmethod
    def _fallback_candidates() -> list[dict]:
        return [
            {
                "candidate_id": "cand-fallback-0001",
                "patch": "def improved():\n    return optimized_result()",
                "estimated_delta": 0.1,
                "confidence": 0.5,
            },
            {
                "candidate_id": "cand-fallback-0002",
                "patch": "class Refactored:\n    '''Cleaner structure.'''\n    pass",
                "estimated_delta": 0.15,
                "confidence": 0.6,
            },
        ]
