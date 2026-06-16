"""L9: Knowledge evolution layer.

Manages knowledge representation, ontological evolution,
and domain-specific expertise accumulation.
"""

import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from .base import EvolutionLayer, EvaluationResult, MutationResult, ValidationResult


@dataclass
class KnowledgeNode:
    name: str
    domain: str
    confidence: float = 0.5
    facts: List[str] = field(default_factory=list)
    relations: Dict[str, List[str]] = field(default_factory=dict)
    sources: List[str] = field(default_factory=list)
    last_validated: float = 0.0
    version: int = 1


DOMAINS = ["computer_science", "mathematics", "language", "reasoning", "world", "meta"]


class KnowledgeLayer(EvolutionLayer):
    """Layer 9: Evolves knowledge base structure and content."""

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(layer_id=9, name="Knowledge", config=config)
        self.knowledge: Dict[str, KnowledgeNode] = {}
        self._ontology: Dict[str, Set[str]] = {d: set() for d in DOMAINS}
        self._validation_count: int = 0

    def mutate(self, state: Dict[str, Any]) -> MutationResult:
        op = random.choice(["add_fact", "refine", "link", "prune", "validate"])
        mutated = {k: KnowledgeNode(**v.__dict__) for k, v in self.knowledge.items()}

        if op == "add_fact":
            domain = random.choice(DOMAINS)
            node = KnowledgeNode(
                name=f"knowledge_{self._iteration}_{domain}",
                domain=domain,
                confidence=random.uniform(0.3, 0.7),
                facts=[state.get("new_fact", f"fact_{random.randint(0, 999)}")],
            )
            mutated[node.name] = node
            self._ontology[domain].add(node.name)
            delta = 0.1

        elif op == "refine" and mutated:
            key = random.choice(list(mutated.keys()))
            node = mutated[key]
            node.confidence = min(1.0, node.confidence + random.uniform(0.01, 0.05))
            node.facts.append(f"refined_fact_{self._iteration}")
            node.version += 1
            delta = 0.06

        elif op == "link" and len(mutated) >= 2:
            keys = random.sample(list(mutated.keys()), 2)
            src, tgt = mutated[keys[0]], mutated[keys[1]]
            relation = random.choice(["depends_on", "related_to", "contradicts", "supports"])
            src.relations.setdefault(relation, []).append(tgt.name)
            tgt.relations.setdefault(f"inverse_{relation}", []).append(src.name)
            delta = 0.05

        elif op == "prune" and mutated:
            weakest = min(mutated, key=lambda k: mutated[k].confidence)
            if mutated[weakest].confidence < 0.2:
                domain = mutated[weakest].domain
                self._ontology[domain].discard(weakest)
                del mutated[weakest]
            delta = 0.03

        else:
            if mutated:
                key = random.choice(list(mutated.keys()))
                mutated[key].last_validated = random.uniform(0, 1.0)
                self._validation_count += 1
            delta = 0.02

        self.compute_hash({k: v.__dict__ for k, v in mutated.items()})
        return MutationResult(success=True, payload=mutated, delta=delta, metadata={"op": op})

    def validate(self, candidate: Any) -> ValidationResult:
        errors = []
        if not isinstance(candidate, dict):
            return ValidationResult(valid=False, errors=["Must be dict"])

        for key, node in candidate.items():
            if not isinstance(node, KnowledgeNode):
                errors.append(f"{key}: must be KnowledgeNode")
                continue
            if node.confidence < 0 or node.confidence > 1.0:
                errors.append(f"{key}: confidence out of [0,1]")
            if node.domain not in DOMAINS:
                errors.append(f"{key}: invalid domain '{node.domain}'")

        return ValidationResult(valid=len(errors) == 0, errors=errors, score=1.0 - len(errors) * 0.3)

    def evaluate(self, candidate: Any, baseline: Any) -> EvaluationResult:
        base_score = self._knowledge_score(baseline) if isinstance(baseline, dict) else 0.5
        cand_score = self._knowledge_score(candidate)

        metrics = {
            "knowledge_score": cand_score,
            "avg_confidence": self._avg_confidence(candidate),
            "domain_coverage": self._domain_coverage(candidate),
            "relation_density": self._relation_density(candidate),
        }
        return EvaluationResult(score=cand_score, metrics=metrics, improved=cand_score > base_score + 0.02)

    def _knowledge_score(self, knowledge: Dict[str, KnowledgeNode]) -> float:
        if not knowledge:
            return 0.0
        avg_conf = sum(n.confidence for n in knowledge.values()) / len(knowledge)
        domain_cov = self._domain_coverage(knowledge)
        rel_density = self._relation_density(knowledge)
        return avg_conf * 0.4 + domain_cov * 0.3 + rel_density * 0.3

    def _avg_confidence(self, knowledge: Dict[str, KnowledgeNode]) -> float:
        if not knowledge:
            return 0
        return sum(n.confidence for n in knowledge.values()) / len(knowledge)

    def _domain_coverage(self, knowledge: Dict[str, KnowledgeNode]) -> float:
        if not knowledge:
            return 0
        domains = set(n.domain for n in knowledge.values())
        return len(domains) / len(DOMAINS)

    def _relation_density(self, knowledge: Dict[str, KnowledgeNode]) -> float:
        if not knowledge:
            return 0
        total_rels = sum(sum(len(v) for v in n.relations.values()) for n in knowledge.values())
        max_rels = len(knowledge) * 3
        return min(1.0, total_rels / max(max_rels, 1))

    def query_domain(self, domain: str) -> List[KnowledgeNode]:
        return [n for n in self.knowledge.values() if n.domain == domain]

    def get_confident_facts(self, min_confidence: float = 0.7) -> List[str]:
        facts = []
        for node in self.knowledge.values():
            if node.confidence >= min_confidence:
                facts.extend(node.facts)
        return facts
