import time
import secrets
from enum import Enum
from typing import Any, Optional
from collections import defaultdict
import logging
import re

logger = logging.getLogger(__name__)


class SecurityLevel(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ThreatType(Enum):
    NONE = "none"
    INJECTION = "injection"
    OVERFLOW = "overflow"
    PRIVILEGE_ESCALATION = "privilege_escalation"
    DATA_EXFILTRATION = "data_exfiltration"
    RESOURCE_ABUSE = "resource_abuse"
    INFINITE_LOOP = "infinite_loop"


class DynamicSecurity:
    """
    Dynamic security system that adapts protection levels based on
    threat detection and behavioral analysis.
    """
    
    def __init__(self, base_level: SecurityLevel = SecurityLevel.MEDIUM,
                 max_request_rate: int = 100, max_memory_mb: int = 512,
                 max_execution_time: float = 30.0):
        self.base_level = base_level
        self.current_level = base_level
        self.max_request_rate = max_request_rate
        self.max_memory_mb = max_memory_mb
        self.max_execution_time = max_execution_time
        self._request_timestamps: list[float] = []
        self._threat_history: list[dict] = []
        self._blocked_entities: set[str] = set()
        self._rate_limits: dict[str, list[float]] = defaultdict(list)
        self._api_keys: dict[str, dict] = {}
        self._level_thresholds = {SecurityLevel.LOW: 0, SecurityLevel.MEDIUM: 3, SecurityLevel.HIGH: 7, SecurityLevel.CRITICAL: 10}
        self._threat_scores = {ThreatType.NONE: 0, ThreatType.INJECTION: 3, ThreatType.OVERFLOW: 2,
                               ThreatType.PRIVILEGE_ESCALATION: 4, ThreatType.DATA_EXFILTRATION: 3,
                               ThreatType.RESOURCE_ABUSE: 2, ThreatType.INFINITE_LOOP: 1}
        
    def generate_api_key(self, name: str, level: SecurityLevel = SecurityLevel.MEDIUM) -> str:
        key = secrets.token_hex(32)
        self._api_keys[key] = {"name": name, "level": level, "created_at": time.time(), "last_used": None, "usage_count": 0}
        return key
        
    def validate_api_key(self, key: str) -> bool:
        if key in self._blocked_entities or key not in self._api_keys:
            return False
        self._api_keys[key]["last_used"] = time.time()
        self._api_keys[key]["usage_count"] += 1
        return True
        
    def revoke_api_key(self, key: str) -> bool:
        if key in self._api_keys:
            del self._api_keys[key]
            return True
        return False
        
    def check_rate_limit(self, entity_id: str) -> bool:
        now = time.time()
        self._rate_limits[entity_id] = [t for t in self._rate_limits[entity_id] if now - t < 60.0]
        if len(self._rate_limits[entity_id]) >= self.max_request_rate:
            self._record_threat(ThreatType.RESOURCE_ABUSE, entity_id)
            return False
        self._rate_limits[entity_id].append(now)
        return True
        
    def scan_input(self, input_data: Any, context: str = "") -> dict:
        result = {"safe": True, "threats": [], "level_required": SecurityLevel.LOW, "sanitized": input_data}
        if isinstance(input_data, str):
            threats = self._scan_string(input_data)
            if threats:
                result["safe"] = False
                result["threats"] = threats
                result["level_required"] = SecurityLevel.HIGH
        elif isinstance(input_data, (list, dict)):
            result["sanitized"] = self._sanitize_structured(input_data)
        return result
        
    def _scan_string(self, text: str) -> list[ThreatType]:
        threats = []
        patterns = [r"(?i)(union\s+select|drop\s+table|delete\s+from)", r"(?i)(<script|javascript:|onerror=|onload=)",
                    r"(?i)(exec\(|system\(|eval\(|__import__)", r"(?i)(;\s*rm\s+-rf|&&\s*rm|cmd\s+/c)"]
        for p in patterns:
            if re.search(p, text):
                threats.append(ThreatType.INJECTION)
                break
        if len(text) > 10000:
            threats.append(ThreatType.OVERFLOW)
        return threats
        
    def _sanitize_structured(self, data: Any) -> Any:
        if isinstance(data, dict):
            return {k: self._sanitize_structured(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [self._sanitize_structured(item) for item in data]
        elif isinstance(data, str):
            dangerous = ["<script>", "</script>", "javascript:", "onerror=", "onload="]
            result = data
            for d in dangerous:
                result = result.replace(d, "")
            return re.sub(r"[^\w\s\-.,@#/]", "", result)
        return data
        
    def _record_threat(self, threat_type: ThreatType, source: str = "unknown"):
        self._threat_history.append({"type": threat_type, "source": source, "timestamp": time.time(),
                                     "score": self._threat_scores.get(threat_type, 0)})
        self._adjust_security_level()
        
    def _adjust_security_level(self):
        recent = [t for t in self._threat_history if time.time() - t["timestamp"] < 300]
        total = sum(t["score"] for t in recent)
        for level, threshold in sorted(self._level_thresholds.items(), key=lambda x: x[1], reverse=True):
            if total >= threshold:
                if self.current_level != level:
                    logger.warning(f"Security level: {self.current_level.value} -> {level.value} (score: {total})")
                    self.current_level = level
                return
        if self.current_level != self.base_level:
            self.current_level = self.base_level
            
    def block_entity(self, entity_id: str, reason: str = ""):
        self._blocked_entities.add(entity_id)
        logger.warning(f"Blocked: {entity_id} - {reason}")
        
    def unblock_entity(self, entity_id: str) -> bool:
        return self._blocked_entities.discard(entity_id) is not None if entity_id in self._blocked_entities else False
        
    def is_blocked(self, entity_id: str) -> bool:
        return entity_id in self._blocked_entities
        
    def get_threat_summary(self, window: float = 3600) -> dict:
        cutoff = time.time() - window
        recent = [t for t in self._threat_history if t["timestamp"] > cutoff]
        by_type = defaultdict(int)
        for t in recent:
            by_type[t["type"].value] += 1
        return {"total_threats": len(recent), "by_type": dict(by_type),
                "blocked_entities": len(self._blocked_entities), "current_level": self.current_level.value}
        
    def get_status(self) -> dict:
        return {"current_level": self.current_level.value, "base_level": self.base_level.value,
                "blocked_entities": len(self._blocked_entities), "active_api_keys": len(self._api_keys),
                "recent_threats": len([t for t in self._threat_history if time.time() - t["timestamp"] < 300])}