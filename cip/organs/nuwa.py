"""女娲 (Nuwa) — Candidate generation organ.

Responsibilities:
  - Read the genome produced by Taotie
  - Synthesize candidate solutions, patches, or refactors
  - Each candidate carries a proposal and estimated fitness delta
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field

from .base import BaseOrgan, OrganContext, OrganEnv, OrganState, Tool

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Candidate:
    """A single proposed evolution candidate."""
    candidate_id: str
    description: str
    patch: str
    target_fragment: str
    estimated_delta: float  # predicted fitness improvement
    confidence: float       # 0.0–1.0 LLM confidence
    created_at: float = field(default_factory=time.time)
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "candidate_id": self.candidate_id,
            "description": self.description,
            "patch": self.patch[:500],
            "target_fragment": self.target_fragment,
            "estimated_delta": self.estimated_delta,
            "confidence": self.confidence,
            "created_at": self.created_at,
        }


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

def _tool_rank_candidates(candidates_json: str) -> list[dict]:
    """Sort candidates by estimated_delta * confidence descending."""
    try:
        cands = json.loads(candidates_json)
    except json.JSONDecodeError:
        return []
    cands.sort(key=lambda c: c.get("estimated_delta", 0) * c.get("confidence", 0), reverse=True)
    return cands


def _tool_estimate_delta(current_fitness: float, proposal: str) -> float:
    """Rough heuristic delta estimate based on keyword signals."""
    boost_keywords = ["optimize", "cache", "refactor", "simplify", "deduplicate", "parallelize"]
    penalty_keywords = ["hack", "workaround", "temporary", "todo", "fixme"]
    boost = sum(0.05 for kw in boost_keywords if kw in proposal.lower())
    penalty = sum(0.08 for kw in penalty_keywords if kw in proposal.lower())
    delta = boost - penalty
    return round(max(-0.5, min(0.5, delta)), 4)


# ---------------------------------------------------------------------------
# Nuwa organ
# ---------------------------------------------------------------------------

class Nuwa(BaseOrgan):
    """女娲 — the mother goddess who creates life.  Generates candidate evolutions."""

    name = "nuwa"
    description = "Generate candidate evolution patches from genome DNA"

    GENERATE_SYSTEM_PROMPT = """\
You are 女娲 (Nuwa), the candidate-generation organ of Hermes.

Input: a genome (list of DNA fragments with features: complexity, quality, risk, novelty).
Task: propose up to 5 candidate patches that would improve overall fitness.

For each candidate provide:
- description: human-readable explanation
- patch: the proposed code change (unified diff or new code block)
- target_fragment: fragment_id this candidate targets
- estimated_delta: float, predicted fitness improvement (-1.0 to +1.0)
- confidence: float, how confident you are (0.0 to 1.0)

Prioritize:
1. High-risk fragments (safety)
2. Low-quality fragments (quality uplift)
3. High-complexity fragments (simplification)

Return a JSON array of candidate objects.
"""

    def __init__(self, env: OrganEnv | None = None) -> None:
        super().__init__(env)
        self._candidates: list[Candidate] = []

    def system_prompt(self) -> str:
        return self.GENERATE_SYSTEM_PROMPT

    def tools(self) -> list[Tool]:
        return [
            Tool("rank_candidates", "Rank candidates by estimated improvement",
                 _tool_rank_candidates),
            Tool("estimate_delta", "Estimate fitness delta for a proposal",
                 _tool_estimate_delta),
        ]

    async def process(self, ctx: OrganContext) -> OrganContext:
        self.log.info("process started", run_id=ctx.run_id)
        ctx.state = OrganState.RUNNING

        genome_dict = ctx.retrieve("genome_dict", {})
        fragments = genome_dict.get("fragments", [])

        if not fragments:
            self.log.warn("no fragments in genome, generating from fallback")
            fragments = self._fallback_fragments()

        self._candidates = self._generate_candidates(fragments, ctx)

        ctx.store("candidates", self._candidates)
        ctx.store("candidates_dict", [c.to_dict() for c in self._candidates])
        ctx.record("nuwa.complete", candidate_count=len(self._candidates))

        self.log.info(f"generated {len(self._candidates)} candidates", run_id=ctx.run_id)
        return ctx

    # ---- Internal logic ----

    def _generate_candidates(self, fragments: list[dict], ctx: OrganContext) -> list[Candidate]:
        candidates: list[Candidate] = []
        for frag in fragments:
            if frag.get("category") in ("test", "config"):
                continue
            cands_for_frag = self._synthesize_for_fragment(frag, ctx)
            candidates.extend(cands_for_frag)
        ranked = sorted(
            candidates,
            key=lambda c: c.estimated_delta * c.confidence,
            reverse=True,
        )
        return ranked[:5]

    def _synthesize_for_fragment(self, frag: dict, ctx: OrganContext) -> list[Candidate]:
        cands: list[Candidate] = []
        cid_prefix = f"cand-{ctx.run_id}"

        features = frag.get("features", {})
        complexity = features.get("complexity", 0.5)
        quality = features.get("quality", 0.5)
        risk = features.get("risk", 0.0)
        fid = frag.get("fragment_id", "unknown")

        if risk > 0.3:
            cands.append(Candidate(
                candidate_id=f"{cid_prefix}-{uuid.uuid4().hex[:6]}",
                description=f"Reduce risk in {fid}: eliminate dangerous patterns",
                patch=f"- # removed risky call in {fid}\n+ # replaced with safe alternative",
                target_fragment=fid,
                estimated_delta=_tool_estimate_delta(0, "optimize security fix"),
                confidence=0.7,
                metadata={"trigger": "high_risk"},
            ))

        if complexity > 0.6:
            cands.append(Candidate(
                candidate_id=f"{cid_prefix}-{uuid.uuid4().hex[:6]}",
                description=f"Simplify high-complexity block in {fid}",
                patch=f"# refactored {fid} to reduce nesting",
                target_fragment=fid,
                estimated_delta=_tool_estimate_delta(0, "refactor simplify"),
                confidence=0.6,
                metadata={"trigger": "high_complexity"},
            ))

        if quality < 0.5:
            cands.append(Candidate(
                candidate_id=f"{cid_prefix}-{uuid.uuid4().hex[:6]}",
                description=f"Add type hints and docstrings to {fid}",
                patch=f"# added types and docs to {fid}",
                target_fragment=fid,
                estimated_delta=_tool_estimate_delta(0, "deduplicate documentation quality"),
                confidence=0.5,
                metadata={"trigger": "low_quality"},
            ))

        return cands

    @staticmethod
    def _fallback_fragments() -> list[dict]:
        return [
            {
                "fragment_id": "frag-fallback-0001",
                "category": "function",
                "features": {"complexity": 0.8, "quality": 0.3, "risk": 0.5, "novelty": 0.6},
            },
            {
                "fragment_id": "frag-fallback-0002",
                "category": "class",
                "features": {"complexity": 0.4, "quality": 0.7, "risk": 0.1, "novelty": 0.3},
            },
        ]
