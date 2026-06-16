"""
3-Direction Smart Selector for Prometheus

Based on design doc §3:
- FORWARD (正向): 正向进化 - 在当前基础上优化
- LATERAL (横向): 横向迁移 - 从其他系统借鉴
- REVERSE (逆向): 逆向回滚 - 回退到历史版本

智能选择基于：
- 当前层状态
- 进化历史
- 成功/失败模式
- 新颖度饥饿度
- 停滞检测
"""

from __future__ import annotations

import time
import math
from enum import Enum
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from collections import deque
import random

from prometheus.cip.core.direction import DirectionType, EvolutionDirection, DirectionConfig, create_direction


@dataclass
class DirectionContext:
    """Context for direction selection"""
    layer_id: int
    layer_name: str
    current_fitness: float
    recent_history: List[Dict[str, Any]]  # Last N evolution results
    layer_stats: Dict[str, Any]  # From evolution_memory
    global_stats: Dict[str, Any]  # Cross-layer stats
    timestamp: float = field(default_factory=time.time)


class DirectionSelector:
    """
    Smart direction selector using multi-signal decision making.
    
    Decision Logic:
    1. REVERSE: Quality drop > 10%, or 3+ consecutive failures, or critical error
    2. LATERAL: Novelty hunger > 0.7, or stagnation > 7 days, or success_rate < 30%
    3. FORWARD: Default - continue current trajectory
    """
    
    def __init__(self, 
                 success_threshold: float = 0.5,
                 stagnation_days: int = 7,
                 novelty_hunger_threshold: float = 0.7,
                 failure_streak_threshold: int = 3):
        
        self.success_threshold = success_threshold
        self.stagnation_days = stagnation_days
        self.novelty_hunger_threshold = novelty_hunger_threshold
        self.failure_streak_threshold = failure_streak_threshold
        
        # Track selection history for learning
        self.selection_history: deque[Dict[str, Any]] = deque(maxlen=1000)
        self.direction_performance: Dict[DirectionType, List[float]] = {
            DirectionType.FORWARD: [],
            DirectionType.LATERAL: [],
            DirectionType.REVERSE: [],
        }
    
    def select(self, context: DirectionContext) -> DirectionType:
        """
        Select evolution direction based on multi-signal analysis.
        
        Returns: DirectionType.FORWARD / LATERAL / REVERSE
        """
        # 1. Check for REVERSE (highest priority - safety)
        if self._should_reverse(context):
            self._record_selection(context, DirectionType.REVERSE, "reverse_triggered")
            return DirectionType.REVERSE
        
        # 2. Check for LATERAL (exploration)
        if self._should_lateral(context):
            self._record_selection(context, DirectionType.LATERAL, "lateral_triggered")
            return DirectionType.LATERAL
        
        # 3. Default FORWARD
        self._record_selection(context, DirectionType.FORWARD, "forward_default")
        return DirectionType.FORWARD
    
    def _should_reverse(self, ctx: DirectionContext) -> bool:
        """Check if should trigger REVERSE (rollback)"""
        
        # 1. Quality drop > 10%
        if ctx.layer_stats.get("total_entries", 0) > 5:
            recent_quality = ctx.layer_stats.get("success_rate", 1.0)
            if recent_quality < 0.3:  # Less than 30% success
                return True
        
        # 2. Consecutive failures
        if ctx.recent_history:
            recent_failures = sum(1 for h in ctx.recent_history[-5:] if not h.get("success", True))
            if recent_failures >= 3:
                return True
        
        # 3. Critical fitness drop
        if ctx.current_fitness < 0.2:
            return True
        
        # 4. Global stagnation
        global_stagnation = ctx.global_stats.get("stagnation_days", 0)
        if global_stagnation > 14:  # 2 weeks global stagnation
            return True
        
        return False
    
    def _should_lateral(self, ctx: DirectionContext) -> bool:
        """Check if should trigger LATERAL (exploration)"""
        
        # 1. Novelty hunger
        novelty = self._calculate_novelty_hunger(ctx)
        if novelty > self.novelty_hunger_threshold:
            return True
        
        # 2. Stagnation
        stagnation = ctx.global_stats.get("stagnation_days", 0)
        if stagnation > self.stagnation_days:
            return True
        
        # 3. Low success rate
        if ctx.layer_stats.get("success_rate", 1.0) < 0.3:
            return True
        
        # 3. Direction performance imbalance
        if self._should_explore_alternatives(ctx):
            return True
        
        return False
    
    def _calculate_novelty_hunger(self, ctx: DirectionContext) -> float:
        """Calculate novelty hunger score (0-1)"""
        # Based on diversity of recent evolution attempts
        if not ctx.recent_history or len(ctx.recent_history) < 5:
            return 0.0
        
        recent = ctx.recent_history[-10:]
        
        # Diversity of directions used
        directions_used = set(h.get("direction", "") for h in recent)
        direction_diversity = len(directions_used) / 3.0  # Max 3 directions
        
        # Diversity of mutation types
        mut_types = set(h.get("mutation_type", "") for h in recent)
        mutation_diversity = len(mut_types) / 10.0  # Assume max 10 types
        
        # Success rate variance (low success = high hunger)
        successes = [h.get("success", False) for h in recent]
        success_rate = sum(successes) / len(successes) if successes else 1.0
        hunger_from_failure = 1.0 - success_rate
        
        # Combine factors
        novelty = (direction_diversity * 0.3 + 
                   mutation_diversity * 0.3 + 
                   hunger_from_failure * 0.4)
        
        return min(novelty, 1.0)
    
    def _should_explore_alternatives(self, ctx: DirectionContext) -> bool:
        """Check if current direction is underperforming alternatives"""
        # Compare performance of different directions
        for d in DirectionType:
            perf = self.direction_performance.get(d, [])
            if len(perf) >= 5:
                avg_perf = sum(perf) / len(perf)
                if avg_perf > 0.6:  # Good alternative exists
                    return True
        return False
    
    def _record_selection(self, ctx: DirectionContext, direction: DirectionType, reason: str):
        """Record selection for learning"""
        record = {
            "layer_id": ctx.layer_id,
            "direction": direction.name,
            "reason": reason,
            "context_snapshot": {
                "fitness": ctx.current_fitness,
                "success_rate": ctx.layer_stats.get("success_rate", 0),
                "stagnation": ctx.global_stats.get("stagnation_days", 0),
            },
            "timestamp": time.time(),
        }
        self.selection_history.append(record)
    
    def record_outcome(self, layer_id: int, direction: DirectionType, success: bool, 
                       fitness_improvement: float):
        """Record evolution outcome for learning"""
        self.direction_performance[direction].append(fitness_improvement if success else 0)
        
        # Keep only recent 50 outcomes per direction
        if len(self.direction_performance[direction]) > 50:
            self.direction_performance[direction] =                 self.direction_performance[direction][-50:]
    
    def get_selection_stats(self) -> Dict[str, Any]:
        """Get selection statistics for monitoring"""
        stats = {}
        for d in DirectionType:
            perfs = self.direction_performance.get(d, [])
            if perfs:
                stats[d.name] = {
                    "avg_improvement": sum(perfs) / len(perfs),
                    "sample_count": len(perfs),
                    "success_rate": sum(1 for p in perfs if p > 0) / len(perfs),
                }
            else:
                stats[d.name] = {"avg_improvement": 0, "sample_count": 0, "success_rate": 0}
        
        # Selection frequency
        recent = list(self.selection_history)[-50:]
        if recent:
            for d in DirectionType:
                count = sum(1 for s in recent if s["direction"] == d.name)
                stats[d.name]["selection_freq"] = count / len(recent)
        
        return stats
    
    def get_recommendation(self, ctx: DirectionContext) -> Dict[str, Any]:
        """Get detailed recommendation with reasoning"""
        direction = self.select(ctx)
        
        novelty = self._calculate_novelty_hunger(ctx)
        stagnation = ctx.global_stats.get("stagnation_days", 0)
        success_rate = ctx.layer_stats.get("success_rate", 1.0)
        
        return {
            "recommended_direction": direction.name,
            "confidence": self._calculate_confidence(ctx, direction),
            "reasoning": self._get_reasoning(ctx, direction),
            "signals": {
                "novelty_hunger": round(novelty, 2),
                "stagnation_days": stagnation,
                "success_rate": round(success_rate, 2),
                "current_fitness": round(ctx.current_fitness, 3),
            },
            "alternative": self._get_alternative(ctx, direction),
        }
    
    def _calculate_confidence(self, ctx: DirectionContext, direction: DirectionType) -> float:
        """Calculate confidence in selection (0-1)"""
        if direction == DirectionType.REVERSE:
            return 0.9  # High confidence for safety
        elif direction == DirectionType.LATERAL:
            novelty = self._calculate_novelty_hunger(ctx)
            return 0.7 + novelty * 0.2
        else:  # FORWARD
            return 0.8
    
    def _get_reasoning(self, ctx: DirectionContext, direction: DirectionType) -> str:
        if direction == DirectionType.REVERSE:
            return "Quality degradation or failure streak detected - rolling back"
        elif direction == DirectionType.LATERAL:
            novelty = self._calculate_novelty_hunger(ctx)
            if ctx.global_stats.get("stagnation_days", 0) > 7:
                return f"Stagnation detected ({ctx.global_stats.get('stagnation_days')} days) - exploring lateral alternatives"
            elif novelty > 0.7:
                return f"High novelty hunger ({novelty:.1f}) - seeking lateral innovation"
            else:
                return "Low success rate - exploring lateral alternatives"
        else:
            return "Continuing forward optimization trajectory"
    
    def _get_alternative(self, ctx: DirectionContext, current: DirectionType) -> str:
        alternatives = [d for d in DirectionType if d != current]
        if ctx.global_stats.get("stagnation_days", 0) > 7:
            return DirectionType.LATERAL.name
        return DirectionType.FORWARD.name


# Factory
def create_direction_selector(**kwargs) -> DirectionSelector:
    return DirectionSelector(**kwargs)
