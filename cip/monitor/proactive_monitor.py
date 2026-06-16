import time
from enum import Enum
from typing import Any, Optional, Callable
from dataclasses import dataclass, field
from collections import deque, defaultdict
import logging

logger = logging.getLogger(__name__)


class AlertLevel(Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"
    EMERGENCY = "emergency"


class MetricType(Enum):
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    RATE = "rate"


@dataclass
class Metric:
    name: str
    metric_type: MetricType
    value: float
    timestamp: float = field(default_factory=time.time)
    labels: dict = field(default_factory=dict)


@dataclass
class Alert:
    level: AlertLevel
    message: str
    metric_name: str
    value: float
    threshold: float
    timestamp: float = field(default_factory=time.time)
    metadata: dict = field(default_factory=dict)


@dataclass
class Threshold:
    warning: float = 0.8
    critical: float = 0.95
    emergency: float = 1.0


class ProactiveMonitor:
    """
    Proactive monitoring system with metrics collection,
    alerting, and threshold management.
    """
    
    def __init__(self, metrics_retention: int = 10000, alert_retention: int = 1000,
                 check_interval: float = 1.0):
        self.metrics_retention = metrics_retention
        self.alert_retention = alert_retention
        self.check_interval = check_interval
        self._metrics: dict[str, deque[Metric]] = defaultdict(lambda: deque(maxlen=metrics_retention))
        self._alerts: deque[Alert] = deque(maxlen=alert_retention)
        self._thresholds: dict[str, Threshold] = {}
        self._callbacks: dict[AlertLevel, list[Callable]] = defaultdict(list)
        self._last_check_time = time.time()
        self._running = False
        
    def register_threshold(self, metric_name: str, warning: float = 0.8,
                           critical: float = 0.95, emergency: float = 1.0):
        self._thresholds[metric_name] = Threshold(warning, critical, emergency)
        
    def register_callback(self, level: AlertLevel, callback: Callable[[Alert], None]):
        self._callbacks[level].append(callback)
        
    def record_metric(self, name: str, value: float, metric_type: MetricType = MetricType.GAUGE,
                      labels: Optional[dict] = None):
        self._metrics[name].append(Metric(name, metric_type, value, labels=labels or {}))
        if name in self._thresholds:
            self._check_thresholds(name, value)
            
    def _check_thresholds(self, name: str, value: float):
        t = self._thresholds[name]
        if value >= t.emergency * t.warning:
            self._create_alert(AlertLevel.EMERGENCY, f"Emergency: {name} = {value}", name, value, t.emergency)
        elif value >= t.critical:
            self._create_alert(AlertLevel.CRITICAL, f"Critical: {name} = {value}", name, value, t.critical)
        elif value >= t.warning:
            self._create_alert(AlertLevel.WARNING, f"Warning: {name} = {value}", name, value, t.warning)
            
    def _create_alert(self, level: AlertLevel, message: str, metric_name: str, value: float, threshold: float):
        alert = Alert(level, message, metric_name, value, threshold)
        self._alerts.append(alert)
        for cb in self._callbacks.get(level, []):
            try:
                cb(alert)
            except Exception as e:
                logger.error(f"Alert callback error: {e}")
        logger.warning(f"Alert [{level.value}]: {message}")
        
    def get_metric_value(self, name: str, window: float = 60.0) -> Optional[float]:
        if name not in self._metrics:
            return None
        now = time.time()
        recent = [m for m in self._metrics[name] if now - m.timestamp < window]
        return sum(m.value for m in recent) / len(recent) if recent else None
        
    def get_metric_history(self, name: str, limit: int = 100) -> list[dict]:
        if name not in self._metrics:
            return []
        return [{"value": m.value, "timestamp": m.timestamp, "labels": m.labels}
                for m in list(self._metrics[name])[-limit:]]
        
    def get_alerts(self, level: Optional[AlertLevel] = None, limit: int = 100) -> list[Alert]:
        alerts = list(self._alerts)
        if level:
            alerts = [a for a in alerts if a.level == level]
        return alerts[-limit:]
        
    def get_metric_stats(self) -> dict:
        stats = {}
        for name, metrics in self._metrics.items():
            if metrics:
                vals = [m.value for m in metrics]
                stats[name] = {"count": len(vals), "min": min(vals), "max": max(vals),
                               "avg": sum(vals) / len(vals), "latest": vals[-1]}
        return stats
        
    def get_system_health(self) -> dict:
        recent = [a for a in self._alerts if time.time() - a.timestamp < 300]
        crit = sum(1 for a in recent if a.level == AlertLevel.CRITICAL)
        warn = sum(1 for a in recent if a.level == AlertLevel.WARNING)
        status = "critical" if crit > 0 else ("degraded" if warn > 3 else "healthy")
        return {"status": status, "metrics_count": len(self._metrics), "recent_alerts": len(recent),
                "critical_alerts": crit, "warning_alerts": warn, "uptime": time.time() - self._last_check_time}
        
    def start(self):
        self._running = True
        self._last_check_time = time.time()
        
    def stop(self):
        self._running = False
        
    def reset(self):
        self._metrics.clear()
        self._alerts.clear()
        self._thresholds.clear()