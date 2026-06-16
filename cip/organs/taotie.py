"""饕餮 (Taotie) — Ingest / DNA extraction organ.

Responsibilities:
  - Consume raw code snapshots, diffs, test results, and logs
  - Extract "DNA" — structured feature vectors that describe the code's fitness
  - Feed extracted DNA into the context for downstream organs (nuwa, darwin, …)
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field

from .base import BaseOrgan, LLMClient, OrganContext, OrganEnv, OrganState, Tool

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class DNAFragment:
    """A single extracted DNA strand from a source artifact."""
    fragment_id: str
    source_hash: str
    category: str  # e.g. "function", "class", "config", "test"
    features: dict[str, float]
    raw_text: str
    extracted_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "fragment_id": self.fragment_id,
            "source_hash": self.source_hash,
            "category": self.category,
            "features": self.features,
            "raw_text": self.raw_text[:500],
            "extracted_at": self.extracted_at,
        }


@dataclass
class Genome:
    """Complete DNA profile extracted from one ingestion cycle."""
    run_id: str
    fragments: list[DNAFragment] = field(default_factory=list)
    fitness_score: float = 0.0
    metadata: dict = field(default_factory=dict)

    def add(self, frag: DNAFragment) -> None:
        self.fragments.append(frag)
        self._recalc_fitness()

    def _recalc_fitness(self) -> None:
        if not self.fragments:
            self.fitness_score = 0.0
            return
        scores = [sum(f.features.values()) / max(len(f.features), 1) for f in self.fragments]
        self.fitness_score = sum(scores) / len(scores)


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

def _tool_parse_diff(raw: str) -> dict:
    """Parse a unified diff string into structured hunks."""
    hunks: list[dict] = []
    current: dict | None = None
    for line in raw.splitlines():
        if line.startswith("@@"):
            if current:
                hunks.append(current)
            current = {"header": line, "additions": [], "deletions": []}
        elif current is not None:
            if line.startswith("+"):
                current["additions"].append(line[1:])
            elif line.startswith("-"):
                current["deletions"].append(line[1:])
    if current:
        hunks.append(current)
    return {"hunks": hunks, "hunk_count": len(hunks)}


def _tool_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _tool_classify_snippet(text: str) -> str:
    """Heuristic classifier for code snippets."""
    text_stripped = text.strip()
    if re.search(r"^\s*(class|struct)\s+\w+", text_stripped, re.MULTILINE):
        return "class"
    if re.search(r"^\s*(def|fn|func|function|async\s+def)\s+\w+", text_stripped, re.MULTILINE):
        return "function"
    if re.search(r"^\s*(import|from|require|#include)", text_stripped, re.MULTILINE):
        return "import"
    if re.search(r"\.(test|spec)\(|describe\(|it\(", text_stripped):
        return "test"
    if re.search(r"^\s*\[.*\]\s*[:=]|^\s*\w+\s*=\s*\{", text_stripped, re.MULTILINE):
        return "config"
    return "misc"


# ---------------------------------------------------------------------------
# Taotie organ
# ---------------------------------------------------------------------------

class Taotie(BaseOrgan):
    """饕餮 — insatiable ingestion.  Consumes raw artifacts and extracts DNA."""

    name = "taotie"
    description = "Ingest raw artifacts and extract DNA feature vectors"

    INGEST_SYSTEM_PROMPT = """\
You are 饕餮 (Taotie), the ingestion organ of the Hermes evolution pipeline.

Your job:
1. Receive raw code, diffs, test results, or logs.
2. Parse and decompose them into atomic fragments.
3. For each fragment extract a structured "DNA" feature vector:
   - complexity: 0.0–1.0  (cyclomatic / structural complexity)
   - novelty:    0.0–1.0  (uniqueness relative to seen fragments)
   - quality:    0.0–1.0  (style, naming, doc coverage)
   - risk:       0.0–1.0  (error-prone patterns, security flags)
4. Return a JSON array of DNA fragments.

Be precise.  Every downstream organ depends on your extraction accuracy.
"""

    def __init__(self, env: OrganEnv | None = None) -> None:
        super().__init__(env)
        self._genome: Genome | None = None

    # ---- BaseOrgan interface ----

    def system_prompt(self) -> str:
        return self.INGEST_SYSTEM_PROMPT

    def tools(self) -> list[Tool]:
        return [
            Tool("parse_diff", "Parse unified diff into structured hunks", _tool_parse_diff,
                 schema={"raw": {"type": "string", "description": "Unified diff text"}}),
            Tool("hash", "SHA-256 short hash of text", _tool_hash,
                 schema={"text": {"type": "string"}}),
            Tool("classify", "Classify a code snippet", _tool_classify_snippet,
                 schema={"text": {"type": "string"}}),
        ]

    async def process(self, ctx: OrganContext) -> OrganContext:
        self.log.info("process started", run_id=ctx.run_id)
        ctx.state = OrganState.RUNNING

        raw_artifact = ctx.retrieve("raw_artifact", "")
        if not raw_artifact:
            raw_artifact = self._fallback_sample()

        self._genome = Genome(run_id=ctx.run_id)

        fragments = self._extract_fragments(raw_artifact, ctx)
        for frag in fragments:
            self._genome.add(frag)

        ctx.store("genome", self._genome)
        ctx.store("genome_dict", {
            "run_id": self._genome.run_id,
            "fitness_score": self._genome.fitness_score,
            "fragment_count": len(self._genome.fragments),
            "fragments": [f.to_dict() for f in self._genome.fragments],
        })
        ctx.record("taotie.complete",
                    fragment_count=len(self._genome.fragments),
                    fitness=self._genome.fitness_score)

        self.log.info(
            f"extracted {len(self._genome.fragments)} fragments, "
            f"fitness={self._genome.fitness_score:.3f}",
            run_id=ctx.run_id,
        )
        return ctx

    # ---- Internal logic ----

    def _extract_fragments(self, raw: str, ctx: OrganContext) -> list[DNAFragment]:
        """Split raw artifact into logical fragments and extract DNA."""
        chunks = self._split_into_chunks(raw)
        fragments: list[DNAFragment] = []
        for i, chunk in enumerate(chunks):
            source_hash = _tool_hash(chunk)
            category = _tool_classify_snippet(chunk)
            features = self._compute_features(chunk, category)
            frag = DNAFragment(
                fragment_id=f"frag-{ctx.run_id}-{i:04d}",
                source_hash=source_hash,
                category=category,
                features=features,
                raw_text=chunk,
            )
            fragments.append(frag)
        return fragments

    @staticmethod
    def _split_into_chunks(text: str, max_lines: int = 60) -> list[str]:
        """Split text on blank-line boundaries, respecting max_lines."""
        blocks: list[str] = []
        current: list[str] = []
        for line in text.splitlines(keepends=True):
            current.append(line)
            if len(current) >= max_lines or line.strip() == "":
                blocks.append("".join(current))
                current = []
        if current:
            blocks.append("".join(current))
        return [b for b in blocks if b.strip()]

    @staticmethod
    def _compute_features(text: str, category: str) -> dict[str, float]:
        """Heuristic feature extraction (offline, no LLM needed)."""
        lines = text.splitlines()
        loc = len(lines)
        nesting = max((len(l) - len(l.lstrip())) for l in lines) if lines else 0
        complexity = min(1.0, loc / 200 + nesting / 40)
        has_docstring = bool(re.search(r'(""".*?"""|\'\'\'.*?\'\'\')', text, re.DOTALL))
        has_types = bool(re.search(r":\s*\w+(\[.*?\])?\s*[=\)]|->\s*\w+", text))
        quality = 0.3 + 0.35 * float(has_docstring) + 0.35 * float(has_types)
        risk_flags = len(re.findall(r"eval\(|exec\(|subprocess|os\.system|__import__", text))
        risk = min(1.0, risk_flags * 0.25)
        novelty = 0.5 + 0.5 * (hash(text) % 1000) / 1000
        return {
            "complexity": round(complexity, 3),
            "quality": round(quality, 3),
            "risk": round(risk, 3),
            "novelty": round(novelty, 3),
        }

    @staticmethod
    def _fallback_sample() -> str:
        return '''\
def fibonacci(n: int) -> int:
    """Return the n-th Fibonacci number."""
    if n < 2:
        return n
    return fibonacci(n - 1) + fibonacci(n - 2)

class Cache:
    """Simple LRU cache."""
    def __init__(self, capacity: int = 128):
        self._cap = capacity
        self._data: dict = {}

    def get(self, key: str):
        return self._data.get(key)

    def put(self, key: str, value):
        if len(self._data) >= self._cap:
            self._data.pop(next(iter(self._data)))
        self._data[key] = value
'''
