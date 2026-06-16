"""L2: Skill evolution layer.

Manages the acquisition, refinement, and composition of skills
within the agent's capability repertoire.
"""

import random
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .base import EvolutionLayer, EvaluationResult, MutationResult, ValidationResult


@dataclass
class Skill:
    name: str
    category: str
    proficiency: float = 0.5
    description: str = ""
    dependencies: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    use_count: int = 0
    success_rate: float = 0.0


SKILL_CATEGORIES = ["reasoning", "code", "memory", "tool_use", "communication", "planning"]


class SkillLayer(EvolutionLayer):
    """Layer 2: Evolves agent skill set through refinement and composition."""

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(layer_id=2, name="Skill", config=config)
        self.skills: Dict[str, Skill] = {}
        self._skill_graph: Dict[str, List[str]] = {}
        self._max_skills = self.config.get("max_skills", 50)

    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        op = random.choice(["refine", "compose", "prune", "acquire"])
        mutated = dict(self.skills)

        if op == "refine" and mutated:
            key = random.choice(list(mutated.keys()))
            skill = Skill(**mutated[key].__dict__)
            skill.proficiency = min(1.0, skill.proficiency + random.uniform(0.01, 0.08))
            skill.use_count += 1
            mutated[key] = skill
            delta = 0.05

        elif op == "compose" and len(mutated) >= 2:
            keys = random.sample(list(mutated.keys()), 2)
            s1, s2 = mutated[keys[0]], mutated[keys[1]]
            new_name = f"{s1.name}+{s2.name}"
            composite = Skill(
                name=new_name,
                category=s1.category if s1.category == s2.category else "planning",
                proficiency=(s1.proficiency + s2.proficiency) / 2 * 1.1,
                description=f"Composed from {s1.name} and {s2.name}",
                dependencies=[s1.name, s2.name],
                tags=list(set(s1.tags + s2.tags)),
            )
            if len(mutated) < self._max_skills:
                mutated[new_name] = composite
            delta = 0.1

        elif op == "prune" and mutated:
            worst = min(mutated, key=lambda k: mutated[k].proficiency)
            del mutated[worst]
            self._skill_graph.pop(worst, None)
            delta = 0.02

        else:
            cat = random.choice(SKILL_CATEGORIES)
            new_skill = Skill(
                name=f"skill_{self._iteration}_{cat}",
                category=cat,
                proficiency=random.uniform(0.2, 0.6),
                tags=[cat],
            )
            if len(mutated) < self._max_skills:
                mutated[new_skill.name] = new_skill
            delta = 0.03

        self.compute_hash({k: v.__dict__ for k, v in mutated.items()})
        return MutationResult(
            success=True,
            payload=mutated,
            delta=delta,
            metadata={"operation": op},
        )

    def validate(self, candidate: Any) -> ValidationResult:
        errors = []
        warnings = []
        if not isinstance(candidate, dict):
            return ValidationResult(valid=False, errors=["Candidate must be dict of Skills"])

        for name, skill in candidate.items():
            if not isinstance(skill, Skill):
                errors.append(f"{name} is not a Skill instance")
                continue
            if skill.proficiency < 0 or skill.proficiency > 1.0:
                errors.append(f"{name}: proficiency out of [0,1]")
            if not skill.category in SKILL_CATEGORIES:
                warnings.append(f"{name}: unknown category '{skill.category}'")

        if len(candidate) > self._max_skills:
            warnings.append(f"Skill count {len(candidate)} exceeds soft limit {self._max_skills}")

        return ValidationResult(valid=len(errors) == 0, errors=errors, warnings=warnings, score=1.0 - len(errors) * 0.3)

    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        base_metrics = self._skill_metrics(baseline) if isinstance(baseline, dict) else {}
        cand_metrics = self._skill_metrics(candidate)

        base_score = base_metrics.get("avg_proficiency", 0.0)
        cand_score = cand_metrics["avg_proficiency"]

        diversity_bonus = cand_metrics["category_coverage"] * 0.2
        final_score = cand_score * 0.6 + cand_metrics["cohesion"] * 0.2 + diversity_bonus + 0.1

        metrics = {**cand_metrics, "final_score": final_score}
        return EvaluationResult(
            score=final_score, metrics=metrics, improved=final_score > base_score + 0.02,
        )

    def _skill_metrics(self, skills: Dict[str, Skill]) -> Dict[str, float]:
        if not skills:
            return {"avg_proficiency": 0, "category_coverage": 0, "cohesion": 0, "count": 0}

        profs = [s.proficiency for s in skills.values()]
        categories = set(s.category for s in skills.values())
        avg_prof = sum(profs) / len(profs)
        cat_coverage = len(categories) / len(SKILL_CATEGORIES)
        deps = sum(len(s.dependencies) for s in skills.values())
        cohesion = min(1.0, deps / (len(skills) * 2 + 1))

        return {
            "avg_proficiency": avg_prof,
            "category_coverage": cat_coverage,
            "cohesion": cohesion,
            "count": len(skills),
        }
