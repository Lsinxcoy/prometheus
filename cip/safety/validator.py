import time
import re
from enum import Enum
from typing import Any, Optional
from dataclasses import dataclass, field
import logging

logger = logging.getLogger(__name__)


class ValidationDimension(Enum):
    INPUT_SAFETY = "input_safety"
    OUTPUT_SAFETY = "output_safety"
    RESOURCE_LIMITS = "resource_limits"
    PERMISSION_CHECK = "permission_check"
    INTEGRITY_VERIFY = "integrity_verify"
    RATE_LIMITING = "rate_limiting"
    DEPENDENCY_CHECK = "dependency_check"


@dataclass
class ValidationRule:
    dimension: ValidationDimension
    name: str
    check: Any
    severity: str = "medium"
    enabled: bool = True


@dataclass
class ValidationResult:
    dimension: ValidationDimension
    passed: bool
    message: str
    details: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


class ChainValidator:
    """
    Full chain validator with 7 dimensions of validation.
    Ensures operations are safe across multiple criteria.
    """
    
    def __init__(self, max_input_length: int = 10000, max_output_length: int = 100000,
                 max_memory_mb: int = 512, max_cpu_time: float = 30.0,
                 rate_limit_per_second: int = 100):
        self.max_input_length = max_input_length
        self.max_output_length = max_output_length
        self.max_memory_mb = max_memory_mb
        self.max_cpu_time = max_cpu_time
        self.rate_limit_per_second = rate_limit_per_second
        self._rules: list[ValidationRule] = []
        self._results_history: list[ValidationResult] = []
        self._request_timestamps: list[float] = []
        self._initialize_default_rules()
        
    def _initialize_default_rules(self):
        self._rules = [
            ValidationRule(ValidationDimension.INPUT_SAFETY, "input_length_check", self._check_input_length),
            ValidationRule(ValidationDimension.INPUT_SAFETY, "input_content_safety", self._check_input_content),
            ValidationRule(ValidationDimension.OUTPUT_SAFETY, "output_length_check", self._check_output_length),
            ValidationRule(ValidationDimension.OUTPUT_SAFETY, "output_content_safety", self._check_output_content),
            ValidationRule(ValidationDimension.RESOURCE_LIMITS, "memory_usage", self._check_memory_usage),
            ValidationRule(ValidationDimension.RESOURCE_LIMITS, "cpu_time", self._check_cpu_time),
            ValidationRule(ValidationDimension.PERMISSION_CHECK, "access_control", self._check_permissions),
            ValidationRule(ValidationDimension.INTEGRITY_VERIFY, "data_integrity", self._check_data_integrity),
            ValidationRule(ValidationDimension.RATE_LIMITING, "rate_limit", self._check_rate_limit),
            ValidationRule(ValidationDimension.DEPENDENCY_CHECK, "dependency_safety", self._check_dependencies),
        ]
        
    def _check_input_length(self, data: Any, ctx: Optional[dict] = None) -> ValidationResult:
        length = len(str(data)) if data else 0
        return ValidationResult(ValidationDimension.INPUT_SAFETY, length <= self.max_input_length,
                                f"Input length: {length} (max: {self.max_input_length})", {"length": length})
        
    def _check_input_content(self, data: Any, ctx: Optional[dict] = None) -> ValidationResult:
        text = str(data) if data else ""
        dangerous = [r"<script[^>]*>", r"javascript:", r"on\w+\s*=", r"eval\s*\(", r"exec\s*\("]
        violations = [p for p in dangerous if re.search(p, text, re.IGNORECASE)]
        return ValidationResult(ValidationDimension.INPUT_SAFETY, len(violations) == 0,
                                f"Found {len(violations)} dangerous patterns" if violations else "Content safe",
                                {"violations": violations})
        
    def _check_output_length(self, data: Any, ctx: Optional[dict] = None) -> ValidationResult:
        length = len(str(data)) if data else 0
        return ValidationResult(ValidationDimension.OUTPUT_SAFETY, length <= self.max_output_length,
                                f"Output length: {length} (max: {self.max_output_length})", {"length": length})
        
    def _check_output_content(self, data: Any, ctx: Optional[dict] = None) -> ValidationResult:
        text = str(data) if data else ""
        sensitive = [r"password\s*[:=]", r"api[_-]?key\s*[:=]", r"secret\s*[:=]", r"token\s*[:=]", r"\b\d{16}\b"]
        leaks = [p for p in sensitive if re.search(p, text, re.IGNORECASE)]
        return ValidationResult(ValidationDimension.OUTPUT_SAFETY, len(leaks) == 0,
                                f"Found {len(leaks)} potential data leaks" if leaks else "Output safe",
                                {"leaks": leaks})
        
    def _check_memory_usage(self, data: Any, ctx: Optional[dict] = None) -> ValidationResult:
        try:
            import psutil
            mem_mb = psutil.Process().memory_info().rss / (1024 * 1024)
            return ValidationResult(ValidationDimension.RESOURCE_LIMITS, mem_mb < self.max_memory_mb,
                                    f"Memory: {mem_mb:.1f}MB (max: {self.max_memory_mb}MB)", {"memory_mb": mem_mb})
        except ImportError:
            return ValidationResult(ValidationDimension.RESOURCE_LIMITS, True, "Memory check skipped", {})
            
    def _check_cpu_time(self, data: Any, ctx: Optional[dict] = None) -> ValidationResult:
        elapsed = time.time() - (ctx.get("start_time", time.time()) if ctx else time.time())
        return ValidationResult(ValidationDimension.RESOURCE_LIMITS, elapsed < self.max_cpu_time,
                                f"CPU time: {elapsed:.2f}s (max: {self.max_cpu_time}s)", {"elapsed": elapsed})
        
    def _check_permissions(self, data: Any, ctx: Optional[dict] = None) -> ValidationResult:
        required = ctx.get("required_permissions", []) if ctx else []
        granted = ctx.get("granted_permissions", []) if ctx else []
        missing = [p for p in required if p not in granted]
        return ValidationResult(ValidationDimension.PERMISSION_CHECK, len(missing) == 0,
                                f"Missing permissions: {missing}" if missing else "All permissions granted",
                                {"missing_permissions": missing})
        
    def _check_data_integrity(self, data: Any, ctx: Optional[dict] = None) -> ValidationResult:
        if ctx and "expected_hash" in ctx:
            import hashlib
            actual = hashlib.sha256(str(data).encode()).hexdigest()
            return ValidationResult(ValidationDimension.INTEGRITY_VERIFY, actual == ctx["expected_hash"],
                                    "Integrity verified" if actual == ctx["expected_hash"] else "Integrity mismatch",
                                    {"actual_hash": actual, "expected_hash": ctx["expected_hash"]})
        return ValidationResult(ValidationDimension.INTEGRITY_VERIFY, True, "No integrity check required", {})
        
    def _check_rate_limit(self, data: Any, ctx: Optional[dict] = None) -> ValidationResult:
        now = time.time()
        self._request_timestamps = [t for t in self._request_timestamps if now - t < 1.0]
        rate = len(self._request_timestamps)
        self._request_timestamps.append(now)
        return ValidationResult(ValidationDimension.RATE_LIMITING, rate < self.rate_limit_per_second,
                                f"Rate: {rate}/s (limit: {self.rate_limit_per_second}/s)", {"current_rate": rate})
        
    def _check_dependencies(self, data: Any, ctx: Optional[dict] = None) -> ValidationResult:
        deps = ctx.get("dependencies", []) if ctx else []
        blocked = [r"rm\s+-rf", r"sudo", r"chmod\s+777", r"eval\(", r"exec\("]
        unsafe = [d for d in deps if any(re.search(p, str(d), re.IGNORECASE) for p in blocked)]
        return ValidationResult(ValidationDimension.DEPENDENCY_CHECK, len(unsafe) == 0,
                                f"Unsafe dependencies: {unsafe}" if unsafe else "Dependencies safe",
                                {"unsafe_dependencies": unsafe})
        
    def validate(self, data: Any, ctx: Optional[dict] = None) -> list[ValidationResult]:
        results = []
        for rule in [r for r in self._rules if r.enabled]:
            try:
                result = rule.check(data, ctx)
                result.details["rule_name"] = rule.name
                results.append(result)
                self._results_history.append(result)
                if not result.passed and rule.severity == "critical":
                    logger.critical(f"Critical validation failed: {rule.name} - {result.message}")
            except Exception as e:
                logger.error(f"Validation rule {rule.name} failed: {e}")
                results.append(ValidationResult(rule.dimension, False, f"Rule error: {e}", {"error": str(e)}))
        return results
        
    def validate_all_dimensions(self, data: Any, ctx: Optional[dict] = None) -> dict:
        results = self.validate(data, ctx)
        dims = {}
        for dim in ValidationDimension:
            dr = [r for r in results if r.dimension == dim]
            dims[dim.value] = {"passed": all(r.passed for r in dr) if dr else True, "results": dr}
        return {"overall_passed": all(r.passed for r in results), "total_checks": len(results),
                "passed_checks": sum(1 for r in results if r.passed), "dimensions": dims}
        
    def add_custom_rule(self, dim: ValidationDimension, name: str, check_func: Any, severity: str = "medium"):
        self._rules.append(ValidationRule(dim, name, check_func, severity))
        
    def get_validation_stats(self) -> dict:
        total = len(self._results_history)
        passed = sum(1 for r in self._results_history if r.passed)
        by_dim = {}
        for dim in ValidationDimension:
            dr = [r for r in self._results_history if r.dimension == dim]
            if dr:
                by_dim[dim.value] = {"total": len(dr), "passed": sum(1 for r in dr if r.passed)}
        return {"total_validations": total, "overall_pass_rate": passed / total if total > 0 else 0,
                "by_dimension": by_dim, "active_rules": len([r for r in self._rules if r.enabled])}
        
    def clear_history(self):
        self._results_history.clear()
        self._request_timestamps.clear()