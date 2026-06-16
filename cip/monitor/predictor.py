import time
from enum import Enum
from typing import Any, Optional
from dataclasses import dataclass, field
from collections import deque, defaultdict
import logging

logger = logging.getLogger(__name__)


class PredictionType(Enum):
    FAILURE = "failure"
    PERFORMANCE = "performance"
    RESOURCE = "resource"
    CAPACITY = "capacity"


class ConfidenceLevel(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass
class Prediction:
    prediction_type: PredictionType
    description: str
    confidence: ConfidenceLevel
    probability: float
    timeframe: str
    timestamp: float = field(default_factory=time.time)
    factors: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)


class ProblemPredictor:
    """
    Predicts potential problems before they occur based on
    metric trends and historical patterns.
    """
    
    def __init__(self, prediction_horizon: float = 3600.0, min_data_points: int = 30, trend_window: int = 20):
        self.prediction_horizon = prediction_horizon
        self.min_data_points = min_data_points
        self.trend_window = trend_window
        self._metrics: dict[str, deque[dict]] = defaultdict(lambda: deque(maxlen=1000))
        self._predictions: deque[Prediction] = deque(maxlen=500)
        self._rules = [
            {"name": "memory", "type": PredictionType.RESOURCE, "check": self._check_memory},
            {"name": "error_rate", "type": PredictionType.FAILURE, "check": self._check_error_rate},
            {"name": "performance", "type": PredictionType.PERFORMANCE, "check": self._check_performance},
            {"name": "capacity", "type": PredictionType.CAPACITY, "check": self._check_capacity},
        ]
        
    def record_metric(self, name: str, value: float, metadata: Optional[dict] = None):
        self._metrics[name].append({"value": value, "timestamp": time.time(), "metadata": metadata or {}})
        
    def predict(self) -> list[Prediction]:
        results = []
        for rule in self._rules:
            try:
                pred = rule["check"]()
                if pred:
                    results.append(pred)
                    self._predictions.append(pred)
            except Exception as e:
                logger.error(f"Prediction rule {rule['name']} failed: {e}")
        return results
        
    def _get_recent(self, name: str) -> Optional[list[float]]:
        if name not in self._metrics or len(self._metrics[name]) < self.min_data_points:
            return None
        recent = [m["value"] for m in list(self._metrics[name])[-self.trend_window:]]
        return recent if len(recent) >= 5 else None
        
    def _check_memory(self) -> Optional[Prediction]:
        recent = self._get_recent("memory_usage")
        if not recent:
            return None
        trend = self._calc_trend(recent)
        if trend > 0.1:
            predicted = recent[-1] + trend * self.trend_window
            if predicted > 90:
                return Prediction(PredictionType.RESOURCE, f"Memory predicted to reach {predicted:.1f}%",
                                 ConfidenceLevel.HIGH if trend > 0.2 else ConfidenceLevel.MEDIUM,
                                 min(0.95, 0.5 + trend), "1 hour",
                                 ["Increasing memory trend", f"Current: {recent[-1]:.1f}%"],
                                 ["Check for memory leaks", "Review recent code changes", "Scale up resources"])
        return None
        
    def _check_error_rate(self) -> Optional[Prediction]:
        recent = self._get_recent("error_rate")
        if not recent:
            return None
        trend = self._calc_trend(recent)
        current = recent[-1]
        if trend > 0.05 or current > 0.1:
            predicted = current + trend * self.trend_window
            return Prediction(PredictionType.FAILURE, f"Error rate predicted to reach {predicted:.2%}",
                             ConfidenceLevel.HIGH if current > 0.2 else ConfidenceLevel.MEDIUM,
                             min(0.9, 0.4 + trend + current), "30 minutes",
                             [f"Current: {current:.2%}", f"Trend: {'increasing' if trend > 0 else 'stable'}"],
                             ["Investigate recent errors", "Check service dependencies", "Review deployments"])
        return None
        
    def _check_performance(self) -> Optional[Prediction]:
        recent = self._get_recent("response_time")
        if not recent:
            return None
        trend = self._calc_trend(recent)
        current = recent[-1]
        if trend > 0.1 or current > 1000:
            predicted = current + trend * self.trend_window
            return Prediction(PredictionType.PERFORMANCE, f"Response time predicted to reach {predicted:.0f}ms",
                             ConfidenceLevel.HIGH if current > 2000 else ConfidenceLevel.MEDIUM,
                             min(0.85, 0.3 + trend * 0.5 + current / 5000), "1 hour",
                             [f"Current: {current:.0f}ms", f"Trend: {'degrading' if trend > 0 else 'stable'}"],
                             ["Profile slow operations", "Check DB query performance", "Review caching"])
        return None
        
    def _check_capacity(self) -> Optional[Prediction]:
        recent = self._get_recent("disk_usage")
        if not recent:
            return None
        trend = self._calc_trend(recent)
        current = recent[-1]
        if (trend > 0.05 or current > 80) and current + trend * self.trend_window > 95:
            return Prediction(PredictionType.CAPACITY, f"Disk usage predicted to reach {current + trend * self.trend_window:.1f}%",
                             ConfidenceLevel.HIGH, min(0.95, 0.6 + trend * 2), "7 days",
                             [f"Current: {current:.1f}%", f"Growth: {trend:.3f}%/interval"],
                             ["Clean up old logs", "Archive historical data", "Plan storage expansion"])
        return None
        
    def _calc_trend(self, values: list[float]) -> float:
        n = len(values)
        if n < 2:
            return 0.0
        x_mean = (n - 1) / 2
        y_mean = sum(values) / n
        num = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
        den = sum((i - x_mean) ** 2 for i in range(n))
        return num / den if den > 0 else 0.0
        
    def get_predictions(self, ptype: Optional[PredictionType] = None, limit: int = 50) -> list[dict]:
        preds = list(self._predictions)
        if ptype:
            preds = [p for p in preds if p.prediction_type == ptype]
        return [{"type": p.prediction_type.value, "description": p.description,
                 "confidence": p.confidence.value, "probability": p.probability,
                 "timeframe": p.timeframe, "factors": p.factors,
                 "recommendations": p.recommendations, "timestamp": p.timestamp} for p in preds[-limit:]]
        
    def get_prediction_stats(self) -> dict:
        by_type, by_conf = {}, {}
        for p in self._predictions:
            by_type[p.prediction_type.value] = by_type.get(p.prediction_type.value, 0) + 1
            by_conf[p.confidence.value] = by_conf.get(p.confidence.value, 0) + 1
        n = len(self._predictions)
        return {"total": n, "by_type": by_type, "by_confidence": by_conf,
                "avg_probability": sum(p.probability for p in self._predictions) / n if n else 0}
        
    def get_risk_score(self) -> float:
        recent = [p for p in self._predictions if time.time() - p.timestamp < 3600]
        if not recent:
            return 0.0
        conf_vals = {"low": 1.0, "medium": 2.0, "high": 3.0}
        weighted = sum(p.probability * conf_vals.get(p.confidence.value, 1.0) for p in recent)
        return min(1.0, weighted / (len(recent) * 3.0))
        
    def clear(self):
        self._metrics.clear()
        self._predictions.clear()