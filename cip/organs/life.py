"""Life — Orchestrator that starts and coordinates all five organs.

Responsibilities:
  - Instantiate all five organs (Taotie → Nuwa → Darwin → Pool → Guard)
  - Run them in sequence through the shared OrganContext
  - Manage the overall evolution cycle lifecycle
  - Expose summary statistics and the final promotion manifest
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from .base import BaseOrgan, OrganContext, OrganEnv, OrganState
from .taotie import Taotie
from .nuwa import Nuwa
from .darwin import Darwin
from .pool import Pool
from .guard import Guard

# ---------------------------------------------------------------------------
# Pipeline stage descriptor
# ---------------------------------------------------------------------------

@dataclass
class StageResult:
    organ_name: str
    duration_s: float
    state: str
    artifact_keys: list[str]
    trace_count: int


# ---------------------------------------------------------------------------
# Life orchestrator
# ---------------------------------------------------------------------------

class Life:
    """Life — breathes the five organs into a single evolution cycle.

    Usage::

        life = Life(env=OrganEnv(...))
        result = await life.run(raw_artifact="...")
        manifest = result["manifest_dict"]

    Lifecycle:
        1. build()   — compile all organs
        2. run()     — execute the pipeline
        3. summary() — extract statistics
    """

    def __init__(self, env: OrganEnv | None = None) -> None:
        self.env = env or OrganEnv()
        self._organs: list[BaseOrgan] = [
            Taotie(self.env),
            Nuwa(self.env),
            Darwin(self.env),
            Pool(self.env),
            Guard(self.env),
        ]
        self._context: OrganContext | None = None
        self._stage_results: list[StageResult] = []

    # ---- Factor 5: build stage ----

    def build(self) -> None:
        """Factor 5 — compile prompts, validate config, wire tools."""
        for organ in self._organs:
            organ.build()

    # ---- Factor 7: main entry point ----

    async def run(self, raw_artifact: str = "", **kwargs: Any) -> dict[str, Any]:
        """Execute the full evolution pipeline.

        Args:
            raw_artifact: source code / diff / log to ingest
            **kwargs: extra values stored in context

        Returns:
            dict with manifest_dict, summary, and timing info.
        """
        self.build()

        ctx = OrganContext(env=self.env)
        ctx.store("raw_artifact", raw_artifact)
        for k, v in kwargs.items():
            ctx.store(k, v)

        self._context = ctx
        self._stage_results = []

        # Factor 8 — sequential asyncio pipeline
        for organ in self._organs:
            await organ.start(ctx)
            t0 = time.monotonic()
            try:
                ctx = await organ.process(ctx)
                duration = time.monotonic() - t0
                self._stage_results.append(StageResult(
                    organ_name=organ.name,
                    duration_s=round(duration, 3),
                    state=ctx.state.name,
                    artifact_keys=list(ctx.artifacts.keys()),
                    trace_count=len(ctx.trace),
                ))
            except Exception as exc:
                duration = time.monotonic() - t0
                ctx.state = OrganState.FAILED
                ctx.errors.append(f"{organ.name}: {exc}")
                self._stage_results.append(StageResult(
                    organ_name=organ.name,
                    duration_s=round(duration, 3),
                    state="FAILED",
                    artifact_keys=[],
                    trace_count=len(ctx.trace),
                ))
                break
            finally:
                await organ.shutdown(ctx)

        manifest_dict = ctx.retrieve("manifest_dict", {})
        summary = self._build_summary(ctx)

        return {
            "run_id": ctx.run_id,
            "manifest_dict": manifest_dict,
            "summary": summary,
            "errors": ctx.errors,
            "context": ctx,
        }

    # ---- Factor 11: structured summary ----

    def _build_summary(self, ctx: OrganContext) -> dict[str, Any]:
        total_s = sum(s.duration_s for s in self._stage_results)
        manifest = ctx.retrieve("manifest_dict", {})
        return {
            "run_id": ctx.run_id,
            "total_duration_s": round(total_s, 3),
            "stages": [
                {
                    "organ": s.organ_name,
                    "duration_s": s.duration_s,
                    "state": s.state,
                    "artifacts": s.artifact_keys,
                }
                for s in self._stage_results
            ],
            "promoted": len(manifest.get("promoted", [])),
            "held": len(manifest.get("held", [])),
            "rejected": len(manifest.get("rejected", [])),
        }

    # ---- Factor 12: admin one-off ----

    async def admin(self, command: str, **kwargs: Any) -> dict[str, Any]:
        """Run admin commands (reset, inspect, dry-run, etc.)."""
        if command == "inspect":
            if self._context is None:
                return {"status": "no run yet"}
            return {
                "run_id": self._context.run_id,
                "state": self._context.state.name,
                "artifact_count": len(self._context.artifacts),
                "trace_count": len(self._context.trace),
                "error_count": len(self._context.errors),
            }
        if command == "dry_run":
            result = await self.run(raw_artifact=kwargs.get("raw_artifact", ""))
            return {"dry_run": True, "summary": result["summary"]}
        return {"status": f"unknown admin command: {command}"}

    # ---- Convenience ----

    @property
    def organs(self) -> list[BaseOrgan]:
        return list(self._organs)

    @property
    def organ_names(self) -> list[str]:
        return [o.name for o in self._organs]

    def __repr__(self) -> str:
        return f"<Life organs={self.organ_names}>"
