import time
from enum import Enum
from typing import Callable, Any, Optional
from collections import deque
import logging

logger = logging.getLogger(__name__)


class State(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """
    Circuit breaker with 3 states: CLOSED, OPEN, HALF_OPEN.
    
    - CLOSED: Normal operation, requests pass through
    - OPEN: Failure threshold exceeded, requests blocked
    - HALF_OPEN: Testing phase, limited requests allowed
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        half_open_max_calls: int = 3,
        success_threshold: int = 2,
        window_size: float = 60.0,
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        self.success_threshold = success_threshold
        self.window_size = window_size
        
        self.state = State.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.half_open_calls = 0
        self.last_failure_time: Optional[float] = None
        self.failure_timestamps: deque[float] = deque()
        
        self._on_state_change_callbacks: list[Callable] = []
        
    def register_state_callback(self, callback: Callable[[State, State], None]):
        self._on_state_change_callbacks.append(callback)
        
    def _transition(self, new_state: State):
        old_state = self.state
        if old_state != new_state:
            self.state = new_state
            logger.info(f"Circuit breaker: {old_state.value} -> {new_state.value}")
            for cb in self._on_state_change_callbacks:
                try:
                    cb(old_state, new_state)
                except Exception as e:
                    logger.error(f"State callback error: {e}")
                    
    def _clean_old_failures(self):
        now = time.time()
        cutoff = now - self.window_size
        while self.failure_timestamps and self.failure_timestamps[0] < cutoff:
            self.failure_timestamps.popleft()
        self.failure_count = len(self.failure_timestamps)
        
    def _should_attempt_recovery(self) -> bool:
        if self.last_failure_time is None:
            return True
        return (time.time() - self.last_failure_time) >= self.recovery_timeout
        
    def record_success(self):
        if self.state == State.HALF_OPEN:
            self.success_count += 1
            if self.success_count >= self.success_threshold:
                self.success_count = 0
                self.failure_count = 0
                self.failure_timestamps.clear()
                self._transition(State.CLOSED)
                
    def record_failure(self):
        now = time.time()
        self.failure_timestamps.append(now)
        self.last_failure_time = now
        self._clean_old_failures()
        
        if self.state == State.HALF_OPEN:
            self._transition(State.OPEN)
        elif self.state == State.CLOSED:
            if self.failure_count >= self.failure_threshold:
                self._transition(State.OPEN)
                
    def can_execute(self) -> bool:
        if self.state == State.CLOSED:
            return True
        elif self.state == State.OPEN:
            if self._should_attempt_recovery():
                self.half_open_calls = 0
                self.success_count = 0
                self._transition(State.HALF_OPEN)
                return True
            return False
        elif self.state == State.HALF_OPEN:
            if self.half_open_calls < self.half_open_max_calls:
                self.half_open_calls += 1
                return True
            return False
        return False

    # Alias for test compatibility
    def allow(self) -> bool:
        return self.can_execute()
        
    def execute(self, func: Callable, *args, **kwargs) -> Any:
        if not self.can_execute():
            raise CircuitBreakerOpenError(
                f"Circuit breaker is {self.state.value}. "
                f"Retry after {self._time_until_recovery():.1f}s"
            )
        try:
            result = func(*args, **kwargs)
            self.record_success()
            return result
        except Exception as e:
            self.record_failure()
            raise CircuitBreakerExecutionError(f"Execution failed: {e}") from e
            
    def _time_until_recovery(self) -> float:
        if self.last_failure_time is None:
            return 0.0
        elapsed = time.time() - self.last_failure_time
        remaining = self.recovery_timeout - elapsed
        return max(0.0, remaining)
        
    def get_stats(self) -> dict:
        return {
            "state": self.state.value,
            "failure_count": self.failure_count,
            "success_count": self.success_count,
            "half_open_calls": self.half_open_calls,
            "last_failure_time": self.last_failure_time,
            "time_until_recovery": self._time_until_recovery(),
        }
        
    def reset(self):
        self.state = State.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.half_open_calls = 0
        self.last_failure_time = None
        self.failure_timestamps.clear()
        logger.info("Circuit breaker reset to CLOSED")


class CircuitBreakerOpenError(Exception):
    pass


class CircuitBreakerExecutionError(Exception):
    pass