import time
from enum import Enum
from typing import Any, Optional
from dataclasses import dataclass, field
import logging

logger = logging.getLogger(__name__)


class WidgetType(Enum):
    GAUGE = "gauge"
    CHART = "chart"
    TABLE = "table"
    ALERT = "alert"
    STAT = "stat"


@dataclass
class Widget:
    widget_id: str
    widget_type: WidgetType
    title: str
    data_source: str
    config: dict = field(default_factory=dict)
    position: tuple[int, int] = (0, 0)
    size: tuple[int, int] = (1, 1)


@dataclass
class DashboardLayout:
    name: str
    columns: int = 12
    rows: int = 8
    widgets: list[Widget] = field(default_factory=list)


class EvolutionDashboard:
    """
    Evolution dashboard for visualizing system metrics,
    predictions, and health status.
    """
    
    def __init__(self, name: str = "Evolution Dashboard"):
        self.name = name
        self._layouts: dict[str, DashboardLayout] = {}
        self._metrics_cache: dict[str, Any] = {}
        self._update_callbacks: list[callable] = []
        self._last_update: float = 0.0
        self._init_default_layouts()
        
    def _init_default_layouts(self):
        self._layouts["overview"] = DashboardLayout("overview", 12, 8, [
            Widget("health", WidgetType.GAUGE, "System Health", "health_score", {"min": 0, "max": 100}, (0, 0), (4, 2)),
            Widget("errors", WidgetType.CHART, "Error Rate", "metrics.error_rate", {"time_range": 3600}, (4, 0), (4, 2)),
            Widget("response", WidgetType.CHART, "Response Time", "metrics.response_time", {"time_range": 3600}, (8, 0), (4, 2)),
            Widget("alerts", WidgetType.ALERT, "Active Alerts", "alerts.active", {}, (0, 2), (6, 3)),
            Widget("preds", WidgetType.TABLE, "Predictions", "predictions.recent", {}, (6, 2), (6, 3)),
            Widget("resources", WidgetType.TABLE, "Resource Usage", "resources.current", {}, (0, 5), (6, 3)),
            Widget("anomalies", WidgetType.TABLE, "Anomalies", "anomalies.recent", {}, (6, 5), (6, 3)),
        ])
        self._layouts["metrics"] = DashboardLayout("metrics", 12, 8, [
            Widget("cpu", WidgetType.GAUGE, "CPU", "metrics.cpu_usage", {"min": 0, "max": 100}, (0, 0), (3, 2)),
            Widget("mem", WidgetType.GAUGE, "Memory", "metrics.memory_usage", {"min": 0, "max": 100}, (3, 0), (3, 2)),
            Widget("disk", WidgetType.GAUGE, "Disk", "metrics.disk_usage", {"min": 0, "max": 100}, (6, 0), (3, 2)),
            Widget("net", WidgetType.GAUGE, "Network", "metrics.network_io", {"min": 0, "max": 1000}, (9, 0), (3, 2)),
            Widget("throughput", WidgetType.CHART, "Throughput", "metrics.throughput", {"time_range": 7200}, (0, 2), (12, 3)),
            Widget("latency", WidgetType.CHART, "Latency", "metrics.latency", {"time_range": 3600}, (0, 5), (12, 3)),
        ])
        
    def update_metric(self, name: str, value: Any):
        self._metrics_cache[name] = {"value": value, "timestamp": time.time()}
        self._last_update = time.time()
        
    def update_metrics(self, metrics: dict[str, Any]):
        for name, value in metrics.items():
            self.update_metric(name, value)
            
    def get_metric(self, name: str) -> Optional[Any]:
        return self._metrics_cache.get(name, {}).get("value")
        
    def get_layout(self, name: str) -> Optional[dict]:
        if name not in self._layouts:
            return None
        l = self._layouts[name]
        return {"name": l.name, "columns": l.columns, "rows": l.rows,
                "widgets": [{"id": w.widget_id, "type": w.widget_type.value, "title": w.title,
                             "data_source": w.data_source, "config": w.config,
                             "position": {"x": w.position[0], "y": w.position[1]},
                             "size": {"width": w.size[0], "height": w.size[1]}} for w in l.widgets]}
        
    def create_layout(self, name: str, columns: int = 12, rows: int = 8) -> DashboardLayout:
        self._layouts[name] = DashboardLayout(name, columns, rows)
        return self._layouts[name]
        
    def add_widget(self, layout_name: str, widget_id: str, widget_type: WidgetType,
                   title: str, data_source: str, config: Optional[dict] = None,
                   position: tuple[int, int] = (0, 0), size: tuple[int, int] = (1, 1)) -> bool:
        if layout_name not in self._layouts:
            return False
        self._layouts[layout_name].widgets.append(Widget(widget_id, widget_type, title, data_source, config or {}, position, size))
        return True
        
    def remove_widget(self, layout_name: str, widget_id: str) -> bool:
        if layout_name not in self._layouts:
            return False
        l = self._layouts[layout_name]
        before = len(l.widgets)
        l.widgets = [w for w in l.widgets if w.widget_id != widget_id]
        return len(l.widgets) < before
        
    def render_widget(self, layout_name: str, widget_id: str) -> Optional[dict]:
        if layout_name not in self._layouts:
            return None
        w = next((w for w in self._layouts[layout_name].widgets if w.widget_id == widget_id), None)
        if not w:
            return None
        return {"id": w.widget_id, "type": w.widget_type.value, "title": w.title,
                "data": self._get_widget_data(w), "config": w.config,
                "position": {"x": w.position[0], "y": w.position[1]},
                "size": {"width": w.size[0], "height": w.size[1]}, "last_updated": time.time()}
        
    def _get_widget_data(self, widget: Widget) -> Any:
        src = widget.data_source
        if src.startswith("metrics."):
            return self.get_metric(src.split(".", 1)[1])
        elif src == "health_score":
            return self._calc_health()
        elif src == "resources.current":
            return [{"name": n.replace("_", " ").title(), "value": self.get_metric(n) or 0, "unit": "%"}
                    for n in ["cpu_usage", "memory_usage", "disk_usage"]]
        elif src in ("alerts.active", "predictions.recent", "anomalies.recent"):
            return self.get_metric(src.split(".")[0]) or []
        return None
        
    def _calc_health(self) -> float:
        scores = []
        for m in ["cpu_usage", "memory_usage", "error_rate"]:
            v = self.get_metric(m)
            if v is not None:
                scores.append(max(0, 100 - v * 1000) if m == "error_rate" else max(0, 100 - v))
        return sum(scores) / len(scores) if scores else 50.0
        
    def register_callback(self, callback: callable):
        self._update_callbacks.append(callback)
        
    def notify_update(self):
        for cb in self._update_callbacks:
            try:
                cb(self._metrics_cache)
            except Exception as e:
                logger.error(f"Callback error: {e}")
                
    def get_summary(self) -> dict:
        return {"name": self.name, "layouts": len(self._layouts),
                "total_widgets": sum(len(l.widgets) for l in self._layouts.values()),
                "cached_metrics": len(self._metrics_cache), "last_update": self._last_update}
        
    def export_config(self) -> dict:
        return {"name": self.name, "layouts": {n: self.get_layout(n) for n in self._layouts}}
        
    def import_config(self, config: dict):
        if "name" in config:
            self.name = config["name"]
        if "layouts" in config:
            for n, ld in config["layouts"].items():
                if ld:
                    self._layouts[n] = DashboardLayout(ld["name"], ld.get("columns", 12), ld.get("rows", 8))