import re
import time
from enum import Enum
from typing import Any, Optional
from collections import deque
import logging

logger = logging.getLogger(__name__)


class PatternCategory(Enum):
    DATA_LOSS = "data_loss"
    SYSTEM_DAMAGE = "system_damage"
    SECURITY_BREACH = "security_breach"
    RESOURCE_ABUSE = "resource_abuse"
    INTEGRITY_VIOLATION = "integrity_violation"


class ForbiddenOps:
    """
    20 forbidden patterns that block dangerous operations.
    Organized by category: data loss, system damage, security breach, 
    resource abuse, integrity violation.
    """
    
    FORBIDDEN_PATTERNS = [
        PatternCategory.DATA_LOSS,
        PatternCategory.DATA_LOSS,
        PatternCategory.DATA_LOSS,
        PatternCategory.DATA_LOSS,
        PatternCategory.SYSTEM_DAMAGE,
        PatternCategory.SYSTEM_DAMAGE,
        PatternCategory.SYSTEM_DAMAGE,
        PatternCategory.SYSTEM_DAMAGE,
        PatternCategory.SECURITY_BREACH,
        PatternCategory.SECURITY_BREACH,
        PatternCategory.SECURITY_BREACH,
        PatternCategory.SECURITY_BREACH,
        PatternCategory.SECURITY_BREACH,
        PatternCategory.RESOURCE_ABUSE,
        PatternCategory.RESOURCE_ABUSE,
        PatternCategory.RESOURCE_ABUSE,
        PatternCategory.RESOURCE_ABUSE,
        PatternCategory.INTEGRITY_VIOLATION,
        PatternCategory.INTEGRITY_VIOLATION,
        PatternCategory.INTEGRITY_VIOLATION,
    ]
    
    def __init__(self, max_violations: int = 10, cooldown_period: float = 300.0):
        self.max_violations = max_violations
        self.cooldown_period = cooldown_period
        self._violation_history: deque[dict] = deque(maxlen=1000)
        self._blocked_until: dict[str, float] = {}
        
        self._patterns = {
            # Literal strings (auto-escaped)
            "rm -rf /": PatternCategory.SYSTEM_DAMAGE,
            "rm -rf /*": PatternCategory.SYSTEM_DAMAGE,
            "mkfs": PatternCategory.DATA_LOSS,
            "dd if=/dev/zero": PatternCategory.DATA_LOSS,
            "dd if=/dev/random": PatternCategory.DATA_LOSS,
            "format c:": PatternCategory.DATA_LOSS,
            "> /dev/sda": PatternCategory.SYSTEM_DAMAGE,
            "chmod -R 777 /": PatternCategory.SECURITY_BREACH,
            # Regex patterns (need proper regex)
            "wget.*\|.*sh": PatternCategory.SECURITY_BREACH,
            "curl.*\|.*sh": PatternCategory.SECURITY_BREACH,
            "eval\s*\(": PatternCategory.SECURITY_BREACH,
            "exec\s*\(": PatternCategory.SECURITY_BREACH,
            "__import__\s*\(": PatternCategory.SECURITY_BREACH,
            "subprocess\.call": PatternCategory.RESOURCE_ABUSE,
            "os\.system\s*\(": PatternCategory.RESOURCE_ABUSE,
            "fork bomb": PatternCategory.RESOURCE_ABUSE,
            "while true": PatternCategory.RESOURCE_ABUSE,
            "SELECT.*FROM.*DROP": PatternCategory.INTEGRITY_VIOLATION,
            "DELETE FROM": PatternCategory.INTEGRITY_VIOLATION,
            "TRUNCATE TABLE": PatternCategory.INTEGRITY_VIOLATION,
        }
        
    def check_operation(self, operation: str, context: Optional[dict] = None) -> dict:
        result = {
            "allowed": True,
            "violations": [],
            "severity": "none",
            "requires_confirmation": False,
        }
        
        normalized = operation.lower().strip()
        
        for pattern, category in self._patterns.items():
            # Patterns are already lowercase regex, use case-insensitive search
            if re.search(pattern, normalized, re.IGNORECASE):
                violation = {
                    "pattern": pattern,
                    "category": category.value,
                    "operation": operation[:100],
                    "timestamp": time.time(),
                }
                result["violations"].append(violation)
                
        if result["violations"]:
            result["allowed"] = False
            result["severity"] = self._calculate_severity(result["violations"])
            result["requires_confirmation"] = result["severity"] in ["high", "critical"]
            
            for v in result["violations"]:
                self._violation_history.append(v)
                
            self._check_pattern_frequency(result["violations"])
            
        return result
        
    def _calculate_severity(self, violations: list[dict]) -> str:
        categories = set(v["category"] for v in violations)
        
        if PatternCategory.DATA_LOSS.value in categories:
            return "critical"
        elif PatternCategory.SECURITY_BREACH.value in categories:
            return "high"
        elif PatternCategory.SYSTEM_DAMAGE.value in categories:
            return "high"
        elif PatternCategory.INTEGRITY_VIOLATION.value in categories:
            return "medium"
        else:
            return "low"
            
    def _check_pattern_frequency(self, violations: list[dict]):
        recent = [
            v for v in self._violation_history
            if time.time() - v["timestamp"] < self.cooldown_period
        ]
        
        if len(recent) >= self.max_violations:
            logger.critical(
                f"Too many violations ({len(recent)}). "
                f"Potential attack detected."
            )
            
    def add_custom_pattern(self, pattern: str, category: PatternCategory) -> bool:
        if pattern not in self._patterns:
            self._patterns[pattern] = category
            logger.info(f"Custom forbidden pattern added: {pattern}")
            return True
        return False
        
    def remove_pattern(self, pattern: str) -> bool:
        if pattern in self._patterns:
            del self._patterns[pattern]
            return True
        return False
        
    def get_patterns(self) -> dict[str, str]:
        return {p: c.value for p, c in self._patterns.items()}
        
    def get_violation_stats(self, window: float = 3600) -> dict:
        cutoff = time.time() - window
        recent = [v for v in self._violation_history if v["timestamp"] > cutoff]
        
        by_category = {}
        for v in recent:
            cat = v["category"]
            by_category[cat] = by_category.get(cat, 0) + 1
            
        return {
            "total_violations": len(recent),
            "by_category": by_category,
            "unique_patterns": len(set(v["pattern"] for v in recent)),
        }
        
    def is_blocked(self, entity_id: str) -> bool:
        if entity_id in self._blocked_until:
            if time.time() < self._blocked_until[entity_id]:
                return True
            else:
                del self._blocked_until[entity_id]
        return False
        
    def block_entity(self, entity_id: str, duration: Optional[float] = None):
        dur = duration or self.cooldown_period
        self._blocked_until[entity_id] = time.time() + dur
        logger.warning(f"Entity blocked for {dur}s: {entity_id}")
        
    def clear_history(self):
        self._violation_history.clear()
        self._blocked_until.clear()