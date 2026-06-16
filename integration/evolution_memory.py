"""
3-Layer Evolution Memory System for Prometheus

Based on the design doc §4:
- L1: Short-term (session-level) - current evolution loop mutations
- L2: Medium-term (30 days) - daily statistics, success/failure patterns
- L3: Long-term (permanent) - all evolution history, lineage graphs, knowledge distillation

Storage backend: Minerva V2 (nodes + edges + vectors + graph)
"""

from __future__ import annotations

import time
import json
from enum import Enum
from typing import Any, Dict, List, Optional
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

try:
    from minerva import (
        get_store, get_hybrid_search, get_event_bus,
        Node, Edge, NodeType, EdgeType, Modality,
        MemoryScope, MemoryLayer, Provenance,
        generate_uuidv7
    )
    MINERVA_AVAILABLE = True
except ImportError:
    MINERVA_AVAILABLE = False

try:
    from prometheus.integration.cip_minerva_integration import CIPMinervaIntegration
    INTEGRATION_AVAILABLE = True
except ImportError:
    INTEGRATION_AVAILABLE = False


class MemoryTier(Enum):
    SHORT_TERM = "short_term"      # Session-level, TTL ~1 hour
    MEDIUM_TERM = "medium_term"    # 30 days, daily aggregates
    LONG_TERM = "long_term"        # Permanent, knowledge base


@dataclass
class EvolutionMemoryEntry:
    """Single evolution memory entry with tier metadata"""
    entry_id: str
    tier: MemoryTier
    layer_id: int
    direction: str
    mutation_type: str
    success: bool
    score: float
    fitness_improvement: float
    generations: int
    key_factors: List[str]
    context: Dict[str, Any]
    created_at: float = field(default_factory=time.time)
    last_accessed: float = field(default_factory=time.time)
    access_count: int = 0
    importance: float = 0.5
    promoted_from: Optional[str] = None  # Track promotion chain


class EvolutionMemory:
    """
    3-Tier Evolution Memory System
    
    Tier promotion/demotion based on:
    - Access frequency & recency
    - Importance score
    - Tier capacity limits
    """
    
    # Tier configurations
    TIER_CONFIG = {
        MemoryTier.SHORT_TERM: {
            "capacity": 1000,
            "ttl_seconds": 3600,           # 1 hour
            "promotion_threshold": 0.7,    # importance > 0.7 + accessed > 3 times
            "max_age_before_demotion": 1800,  # 30 min inactive -> demote
        },
        MemoryTier.MEDIUM_TERM: {
            "capacity": 10000,
            "ttl_seconds": 2592000,        # 30 days
            "promotion_threshold": 0.8,    # importance > 0.8 + accessed > 10 times
            "max_age_before_demotion": 604800,  # 7 days inactive -> demote
        },
        MemoryTier.LONG_TERM: {
            "capacity": 100000,
            "ttl_seconds": None,           # Permanent
            "promotion_threshold": 1.0,    # Never auto-promote from here
            "max_age_before_demotion": None,
        }
    }
    
    def __init__(self, 
                 short_term_capacity: int = 1000,
                 medium_term_capacity: int = 10000,
                 long_term_capacity: int = 100000,
                 persistence_path: Optional[str] = None):
        
        self.tier_config = {
            MemoryTier.SHORT_TERM: self.TIER_CONFIG[MemoryTier.SHORT_TERM].copy(),
            MemoryTier.MEDIUM_TERM: self.TIER_CONFIG[MemoryTier.MEDIUM_TERM].copy(),
            MemoryTier.LONG_TERM: self.TIER_CONFIG[MemoryTier.LONG_TERM].copy(),
        }
        self.tier_config[MemoryTier.SHORT_TERM]["capacity"] = short_term_capacity
        self.tier_config[MemoryTier.MEDIUM_TERM]["capacity"] = medium_term_capacity
        self.tier_config[MemoryTier.LONG_TERM]["capacity"] = long_term_capacity
        
        # In-memory storage (tier -> {entry_id: entry})
        self._memories: Dict[MemoryTier, Dict[str, EvolutionMemoryEntry]] = {
            MemoryTier.SHORT_TERM: {},
            MemoryTier.MEDIUM_TERM: {},
            MemoryTier.LONG_TERM: {},
        }
        
        # Access tracking for LRU
        self._access_history: deque[str] = deque(maxlen=10000)
        
        # Minerva integration for persistence
        self._minerva: Optional[CIPMinervaIntegration] = None
        self._persistence_path = persistence_path
        self._last_sync = 0
        self._sync_interval = 300  # 5 minutes
        
        # Stats
        self._stats = {
            "stores": 0,
            "retrieves": 0,
            "promotions": 0,
            "demotions": 0,
            "evictions": 0,
        }
    
    def set_minerva_integration(self, integration: CIPMinervaIntegration):
        """Set Minerva integration for persistent storage"""
        self._minerva = integration
    
    # ==================== Core Storage Operations ====================
    
    def store(self, 
              layer_id: int,
              direction: str,
              mutation_type: str,
              success: bool,
              score: float,
              fitness_improvement: float,
              generations: int,
              key_factors: List[str],
              context: Dict[str, Any] = None,
              importance: float = 0.5,
              tier: MemoryTier = MemoryTier.SHORT_TERM) -> str:
        """Store an evolution memory entry"""
        
        entry_id = f"mem_{int(time.time() * 1000)}_{id(context) & 0xFFFF}"
        
        entry = EvolutionMemoryEntry(
            entry_id=entry_id,
            tier=tier,
            layer_id=layer_id,
            direction=direction,
            mutation_type=mutation_type,
            success=success,
            score=score,
            fitness_improvement=fitness_improvement,
            generations=generations,
            key_factors=key_factors,
            context=context or {},
            importance=importance,
        )
        
        self._memories[tier][entry_id] = entry
        self._enforce_capacity(tier)
        self._stats["stores"] += 1
        
        # Async persist to Minerva (if enabled)
        self._maybe_persist(entry)
        
        return entry_id
    
    def retrieve(self, entry_id: str) -> Optional[EvolutionMemoryEntry]:
        """Retrieve entry by ID, updating access stats"""
        import msgpack
        
        for tier in MemoryTier:
            if entry_id in self._memories[tier]:
                entry = self._memories[tier][entry_id]
                entry.last_accessed = time.time()
                entry.access_count += 1
                self._access_history.append(entry_id)
                self._stats["retrieves"] += 1
                return entry
        return None
    
    def search(self, 
               query: str = "",
               layer_id: Optional[int] = None,
               direction: Optional[str] = None,
               success_only: Optional[bool] = None,
               tier: Optional[MemoryTier] = None,
               max_results: int = 20) -> List[Dict[str, Any]]:
        """Search memories with filters"""
        
        results = []
        tiers_to_search = [tier] if tier else list(MemoryTier)
        
        for t in tiers_to_search:
            for entry_id, entry in self._memories[t].items():
                if layer_id is not None and entry.layer_id != layer_id:
                    continue
                if direction and entry.direction != direction:
                    continue
                if success_only is not None and entry.success != success_only:
                    continue
                if query and query.lower() not in " ".join(entry.key_factors).lower():
                    continue
                
                results.append({
                    "entry_id": entry.entry_id,
                    "tier": t.value,
                    "layer_id": entry.layer_id,
                    "direction": entry.direction,
                    "mutation_type": entry.mutation_type,
                    "success": entry.success,
                    "score": entry.score,
                    "fitness_improvement": entry.fitness_improvement,
                    "generations": entry.generations,
                    "key_factors": entry.key_factors,
                    "importance": entry.importance,
                    "created_at": entry.created_at,
                    "access_count": entry.access_count,
                })
        
        # Sort by importance * recency
        results.sort(key=lambda x: x["importance"] * (1 + x["created_at"] / 1e12), reverse=True)
        return results[:max_results]
    
    # ==================== Tier Management ====================
    
    def _enforce_capacity(self, tier: MemoryTier):
        """Enforce tier capacity by evicting least important/oldest"""
        config = self.tier_config[tier]
        memories = self._memories[tier]
        
        while len(memories) > config["capacity"]:
            # Find least important + oldest entry
            victim_id = min(memories.keys(), 
                          key=lambda k: (memories[k].importance, memories[k].created_at))
            del memories[victim_id]
            self._stats["evictions"] += 1
    
    def auto_manage(self):
        """Auto-promote/demote based on access patterns and importance"""
        now = time.time()
        
        # Short-term -> Medium-term promotion
        self._check_promotion(MemoryTier.SHORT_TERM, MemoryTier.MEDIUM_TERM, now)
        
        # Medium-term -> Long-term promotion
        self._check_promotion(MemoryTier.MEDIUM_TERM, MemoryTier.LONG_TERM, now)
        
        # Demotion checks
        self._check_demotion(MemoryTier.MEDIUM_TERM, MemoryTier.SHORT_TERM, now)
        self._check_demotion(MemoryTier.LONG_TERM, MemoryTier.MEDIUM_TERM, now)
        
        # Sync to Minerva if needed
        self._maybe_sync_all()
    
    def _check_promotion(self, from_tier: MemoryTier, to_tier: MemoryTier, now: float):
        """Check and promote eligible entries"""
        config = self.tier_config[from_tier]
        threshold = config["promotion_threshold"]
        
        for entry_id, entry in list(self._memories[from_tier].items()):
            if (entry.importance >= threshold and 
                entry.access_count >= 3 and
                (now - entry.last_accessed) < config.get("ttl_seconds", 3600)):
                
                # Promote
                self._promote_entry(entry_id, from_tier, to_tier)
    
    def _check_demotion(self, from_tier: MemoryTier, to_tier: MemoryTier, now: float):
        """Demote stale entries"""
        config = self.tier_config[from_tier]
        max_inactive = config.get("max_age_before_demotion")
        
        if max_inactive is None:
            return
            
        for entry_id, entry in list(self._memories[from_tier].items()):
            if (now - entry.last_accessed) > max_inactive:
                self._demote_entry(entry_id, from_tier, to_tier)
    
    def _promote_entry(self, entry_id: str, from_tier: MemoryTier, to_tier: MemoryTier):
        """Promote entry to higher tier"""
        entry = self._memories[from_tier].pop(entry_id)
        entry.tier = to_tier
        entry.promoted_from = from_tier.value
        self._memories[to_tier][entry_id] = entry
        self._stats["promotions"] += 1
        
        # Persist promotion to Minerva
        self._maybe_persist_promotion(entry, from_tier, to_tier)
    
    def _demote_entry(self, entry_id: str, from_tier: MemoryTier, to_tier: MemoryTier):
        """Demote entry to lower tier"""
        entry = self._memories[from_tier].pop(entry_id)
        entry.tier = to_tier
        self._memories[to_tier][entry_id] = entry
        self._stats["demotions"] += 1
    
    # ==================== Minerva Persistence ====================
    
    def _maybe_persist(self, entry: EvolutionMemoryEntry):
        """Persist entry to Minerva if integration available"""
        if self._minerva and entry.tier != MemoryTier.SHORT_TERM:
            self._minerva.record_evolution_step(
                layer_id=entry.layer_id,
                direction=entry.direction,
                mutation_type=entry.mutation_type,
                input_state=entry.context.get("input_state", {}),
                output_state=entry.context.get("output_state", {}),
                success=entry.success,
                score=entry.score,
                fitness_improvement=entry.fitness_improvement,
                generations=entry.generations,
                metadata={
                    "memory_tier": entry.tier.value,
                    "entry_id": entry.entry_id,
                    "importance": entry.importance,
                    "access_count": entry.access_count,
                }
            )
    
    def _maybe_persist_promotion(self, entry: EvolutionMemoryEntry, from_tier: MemoryTier, to_tier: MemoryTier):
        """Record promotion event to Minerva"""
        if self._minerva:
            self._minerva.store_evolution_record(
                layer_id=entry.layer_id,
                direction=entry.direction,
                mutation_type=f"memory_promotion_{from_tier.value}_to_{to_tier.value}",
                input_state={"from_tier": from_tier.value, "entry_id": entry.entry_id},
                output_state={"to_tier": to_tier.value, "importance": entry.importance},
                success=True,
                score=entry.importance,
                fitness_improvement=0.0,
                generations=0,
            )
    
    def _maybe_sync_all(self):
        """Periodic full sync to Minerva"""
        if self._minerva and (time.time() - self._last_sync) > self._sync_interval:
            self._last_sync = time.time()
            # Could implement full sync here if needed
    
    # ==================== Stats & Management ====================
    
    def get_stats(self) -> Dict[str, Any]:
        """Get memory system statistics"""
        stats = self._stats.copy()
        stats["tiers"] = {}
        
        for tier in MemoryTier:
            entries = self._memories[tier]
            config = self.tier_config[tier]
            stats["tiers"][tier.value] = {
                "count": len(entries),
                "capacity": config["capacity"],
                "usage_pct": len(entries) / config["capacity"] * 100,
                "avg_importance": sum(e.importance for e in entries.values()) / len(entries) if entries else 0,
                "avg_access": sum(e.access_count for e in entries.values()) / len(entries) if entries else 0,
            }
        
        return stats
    
    def get_layer_memory_stats(self, layer_id: int) -> Dict[str, Any]:
        """Get memory stats for a specific layer"""
        layer_entries = []
        for tier in MemoryTier:
            for entry in self._memories[tier].values():
                if entry.layer_id == layer_id:
                    layer_entries.append(entry)
        
        if not layer_entries:
            return {"layer_id": layer_id, "total_entries": 0}
        
        success_count = sum(1 for e in layer_entries if e.success)
        total = len(layer_entries)
        
        return {
            "layer_id": layer_id,
            "total_entries": total,
            "by_tier": {
                t.value: sum(1 for e in layer_entries if e.tier == t)
                for t in MemoryTier
            },
            "success_rate": success_count / total,
            "avg_importance": sum(e.importance for e in layer_entries) / total,
            "avg_fitness_improvement": sum(e.fitness_improvement for e in layer_entries) / total,
            "directions": list(set(e.direction for e in layer_entries)),
            "mutation_types": list(set(e.mutation_type for e in layer_entries)),
        }
    
    def clear_tier(self, tier: MemoryTier):
        """Clear a specific tier"""
        self._memories[tier].clear()
    
    def clear_all(self):
        """Clear all tiers"""
        for tier in MemoryTier:
            self._memories[tier].clear()
    
    def export_layer_knowledge(self, layer_id: int) -> Dict[str, Any]:
        """Export structured knowledge for a layer (for LLM prompting)"""
        entries = []
        for tier in MemoryTier:
            for entry in self._memories[tier].values():
                if entry.layer_id == layer_id:
                    entries.append(entry)
        
        if not entries:
            return {"layer_id": layer_id, "knowledge": []}
        
        # Group by mutation type
        by_mutation = {}
        for e in entries:
            if e.mutation_type not in by_mutation:
                by_mutation[e.mutation_type] = {"success": [], "failure": []}
            by_mutation[e.mutation_type]["success" if e.success else "failure"].append({
                "direction": e.direction,
                "score": e.score,
                "improvement": e.fitness_improvement,
                "factors": e.key_factors,
            })
        
        # Build knowledge summary
        knowledge = []
        for mut_type, results in by_mutation.items():
            success = results["success"]
            failure = results["failure"]
            
            if success:
                best = max(success, key=lambda x: x["score"])
                knowledge.append({
                    "type": mut_type,
                    "recommendation": f"Use {best['direction']} direction with factors: {best['factors']}",
                    "confidence": best["score"],
                    "success_count": len(success),
                    "failure_count": len(failure),
                })
        
        return {
            "layer_id": layer_id,
            "total_experiments": len(entries),
            "knowledge": knowledge,
        }


# Convenience function
def create_evolution_memory(**kwargs) -> EvolutionMemory:
    return EvolutionMemory(**kwargs)
