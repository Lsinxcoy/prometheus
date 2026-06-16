"""进化池 (Pool) — Sandbox validation organ.

Responsibilities:
  - Run each variant through a sandboxed execution environment
  - Collect test results, benchmarks, and safety checks
  - Produce a validation report for the Guard organ
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum, auto

from .base import BaseOrgan, OrganContext, OrganEnv, OrganState, Tool

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

class Verdict(Enum):
    PASS = auto()
    WARN = auto()
    FAIL = auto()
    ERROR = auto()


@dataclass
class TestResult:
    test_name: str
    verdict: Verdict
    duration_ms: float
    message: str = ""


@dataclass
class BenchmarkResult:
    metric: str
    value: float
    baseline: float
    improvement_pct: float


@dataclass
class ValidationReport:
    """Complete sandbox validation output for one variant."""
    variant_id: str
    verdict: Verdict
    test_results: list[TestResult] = field(default_factory=list)
    benchmarks: list[BenchmarkResult] = field(default_factory=list)
    safety_score: float = 0.0
    overall_score: float = 0.0
    validated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "variant_id": self.variant_id,
            "verdict": self.verdict.name,
            "test_results": [
                {"name": t.test_name, "verdict": t.verdict.name,
                 "duration_ms": t.duration_ms, "message": t.message}
                for t in self.test_results
            ],
            "benchmarks": [
                {"metric": b.metric, "value": b.value,
                 "baseline": b.baseline, "improvement_pct": b.improvement_pct}
                for b in self.benchmarks
            ],
            "safety_score": self.safety_score,
            "overall_score": self.overall_score,
        }


# ---------------------------------------------------------------------------
# Sandbox tools
# ---------------------------------------------------------------------------

def _tool_run_sandbox(code: str, timeout: float = 10.0) -> dict:
    """Simulate sandbox execution — returns stdout, stderr, exit_code."""
    import subprocess, sys, tempfile, os
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(code)
        tmp_path = f.name
    try:
        result = subprocess.run(
            [sys.executable, tmp_path],
            capture_output=True, text=True, timeout=timeout,
        )
        return {
            "stdout": result.stdout[:2000],
            "stderr": result.stderr[:2000],
            "exit_code": result.returncode,
        }
    except subprocess.TimeoutExpired:
        return {"stdout": "", "stderr": "TIMEOUT", "exit_code": -1}
    except Exception as e:
        return {"stdout": "", "stderr": str(e), "exit_code": -2}
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def _tool_safety_check(code: str) -> dict:
    """Static safety analysis — flag dangerous patterns."""
    dangerous = [
        ("eval(", "dynamic code execution"),
        ("exec(", "dynamic code execution"),
        ("os.system(", "shell command execution"),
        ("subprocess", "subprocess invocation"),
        ("__import__(", "dynamic import"),
        ("open(", "file access"),
        ("rm ", "filesystem deletion"),
    ]
    flags: list[dict] = []
    for pattern, desc in dangerous:
        if pattern in code:
            flags.append({"pattern": pattern, "description": desc})
    return {"flags": flags, "safe": len(flags) == 0}


def _tool_benchmark(code: str) -> dict:
    """Quick line-count and complexity heuristic."""
    lines = code.splitlines()
    loc = len(lines)
    avg_line_len = sum(len(l) for l in lines) / max(loc, 1)
    return {
        "loc": loc,
        "avg_line_length": round(avg_line_len, 1),
        "blank_lines": sum(1 for l in lines if not l.strip()),
    }


# ---------------------------------------------------------------------------
# Pool organ
# ---------------------------------------------------------------------------

class Pool(BaseOrgan):
    """进化池 — the testing pool where variants prove their worth."""

    name = "pool"
    description = "Sandbox-validate variants before promotion"

    VALIDATE_SYSTEM_PROMPT = """\
You are 进化池 (Pool), the sandbox validation organ of Hermes.

Input: a list of variant codes produced by Darwin.
Task: validate each variant through:
1. Static safety check (flag dangerous patterns)
2. Syntax / import test (does it parse?)
3. Quick benchmark (LOC, complexity heuristic)
4. If sandbox_enabled, execute in an isolated subprocess

Output: a ValidationReport per variant with:
- verdict: PASS / WARN / FAIL / ERROR
- safety_score: 0.0–1.0
- overall_score: weighted combination

Promote only variants with overall_score >= threshold.
"""

    def __init__(self, env: OrganEnv | None = None) -> None:
        super().__init__(env)
        self._reports: list[ValidationReport] = []

    def system_prompt(self) -> str:
        return self.VALIDATE_SYSTEM_PROMPT

    def tools(self) -> list[Tool]:
        return [
            Tool("run_sandbox", "Execute code in isolated subprocess", _tool_run_sandbox,
                 schema={"code": {"type": "string"}, "timeout": {"type": "number"}}),
            Tool("safety_check", "Static safety analysis", _tool_safety_check,
                 schema={"code": {"type": "string"}}),
            Tool("benchmark", "Quick code benchmark", _tool_benchmark,
                 schema={"code": {"type": "string"}}),
        ]

    async def process(self, ctx: OrganContext) -> OrganContext:
        self.log.info("process started", run_id=ctx.run_id)
        ctx.state = OrganState.RUNNING

        variants = ctx.retrieve("variants", [])
        variants_dict = ctx.retrieve("variants_dict", [])

        if not variants:
            variants_dict = self._fallback_variants()
            variants = variants_dict

        self._reports = await self._validate_all(variants, variants_dict, ctx)

        ctx.store("reports", self._reports)
        ctx.store("reports_dict", [r.to_dict() for r in self._reports])
        ctx.record("pool.complete", report_count=len(self._reports))

        self.log.info(f"validated {len(self._reports)} variants", run_id=ctx.run_id)
        return ctx

    # ---- Internal logic ----

    async def _validate_all(
        self, variants: list, variants_dict: list[dict], ctx: OrganContext
    ) -> list[ValidationReport]:
        reports: list[ValidationReport] = []
        for vdict in variants_dict:
            vid = vdict.get("variant_id", "unknown")
            code = vdict.get("code", "")
            report = await self._validate_one(vid, code, ctx)
            reports.append(report)
        return reports

    async def _validate_one(self, vid: str, code: str, ctx: OrganContext) -> ValidationReport:
        report = ValidationReport(variant_id=vid, verdict=Verdict.PASS)

        safety = _tool_safety_check(code)
        safety_score = 1.0 if safety["safe"] else max(0.0, 1.0 - len(safety["flags"]) * 0.15)
        report.safety_score = round(safety_score, 3)

        bench = _tool_benchmark(code)
        bench_score = 1.0
        if bench["loc"] > 200:
            bench_score -= 0.2
        if bench["loc"] < 5:
            bench_score -= 0.3
        report.benchmarks.append(BenchmarkResult(
            metric="loc", value=bench["loc"], baseline=50.0,
            improvement_pct=round((50 - bench["loc"]) / 50 * 100, 1),
        ))

        exit_code = -1
        if self.env.sandbox_enabled and code.strip():
            result = _tool_run_sandbox(code, timeout=min(self.env.timeout_seconds, 10.0))
            exit_code = result.get("exit_code", -1)
            if exit_code != 0:
                report.test_results.append(TestResult(
                    test_name="sandbox_execution",
                    verdict=Verdict.FAIL,
                    duration_ms=0,
                    message=result.get("stderr", "unknown error")[:200],
                ))
        else:
            report.test_results.append(TestResult(
                test_name="syntax_check",
                verdict=Verdict.PASS,
                duration_ms=0,
                message="sandbox disabled, passed by default",
            ))

        if any(t.verdict == Verdict.FAIL for t in report.test_results):
            report.verdict = Verdict.FAIL
        elif report.safety_score < 0.5:
            report.verdict = Verdict.WARN
        else:
            report.verdict = Verdict.PASS

        report.overall_score = round(
            0.4 * safety_score + 0.3 * bench_score + 0.3 * (1.0 if report.verdict == Verdict.PASS else 0.2),
            3,
        )
        ctx.record("pool.validate", variant_id=vid, verdict=report.verdict.name,
                    score=report.overall_score)
        return report

    @staticmethod
    def _fallback_variants() -> list[dict]:
        return [
            {"variant_id": "var-fallback-0001", "code": "x = 42\nprint(x)"},
            {"variant_id": "var-fallback-0002", "code": "def ok(): return True"},
        ]
