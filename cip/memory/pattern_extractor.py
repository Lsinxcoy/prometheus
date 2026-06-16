import time
from enum import Enum
from typing import Any, Optional
from dataclasses import dataclass, field
from collections import defaultdict
import logging

logger = logging.getLogger(__name__)


class PatternType(Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    ANOMALY = "anomaly"


@dataclass
class Pattern:
    pattern_type: PatternType
    name: str
    description: str
    conditions: list[dict]
    confidence: float = 0.0
    occurrences: int = 0
    examples: list[dict] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)


class PatternExtractor:
    """
    Extracts success/failure patterns from operation history.
    Identifies recurring patterns for learning and prediction.
    """
    
    def __init__(self, min_occurrences: int = 3, confidence_threshold: float = 0.6, max_examples: int = 10):
        self.min_occurrences = min_occurrences
        self.confidence_threshold = confidence_threshold
        self.max_examples = max_examples
        self._patterns: dict[str, Pattern] = {}
        self._operation_history: list[dict] = []
        
    def record_operation(self, operation: str, success: bool, duration: float,
                         result: Optional[Any] = None, error: Optional[str] = None,
                         metadata: Optional[dict] = None):
        features = {
            "operation_length": len(operation),
            "has_args": "(" in operation,
            "is_write": any(op in operation.lower() for op in ["insert", "update", "delete", "create"]),
            "duration_ms": duration * 1000,
            "is_slow": duration > 5.0,
            "has_error": error is not None,
            "error_type": self._classify_error(error) if error else None,
            "has_batch": "batch" in operation.lower(),
        }
        self._operation_history.append({"operation": operation, "success": success, "duration": duration,
                                        "result": result, "error": error, "metadata": metadata or {},
                                        "timestamp": time.time(), "features": features})
        if len(self._operation_history) > 10000:
            self._operation_history = self._operation_history[-5000:]
            
    def _classify_error(self, error: str) -> str:
        e = error.lower()
        for keyword in ["timeout", "connection", "permission", "access", "memory", "disk", "space"]:
            if keyword in e:
                return keyword
        return "unknown"
        
    def extract_patterns(self) -> list[Pattern]:
        patterns = []
        patterns.extend(self._extract_by_type(True, PatternType.SUCCESS))
        patterns.extend(self._extract_by_type(False, PatternType.FAILURE))
        patterns.extend(self._extract_anomalies())
        for p in patterns:
            self._patterns[p.name] = p
        return patterns
        
    def _extract_by_type(self, success: bool, ptype: PatternType) -> list[Pattern]:
        records = [r for r in self._operation_history if r["success"] == success]
        if len(records) < self.min_occurrences:
            return []
        groups = defaultdict(list)
        for r in records:
            key = "slow" if r["features"].get("is_slow") else "fast"
            key += "_write" if r["features"].get("is_write") else "_read"
            groups[key].append(r)
        patterns = []
        for key, recs in groups.items():
            if len(recs) >= self.min_occurrences:
                patterns.append(Pattern(ptype, f"{ptype.value}_{key}", f"Pattern: {key}",
                                       self._build_conditions(recs[0]["features"]),
                                       min(1.0, len(recs) / 20), len(recs),
                                       [{"op": r["operation"][:80], "dur": r["duration"]} for r in recs[:self.max_examples]]))
        return patterns
        
    def _extract_anomalies(self) -> list[Pattern]:
        if len(self._operation_history) < 10:
            return []
        durations = [r["duration"] for r in self._operation_history]
        avg = sum(durations) / len(durations)
        std = (sum((d - avg) ** 2 for d in durations) / len(durations)) ** 0.5
        anomalies = [r for r in self._operation_history if abs(r["duration"] - avg) > 2 * std]
        if len(anomalies) >= self.min_occurrences:
            return [Pattern(PatternType.ANOMALY, "anomaly_duration", "Unusual duration operations",
                           [{"duration_outlier": True}], min(0.8, len(anomalies) / len(self._operation_history)),
                           len(anomalies), [{"op": r["operation"][:80], "dur": r["duration"]} for r in anomalies[:self.max_examples]])]
        return []
        
    def _build_conditions(self, features: dict) -> list[dict]:
        conds = []
        if features.get("is_slow"):
            conds.append({"duration": "> 5s"})
        if features.get("is_write"):
            conds.append({"operation_type": "write"})
        return conds
        
    def predict_outcome(self, operation: str) -> dict:
        features = {"is_slow": len(operation) > 100, "is_write": any(op in operation.lower() for op in ["insert", "update", "delete"])}
        best_match, best_score = None, 0.0
        for pattern in self._patterns.values():
            score = sum(1 for c in pattern.conditions if any(features.get(k) == v for k, v in c.items())) / max(len(pattern.conditions), 1)
            if score > best_score:
                best_score, best_match = score, pattern
        if best_match and best_score > self.confidence_threshold:
            return {"predicted_success": best_match.pattern_type == PatternType.SUCCESS,
                    "confidence": best_score * best_match.confidence, "pattern": best_match.name}
        return {"predicted_success": True, "confidence": 0.5, "pattern": None}
        
    def get_patterns(self, ptype: Optional[PatternType] = None) -> list[Pattern]:
        return [p for p in self._patterns.values() if not ptype or p.pattern_type == ptype]
        
    def get_pattern_stats(self) -> dict:
        by_type = defaultdict(int)
        total_occ = 0
        for p in self._patterns.values():
            by_type[p.pattern_type.value] += 1
            total_occ += p.occurrences
        n = len(self._patterns)
        return {"total_patterns": n, "by_type": dict(by_type), "avg_confidence": sum(p.confidence for p in self._patterns.values()) / n if n else 0, "total_occurrences": total_occ}
        
    def clear(self):
        self._patterns.clear()
        self._operation_history.clear()