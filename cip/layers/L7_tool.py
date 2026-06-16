"""L7: Tool evolution layer.

Manages tool selection, parameter tuning, and tool composition
for optimal task execution.
"""

import random
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .base import EvolutionLayer, EvaluationResult, MutationResult, ValidationResult


@dataclass
class Tool:
    name: str
    category: str
    parameters: Dict[str, Any] = field(default_factory=dict)
    effectiveness: float = 0.5
    reliability: float = 0.8
    avg_latency: float = 0.0
    call_count: int = 0
    error_count: int = 0
    tags: List[str] = field(default_factory=list)


TOOL_CATEGORIES = ["file", "search", "code", "web", "data", "communication"]

DEFAULT_TOOLS = {
    "read_file": Tool("read_file", "file", {"encoding": "utf-8"}, tags=["file", "read"]),
    "write_file": Tool("write_file", "file", {"encoding": "utf-8"}, tags=["file", "write"]),
    "grep": Tool("grep", "search", {"case_sensitive": False}, tags=["search", "text"]),
    "bash": Tool("bash", "code", {"timeout": 30}, tags=["exec", "system"]),
    "web_fetch": Tool("web_fetch", "web", {"format": "markdown"}, tags=["http", "fetch"]),
}


class ToolLayer(EvolutionLayer):
    """Layer 7: Evolves tool configurations and compositions."""

    PARAM_MUTATIONS = {
        "timeout": lambda v: max(1, min(120, v + random.randint(-5, 5))),
        "encoding": lambda v: random.choice(["utf-8", "ascii", "latin-1"]),
        "case_sensitive": lambda v: not v,
        "max_results": lambda v: max(1, min(100, v + random.randint(-10, 10))),
        "format": lambda v: random.choice(["markdown", "text", "json", "html"]),
    }

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(layer_id=7, name="Tool", config=config)
        self.tools: Dict[str, Tool] = dict(DEFAULT_TOOLS)
        self._tool_combos: List[List[str]] = []

    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        op = random.choice(["tune_param", "adjust_reliability", "add_tag", "compose"])
        mutated = {k: Tool(**v.__dict__) for k, v in self.tools.items()}

        if op == "tune_param" and mutated:
            key = random.choice(list(mutated.keys()))
            tool = mutated[key]
            param_keys = list(tool.parameters.keys())
            if param_keys:
                param = random.choice(param_keys)
                if param in self.PARAM_MUTATIONS:
                    tool.parameters[param] = self.PARAM_MUTATIONS[param](tool.parameters[param])
            delta = 0.05

        elif op == "adjust_reliability" and mutated:
            key = random.choice(list(mutated.keys()))
            tool = mutated[key]
            tool.reliability = max(0.1, min(1.0, tool.reliability + random.gauss(0, 0.03)))
            delta = 0.04

        elif op == "add_tag" and mutated:
            key = random.choice(list(mutated.keys()))
            tool = mutated[key]
            new_tag = random.choice(TOOL_CATEGORIES)
            if new_tag not in tool.tags:
                tool.tags.append(new_tag)
            delta = 0.02

        else:
            if len(mutated) >= 2:
                keys = random.sample(list(mutated.keys()), 2)
                combo_name = f"{keys[0]}+{keys[1]}"
                combo_tool = Tool(
                    name=combo_name,
                    category="composed",
                    parameters={**mutated[keys[0]].parameters, **mutated[keys[1]].parameters},
                    tags=list(set(mutated[keys[0]].tags + mutated[keys[1]].tags)),
                )
                mutated[combo_name] = combo_tool
                self._tool_combos.append([keys[0], keys[1]])
            delta = 0.08

        self.compute_hash({k: v.__dict__ for k, v in mutated.items()})
        return MutationResult(success=True, payload=mutated, delta=delta, metadata={"op": op})

    def validate(self, candidate: Any) -> ValidationResult:
        errors = []
        if not isinstance(candidate, dict):
            return ValidationResult(valid=False, errors=["Must be dict of Tools"])

        for name, tool in candidate.items():
            if not isinstance(tool, Tool):
                errors.append(f"{name}: must be Tool instance")
                continue
            if tool.reliability < 0 or tool.reliability > 1.0:
                errors.append(f"{name}: reliability out of [0,1]")
            if not tool.category in TOOL_CATEGORIES and tool.category != "composed":
                errors.append(f"{name}: invalid category")

        return ValidationResult(valid=len(errors) == 0, errors=errors, score=1.0 - len(errors) * 0.25)

    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        base_score = self._tool_score(baseline) if isinstance(baseline, dict) else 0.5
        cand_score = self._tool_score(candidate)

        metrics = {
            "tool_score": cand_score,
            "avg_reliability": self._avg_reliability(candidate),
            "category_coverage": self._category_coverage(candidate),
            "composed_count": len(self._tool_combos),
        }
        return EvaluationResult(score=cand_score, metrics=metrics, improved=cand_score > base_score + 0.02)

    def _tool_score(self, tools: Dict[str, Tool]) -> float:
        if not tools:
            return 0.0
        avg_eff = sum(t.effectiveness for t in tools.values()) / len(tools)
        avg_rel = sum(t.reliability for t in tools.values()) / len(tools)
        return avg_eff * 0.5 + avg_rel * 0.3 + min(1.0, len(tools) / 10) * 0.2

    def _avg_reliability(self, tools: Dict[str, Tool]) -> float:
        if not tools:
            return 0
        return sum(t.reliability for t in tools.values()) / len(tools)

    def _category_coverage(self, tools: Dict[str, Tool]) -> float:
        cats = set(t.category for t in tools.values())
        return len(cats) / len(TOOL_CATEGORIES)

    def record_call(self, tool_name: str, success: bool, latency: float = 0.0):
        if tool_name in self.tools:
            tool = self.tools[tool_name]
            tool.call_count += 1
            if not success:
                tool.error_count += 1
            tool.avg_latency = (tool.avg_latency * (tool.call_count - 1) + latency) / tool.call_count
