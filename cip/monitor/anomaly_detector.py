import time
import math
from enum import Enum
from typing import Any, Optional
from dataclasses import dataclass, field
from collections import deque, defaultdict
import logging

logger = logging.getLogger(__name__)


class AnomalyType(Enum):
    STATISTICAL = "statistical"
    PATTERN = "pattern"
    TEMPORAL = "temporal"
    THRESHOLD = "threshold"


@dataclass
class Anomaly:
    anomaly_type: AnomalyType
    metric_name: str
    value: float
    expected_range: tuple[float, float]
    severity: float
    timestamp: float = field(default_factory=time.time)
    context: dict = field(default_factory=dict)


@dataclass
class Baseline:
    mean: float = 0.0
    std: float = 0.0
    min: float = 0.0
    max: float = 0.0
    count: int = 0
    last_updated: float = field(default_factory=time.time)


class AnomalyDetector:
    """
    Detects anomalies in metric streams using statistical,
    pattern-based, and threshold approaches.
    """
    
    def __init__(self, window_size: int = 100, sensitivity: float = 2.0,
                 min_samples: int = 20, decay_factor: float = 0.95):
        self.window_size = window_size
        self.sensitivity = sensitivity
        self.min_samples = min_samples
        self.decay_factor = decay_factor
        self._metrics: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=window_size))
        self._baselines: dict[str, Baseline] = {}
        self._anomalies: deque[Anomaly] = deque(maxlen=10000)
        self._custom_rules: list[dict] = []
        
    def record_metric(self, name: str, value: float):
        self._metrics[name].append(value)
        self._update_baseline(name, value)
        self._detect_anomalies(name, value)
        
    def _update_baseline(self, name: str, value: float):
        if name not in self._baselines:
            self._baselines[name] = Baseline()
        b = self._baselines[name]
        if b.count == 0:
            b.mean = b.min = b.max = value
        else:
            b.mean = b.mean * self.decay_factor + value * (1 - self.decay_factor)
            b.std = math.sqrt(b.std ** 2 * self.decay_factor + (value - b.mean) ** 2 * (1 - self.decay_factor))
            b.min, b.max = min(b.min, value), max(b.max, value)
        b.count += 1
        b.last_updated = time.time()
        
    def _detect_anomalies(self, name: str, value: float):
        if name not in self._baselines or self._baselines[name].count < self.min_samples:
            return
        b = self._baselines[name]
        z = (value - b.mean) / b.std if b.std > 0 else 0
        if abs(z) > self.sensitivity:
            sev = min(1.0, abs(z) / (self.sensitivity * 2))
            self._anomalies.append(Anomaly(AnomalyType.STATISTICAL, name, value,
                                           (b.mean - self.sensitivity * b.std, b.mean + self.sensitivity * b.std),
                                           sev, context={"z_score": z, "mean": b.mean, "std": b.std}))
        recent = list(self._metrics[name])[-10:]
        if len(recent) >= 10:
            if all(v > recent[0] for v in recent[1:]):
                self._anomalies.append(Anomaly(AnomalyType.PATTERN, name, value, (min(recent), max(recent)), 0.6, context={"pattern": "monotonic_increase"}))
            elif all(v < recent[0] for v in recent[1:]):
                self._anomalies.append(Anomaly(AnomalyType.PATTERN, name, value, (min(recent), max(recent)), 0.6, context={"pattern": "monotonic_decrease"}))
                
    def add_custom_rule(self, name: str, condition: callable, severity: float = 0.7):
        self._custom_rules.append({"name": name, "condition": condition, "severity": severity})
        
    def check_custom_rules(self, name: str, value: float):
        for rule in self._custom_rules:
            try:
                if rule["condition"](name, value):
                    self._anomalies.append(Anomaly(AnomalyType.THRESHOLD, name, value, (0, 0), rule["severity"], context={"rule": rule["name"]}))
            except Exception as e:
                logger.error(f"Custom rule {rule['name']} error: {e}")
                
    def get_baseline(self, name: str) -> Optional[dict]:
        if name not in self._baselines:
            return None
        b = self._baselines[name]
        return {"mean": b.mean, "std": b.std, "min": b.min, "max": b.max, "count": b.count}
        
    def get_recent_anomalies(self, metric_name: Optional[str] = None, limit: int = 100) -> list[dict]:
        anomalies = list(self._anomalies)
        if metric_name:
            anomalies = [a for a in anomalies if a.metric_name == metric_name]
        return [{"type": a.anomaly_type.value, "metric": a.metric_name, "value": a.value,
                 "expected": a.expected_range, "severity": a.severity, "timestamp": a.timestamp,
                 "context": a.context} for a in anomalies[-limit:]]
        
    def get_anomaly_stats(self) -> dict:
        by_type, by_metric = {}, {}
        for a in self._anomalies:
            by_type[a.anomaly_type.value] = by_type.get(a.anomaly_type.value, 0) + 1
            by_metric[a.metric_name] = by_metric.get(a.metric_name, 0) + 1
        return {"total_anomalies": len(self._anomalies), "by_type": by_type, "by_metric": by_metric, "tracked_metrics": len(self._metrics)}
        
    def get_health_score(self) -> float:
        recent = [a for a in self._anomalies if time.time() - a.timestamp < 300]
        if not recent:
            return 1.0
        return max(0.0, 1.0 - sum(a.severity for a in recent) / len(recent))
        
    def reset(self):
        self._metrics.clear()
        self._baselines.clear()
        self._anomalies.clear()
        self._custom_rules.clear()