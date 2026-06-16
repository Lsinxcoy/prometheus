"""L6: Prompt evolution layer.

Evolves prompt templates, instructions, and system prompts
for improved agent performance and task completion.
"""

import random
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .base import EvolutionLayer, EvaluationResult, MutationResult, ValidationResult


@dataclass
class PromptTemplate:
    name: str
    template: str
    variables: List[str] = field(default_factory=list)
    category: str = "general"
    effectiveness: float = 0.5
    token_count: int = 0
    version: int = 1
    parent_version: Optional[int] = None


PROMPT_CATEGORIES = ["system", "task", "reasoning", "reflection", "error_correction", "planning"]


class PromptLayer(EvolutionLayer):
    """Layer 6: Evolves prompt templates through iterative refinement."""

    MUTATION_STRATEGIES = ["rephrase", "add_constraint", "remove_clutter", "restructure", "specialize"]

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(layer_id=6, name="Prompt", config=config)
        self.templates: Dict[str, PromptTemplate] = {}
        self._effectiveness_log: List[Dict[str, float]] = []

    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        if not self.templates:
            template = PromptTemplate(
                name="base_prompt",
                template="You are a helpful assistant. Complete the task: {{task}}",
                variables=["task"],
                category="general",
                token_count=12,
            )
            self.templates[template.name] = template
            return MutationResult(success=True, payload=dict(self.templates), delta=0.1)

        target_key = random.choice(list(self.templates.keys()))
        tmpl = PromptTemplate(**self.templates[target_key].__dict__)
        strategy = random.choice(self.MUTATION_STRATEGIES)

        if strategy == "rephrase":
            tmpl.template = self._rephrase(tmpl.template)
        elif strategy == "add_constraint":
            constraint = random.choice([
                "\nBe concise and direct.",
                "\nThink step by step.",
                "\nProvide concrete examples.",
                "\nVerify your answer before responding.",
            ])
            tmpl.template += constraint
        elif strategy == "remove_clutter":
            tmpl.template = self._remove_filler(tmpl.template)
        elif strategy == "restructure":
            tmpl.template = self._restructure(tmpl.template)
        elif strategy == "specialize":
            tmpl.category = random.choice(PROMPT_CATEGORIES)
            tmpl.template = f"[{tmpl.category.upper()}]\n{tmpl.template}"

        tmpl.version += 1
        tmpl.parent_version = self.templates[target_key].version
        tmpl.token_count = len(tmpl.template.split())
        tmpl.variables = re.findall(r"\{\{(\w+)\}\}", tmpl.template)

        mutated = dict(self.templates)
        mutated[target_key] = tmpl
        delta = abs(tmpl.effectiveness - self.templates[target_key].effectiveness)

        self.compute_hash({k: v.__dict__ for k, v in mutated.items()})
        return MutationResult(success=True, payload=mutated, delta=delta, metadata={"strategy": strategy})

    def validate(self, candidate: Any) -> ValidationResult:
        errors = []
        if not isinstance(candidate, dict):
            return ValidationResult(valid=False, errors=["Must be dict"])

        for name, tmpl in candidate.items():
            if not isinstance(tmpl, PromptTemplate):
                errors.append(f"{name}: must be PromptTemplate")
                continue
            if len(tmpl.template) < 10:
                errors.append(f"{name}: template too short")
            if tmpl.token_count > 500:
                errors.append(f"{name}: token count exceeds limit")

        return ValidationResult(valid=len(errors) == 0, errors=errors, score=1.0 - len(errors) * 0.3)

    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        base_score = self._prompt_score(baseline) if isinstance(baseline, dict) else 0.5
        cand_score = self._prompt_score(candidate)

        metrics = {
            "effectiveness": cand_score,
            "avg_tokens": self._avg_tokens(candidate),
            "category_diversity": self._category_diversity(candidate),
        }
        return EvaluationResult(score=cand_score, metrics=metrics, improved=cand_score > base_score + 0.02)

    def _prompt_score(self, templates: Dict[str, PromptTemplate]) -> float:
        if not templates:
            return 0.0
        avg_eff = sum(t.effectiveness for t in templates.values()) / len(templates)
        avg_tokens = sum(t.token_count for t in templates.values()) / len(templates)
        token_penalty = max(0, (avg_tokens - 100) / 400) * 0.2
        return avg_eff * 0.7 + 0.3 - token_penalty

    def _rephrase(self, text: str) -> str:
        replacements = {"helpful": "effective", "complete": "accomplish", "task": "objective"}
        for old, new in replacements.items():
            text = text.replace(old, new)
        return text

    def _remove_filler(self, text: str) -> str:
        fillers = ["please", "kindly", "if you can", "if possible"]
        for filler in fillers:
            text = re.sub(rf"\b{filler}\b\s*", "", text, flags=re.IGNORECASE)
        return text.strip()

    def _restructure(self, text: str) -> str:
        parts = text.split("\n")
        if len(parts) > 1:
            parts = [parts[-1]] + parts[:-1]
        return "\n".join(parts)

    def _avg_tokens(self, templates: Dict[str, PromptTemplate]) -> float:
        if not templates:
            return 0
        return sum(t.token_count for t in templates.values()) / len(templates)

    def _category_diversity(self, templates: Dict[str, PromptTemplate]) -> float:
        if not templates:
            return 0
        cats = set(t.category for t in templates.values())
        return len(cats) / len(PROMPT_CATEGORIES)
