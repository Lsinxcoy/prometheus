"""Base Organ class — 12-factor compliant LLM-driven agent foundation.

12 Factors for Organ agents:
 1. One codebase, one organ class
 2. Dependencies declared via OrganRegistry
 3. Config stored in OrganContext.env
 4. Backing services (LLM, tools) treated as attached resources
 5. Strict separation: build (compile prompt) → release (snapshot) → run (execute)
 6. Stateless: all state lives in OrganContext, not the organ instance
 7. Port binding: each organ exposes an async process() entry point
 8. Concurrency via asyncio task model
 9. Fast startup, graceful shutdown
 10. Dev/prod parity through config parity
 11. Logs treated as structured event streams
 12. Admin tasks run as one-off lifecycle hooks
"""

from __future__ import annotations

import asyncio
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, AsyncIterator, Callable

# ---------------------------------------------------------------------------
# Factor 3 — Config via dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OrganEnv:
    """Immutable environment configuration injected at startup."""
    llm_model: str = "hermes-4"
    llm_temperature: float = 0.7
    llm_max_tokens: int = 4096
    api_endpoint: str = "http://localhost:8000/v1"
    log_level: str = "INFO"
    max_retries: int = 3
    timeout_seconds: float = 120.0
    sandbox_enabled: bool = True
    promotion_threshold: float = 0.85
    extra: dict[str, Any] = field(default_factory=dict)

    def resolve(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, self.extra.get(key, default))


# ---------------------------------------------------------------------------
# Factor 6 — Organ state (stateless organ, stateful context)
# ---------------------------------------------------------------------------

class OrganState(Enum):
    IDLE = auto()
    RUNNING = auto()
    WAITING = auto()
    FAILED = auto()
    STOPPED = auto()


@dataclass
class OrganContext:
    """Mutable context passed through the pipeline.  Organ is stateless; context is not."""
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    env: OrganEnv = field(default_factory=OrganEnv)
    state: OrganState = OrganState.IDLE
    history: list[dict[str, Any]] = field(default_factory=list)
    artifacts: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    metrics: dict[str, float] = field(default_factory=dict)
    trace: list[dict[str, Any]] = field(default_factory=list)

    def record(self, event: str, **payload: Any) -> None:
        entry = {"ts": time.time(), "event": event, **payload}
        self.trace.append(entry)

    def store(self, key: str, value: Any) -> None:
        self.artifacts[key] = value

    def retrieve(self, key: str, default: Any = None) -> Any:
        return self.artifacts.get(key, default)


# ---------------------------------------------------------------------------
# Factor 11 — Structured logger
# ---------------------------------------------------------------------------

class OrganLogger:
    """Minimal structured logger emitting dicts for downstream aggregation."""

    def __init__(self, organ_name: str, level: str = "INFO") -> None:
        self.organ = organ_name
        self.level = getattr(__import__("logging"), level, 20)
        self._log = __import__("logging").getLogger(f"hermes.organs.{organ_name}")

    def _emit(self, lvl: int, msg: str, **kw: Any) -> None:
        extra = {"organ": self.organ, **kw}
        self._log.log(lvl, msg, extra=extra)

    def info(self, msg: str, **kw: Any) -> None:
        self._emit(20, msg, **kw)

    def warn(self, msg: str, **kw: Any) -> None:
        self._emit(30, msg, **kw)

    def error(self, msg: str, **kw: Any) -> None:
        self._emit(40, msg, **kw)

    def debug(self, msg: str, **kw: Any) -> None:
        self._emit(10, msg, **kw)


# ---------------------------------------------------------------------------
# Tool abstraction (Factor 4 — backing services)
# ---------------------------------------------------------------------------

class Tool:
    """Named, callable tool an organ can invoke."""

    def __init__(
        self,
        name: str,
        description: str,
        func: Callable[..., Any],
        *,
        schema: dict[str, Any] | None = None,
    ) -> None:
        self.name = name
        self.description = description
        self.func = func
        self.schema = schema or {}

    async def execute(self, **kwargs: Any) -> Any:
        if asyncio.iscoroutinefunction(self.func):
            return await self.func(**kwargs)
        return self.func(**kwargs)

    def to_schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.schema,
        }


# ---------------------------------------------------------------------------
# LLM client stub (Factor 4 — backing service)
# ---------------------------------------------------------------------------

class LLMClient:
    """Thin async wrapper around the LLM API endpoint."""

    def __init__(self, env: OrganEnv) -> None:
        self.model = env.llm_model
        self.temperature = env.llm_temperature
        self.max_tokens = env.llm_max_tokens
        self.endpoint = env.api_endpoint

    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        tools: list[dict[str, Any]] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        """Call the LLM and return the raw response dict.

        In production this POSTs to ``self.endpoint``.  The stub below
        yields a deterministic placeholder so that the organ pipeline
        can be tested without a live model.
        """
        import json
        prompt_preview = json.dumps(messages[-1], ensure_ascii=False)[:200]
        return {
            "id": f"resp-{uuid.uuid4().hex[:8]}",
            "model": self.model,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": f"[LLM stub] echo for: {prompt_preview}",
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            },
            "tools_called": tools or [],
        }


# ---------------------------------------------------------------------------
# Base Organ (Factors 1, 5, 6, 7, 8, 9, 10)
# ---------------------------------------------------------------------------

class BaseOrgan(ABC):
    """Abstract base for every organ in the evolution pipeline.

    Subclasses MUST implement:
        name          – human-readable organ name
        description   – one-line purpose
        system_prompt – LLM system prompt
        tools()       – return list[Tool]
        process(ctx)  – main async logic
    """

    name: str = "base"
    description: str = "Base organ"

    def __init__(self, env: OrganEnv | None = None) -> None:
        self.env = env or OrganEnv()
        self.log = OrganLogger(self.name, self.env.log_level)
        self._llm: LLMClient | None = None

    # ---- Factor 5: build / release / run lifecycle ----

    def build(self) -> None:
        """Compile prompts, validate config, wire tools.  Called once."""
        self.log.info("build", phase="build")
        self._llm = LLMClient(self.env)

    async def start(self, ctx: OrganContext) -> None:
        """Factor 9 — fast startup."""
        ctx.state = OrganState.RUNNING
        ctx.record("organ.start", organ=self.name)
        self.log.info("started", run_id=ctx.run_id)

    async def shutdown(self, ctx: OrganContext) -> None:
        """Factor 9 — graceful shutdown."""
        ctx.state = OrganState.STOPPED
        ctx.record("organ.stop", organ=self.name)
        self.log.info("stopped", run_id=ctx.run_id)

    # ---- Factor 7: port binding (async entry point) ----

    @abstractmethod
    async def process(self, ctx: OrganContext) -> OrganContext:
        """Main async execution.  Must return the (possibly mutated) context."""
        ...

    # ---- Factor 4: backing service access ----

    @property
    def llm(self) -> LLMClient:
        if self._llm is None:
            self.build()
        assert self._llm is not None
        return self._llm

    @abstractmethod
    def tools(self) -> list[Tool]:
        """Return the tools this organ exposes to the LLM."""
        ...

    # ---- Factor 12: admin one-off hook ----

    async def admin(self, ctx: OrganContext, command: str, **kwargs: Any) -> Any:
        """Run an admin / management one-off task (e.g. reset, inspect)."""
        self.log.info(f"admin command: {command}", run_id=ctx.run_id)
        return {"command": command, "status": "ok"}

    # ---- Helpers ----

    @abstractmethod
    def system_prompt(self) -> str:
        """Return the system prompt for this organ's LLM calls."""
        ...

    def _build_messages(self, user_content: str, ctx: OrganContext) -> list[dict[str, str]]:
        return [
            {"role": "system", "content": self.system_prompt()},
            {"role": "user", "content": user_content},
        ]

    async def _llm_call(
        self, user_content: str, ctx: OrganContext, *, extra_tools: list[Tool] | None = None
    ) -> dict[str, Any]:
        tools = [t.to_schema() for t in (extra_tools or []) + self.tools()]
        messages = self._build_messages(user_content, ctx)
        t0 = time.monotonic()
        resp = await self.llm.generate(messages, tools=tools)
        elapsed = time.monotonic() - t0
        ctx.record("llm.call", organ=self.name, elapsed=elapsed, tokens=resp.get("usage", {}))
        return resp

    async def _retry_llm(
        self, user_content: str, ctx: OrganContext, *, retries: int | None = None
    ) -> dict[str, Any]:
        attempts = retries or self.env.max_retries
        last_exc: Exception | None = None
        for i in range(attempts):
            try:
                return await self._llm_call(user_content, ctx)
            except Exception as exc:
                last_exc = exc
                self.log.warn(f"llm attempt {i+1}/{attempts} failed: {exc}")
                await asyncio.sleep(min(2 ** i, 10))
        raise RuntimeError(f"LLM call failed after {attempts} attempts") from last_exc

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name!r}>"
