"""守卫 (Guard) — Promotion decision organ.

Responsibilities:
  - Review validation reports from Pool
  - Decide which variants are promoted to production
  - Enforce safety, quality, and fitness thresholds
  - Produce a promotion manifest
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum, auto

from .base import BaseOrgan, OrganContext, OrganEnv, OrganState, Tool

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

class Decision(Enum):
    PROMOTE = auto()
    HOLD = auto()
    REJECT = auto()


@dataclass
class PromotionEntry:
    """One variant's promotion decision."""
    variant_id: str
    decision: Decision
    score: float
    reasons: list[str] = field(default_factory=list)
    reviewed_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "variant_id": self.variant_id,
            "decision": self.decision.name,
            "score": self.score,
            "reasons": self.reasons,
            "reviewed_at": self.reviewed_at,
        }


@dataclass
class PromotionManifest:
    """Final promotion manifest for one evolution cycle."""
    run_id: str
    promoted: list[PromotionEntry] = field(default_factory=list)
    held: list[PromotionEntry] = field(default_factory=list)
    rejected: list[PromotionEntry] = field(default_factory=list)
    total_reviewed: int = 0
    created_at: float = field(default_factory=time.time)

    def add(self, entry: PromotionEntry) -> None:
        if entry.decision == Decision.PROMOTE:
            self.promoted.append(entry)
        elif entry.decision == Decision.HOLD:
            self.held.append(entry)
        else:
            self.rejected.append(entry)
        self.total_reviewed += 1

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "promoted": [e.to_dict() for e in self.promoted],
            "held": [e.to_dict() for e in self.held],
            "rejected": [e.to_dict() for e in self.rejected],
            "total_reviewed": self.total_reviewed,
            "created_at": self.created_at,
        }


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

def _tool_evaluate_score(safety: float, overall: float, delta: float) -> float:
    """Weighted composite score: 40% safety + 30% overall + 30% delta."""
    return round(0.4 * safety + 0.3 * overall + 0.3 * max(0, delta), 3)


def _tool_threshold_check(score: float, threshold: float) -> dict:
    return {"pass": score >= threshold, "score": score, "threshold": threshold}


# ---------------------------------------------------------------------------
# Guard organ
# ---------------------------------------------------------------------------

class Guard(BaseOrgan):
    """守卫 — the guardian at the gate of production."""

    name = "guard"
    description = "Decide which variants are promoted, held, or rejected"

    DECIDE_SYSTEM_PROMPT = """\
You are 守卫 (Guard), the promotion-decision organ of Hermes.

Input: validation reports from Pool + candidate metadata from Nuwa/Darwin.
Task: for each variant, decide:
  PROMOTE — variant meets all thresholds, ready for production
  HOLD    — variant shows promise but needs more validation
  REJECT  — variant fails critical checks

Decision criteria:
1. safety_score >= 0.7   (non-negotiable)
2. overall_score >= {threshold}   (configurable)
3. estimated_delta > 0    (must improve fitness)

Output a PromotionManifest with promote/hold/reject lists.
For each entry include a short reason list explaining the decision.
"""

    def __init__(self, env: OrganEnv | None = None) -> None:
        super().__init__(env)
        self._manifest: PromotionManifest | None = None

    def system_prompt(self) -> str:
        threshold = self.env.promotion_threshold
        return self.DECIDE_SYSTEM_PROMPT.replace("{threshold}", str(threshold))

    def tools(self) -> list[Tool]:
        return [
            Tool("evaluate_score", "Compute weighted composite score",
                 _tool_evaluate_score),
            Tool("threshold_check", "Check score against threshold",
                 _tool_threshold_check),
        ]

    async def process(self, ctx: OrganContext) -> OrganContext:
        self.log.info("process started", run_id=ctx.run_id)
        ctx.state = OrganState.RUNNING

        reports_dict = ctx.retrieve("reports_dict", [])
        candidates_dict = ctx.retrieve("candidates_dict", [])
        variants_dict = ctx.retrieve("variants_dict", [])

        self._manifest = self._decide(reports_dict, candidates_dict, variants_dict, ctx)

        ctx.store("manifest", self._manifest)
        ctx.store("manifest_dict", self._manifest.to_dict())
        ctx.record("guard.complete",
                    promoted=len(self._manifest.promoted),
                    held=len(self._manifest.held),
                    rejected=len(self._manifest.rejected))

        self.log.info(
            f"decided: {len(self._manifest.promoted)} promote, "
            f"{len(self._manifest.held)} hold, "
            f"{len(self._manifest.rejected)} reject",
            run_id=ctx.run_id,
        )
        return ctx

    # ---- Internal logic ----

    def _decide(
        self,
        reports: list[dict],
        candidates: list[dict],
        variants: list[dict],
        ctx: OrganContext,
    ) -> PromotionManifest:
        manifest = PromotionManifest(run_id=ctx.run_id)

        variant_lookup = {v.get("variant_id", ""): v for v in variants}
        candidate_lookup = {c.get("candidate_id", ""): c for c in candidates}

        for report in reports:
            vid = report.get("variant_id", "")
            safety = report.get("safety_score", 0.0)
            overall = report.get("overall_score", 0.0)
            verdict = report.get("verdict", "FAIL")

            variant = variant_lookup.get(vid, {})
            parent_ids = variant.get("parent_ids", [])
            delta = 0.0
            for pid in parent_ids:
                c = candidate_lookup.get(pid, {})
                delta = max(delta, c.get("estimated_delta", 0.0))

            composite = _tool_evaluate_score(safety, overall, delta)
            threshold_result = _tool_threshold_check(composite, self.env.promotion_threshold)

            reasons: list[str] = []
            decision = Decision.REJECT

            if safety < 0.7:
                reasons.append(f"safety_score {safety:.2f} < 0.7")
                decision = Decision.REJECT
            elif verdict == "FAIL":
                reasons.append("sandbox verdict FAIL")
                decision = Decision.REJECT
            elif not threshold_result["pass"]:
                reasons.append(f"composite {composite:.3f} < threshold {self.env.promotion_threshold}")
                decision = Decision.HOLD
            else:
                reasons.append(f"composite {composite:.3f} meets all criteria")
                reasons.append(f"estimated_delta={delta:.3f}")
                decision = Decision.PROMOTE

            entry = PromotionEntry(
                variant_id=vid,
                decision=decision,
                score=composite,
                reasons=reasons,
            )
            manifest.add(entry)

        return manifest

    @staticmethod
    def _fallback_data() -> tuple[list[dict], list[dict], list[dict]]:
        reports = [{"variant_id": "var-fallback-0001", "safety_score": 0.9,
                    "overall_score": 0.8, "verdict": "PASS"}]
        candidates = [{"candidate_id": "cand-fallback-0001", "estimated_delta": 0.15}]
        variants = [{"variant_id": "var-fallback-0001", "parent_ids": ["cand-fallback-0001"]}]
        return reports, candidates, variants
