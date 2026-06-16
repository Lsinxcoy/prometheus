"""
CIP Hermes + Minerva V2 Deep Integration Layer

Implements the fusion architecture from CIP Hermes v2.0 design doc §10:
- Stores evolution records as Minerva Episode nodes
- Semantic search over evolution history
- Evolution knowledge graph (DNA -> Candidate -> Variant -> Result)
- Success/failure pattern retrieval per layer
"""

from __future__ import annotations

import time
import json
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
from enum import Enum

# Import minerva and cip modules
from minerva import (
    get_store, get_hybrid_search, get_event_bus,
    Node, Edge, NodeType, EdgeType, Modality, 
    MemoryScope, MemoryLayer, Provenance,
    create_episode_node, generate_uuidv7
)
from minerva.vector import VectorBackend
MINERVA_AVAILABLE = True

from prometheus.cip.core.direction import DirectionType
from prometheus.cip.config.layers_config import get_layer_config
CIP_AVAILABLE = True


class EvolutionEventType(Enum):
    """Evolution-specific event types for Minerva event bus"""
    EVOLUTION_STARTED = "evolution.started"
    EVOLUTION_COMPLETED = "evolution.completed"
    EVOLUTION_FAILED = "evolution.failed"
    MUTATION_APPLIED = "mutation.applied"
    PROMOTION_DECIDED = "promotion.decided"
    LAYER_THRESHOLD_REACHED = "layer.threshold_reached"
    DIRECTION_CHANGED = "direction.changed"


@dataclass
class EvolutionRecord:
    """Complete evolution record for storage and retrieval"""
    record_id: str
    layer_id: int
    layer_name: str
    direction: str
    mutation_type: str
    input_state: Dict[str, Any]
    output_state: Dict[str, Any]
    success: bool
    score: float
    fitness_improvement: float
    generations: int
    timestamp: float
    metadata: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "record_id": self.record_id,
            "layer_id": self.layer_id,
            "layer_name": self.layer_name,
            "direction": self.direction,
            "mutation_type": self.mutation_type,
            "input_state": self.input_state,
            "output_state": self.output_state,
            "success": self.success,
            "score": self.score,
            "fitness_improvement": self.fitness_improvement,
            "generations": self.generations,
            "timestamp": self.timestamp,
            "metadata": self.metadata,
        }


class CIPMinervaIntegration:
    """
    Deep integration between CIP Hermes evolution system and Minerva V2 memory.
    
    Provides:
    1. Persistent evolution record storage (Episode nodes)
    2. Semantic search over evolution history (hybrid search)
    3. Evolution knowledge graph (nodes + edges)
    4. Success/failure pattern retrieval per layer
    5. Real-time event publishing to Minerva event bus
    """
    
    def __init__(self, 
                 minerva_endpoint: str = "local",
                 auto_publish_events: bool = True):
        if not MINERVA_AVAILABLE:
            raise RuntimeError("Minerva V2 not available. Install minerva-memory-v2.")
        if not CIP_AVAILABLE:
            raise RuntimeError("CIP Hermes not available.")
            
        self.store = get_store()
        self.search = get_hybrid_search()
        self.event_bus = get_event_bus()
        self.auto_publish_events = auto_publish_events
        
        # Register event handlers
        self._register_event_handlers()
        
    def _register_event_handlers(self):
        """Subscribe to CIP evolution events and forward to Minerva"""
        # This would be connected to CIP's internal event system
        pass
    
    # ==================== Core Storage Operations ====================
    
    def store_evolution_record(self, record: EvolutionRecord) -> str:
        """
        Store evolution record as Minerva Episode node.
        Returns the node ID.
        """
        # Create provenance
        provenance = Provenance(
            source="cip_evolution",
            agent_id="cip_hermes",
            project_id=f"layer_{record.layer_id}",
            confidence=1.0 if record.success else 0.5,
            extraction_method=record.mutation_type,
            model_version=record.direction,
        )
        
        # Prepare content for the episode
        content = json.dumps({
            "evolution_record": record.to_dict(),
            "summary": self._generate_summary(record),
        }, ensure_ascii=False)
        
        # Create episode node
        node = create_episode_node(
            content=content,
            summary=f"Evolution: {record.layer_name} - {record.direction} ({'success' if record.success else 'failed'})",
            scope=MemoryScope.GLOBAL,
            provenance=provenance,
            embedding=[0.0] * 1024,  # TODO: real embedding
            tags=[
                f"layer_{record.layer_id}",
                record.direction,
                record.mutation_type,
                "success" if record.success else "failure",
                "evolution"
            ],
        )
        
        self.store.insert_node(node)
        
        # Also create semantic nodes for success/failure patterns
        self._store_pattern_nodes(record, node.id)
        
        # Publish event
        if self.auto_publish_events:
            self._publish_evolution_event(record, node.id)
        
        return node.id.hex()
    
    def _generate_summary(self, record: EvolutionRecord) -> str:
        status = "✅" if record.success else "❌"
        return (
            f"{status} Layer {record.layer_name} ({record.direction}) | "
            f"Δ={record.fitness_improvement:+.3f} | "
            f"gens={record.generations} | "
            f"score={record.score:.3f}"
        )
    
    def _store_pattern_nodes(self, record: EvolutionRecord, episode_id: bytes):
        """Extract and store success/failure pattern nodes linked to episode"""
        pattern_type = "success_pattern" if record.success else "failure_pattern"
        
        pattern_node = create_episode_node(
            content=json.dumps({
                "pattern_type": pattern_type,
                "layer_id": record.layer_id,
                "direction": record.direction,
                "mutation_type": record.mutation_type,
                "key_factors": record.metadata.get("key_factors", []),
                "source_episode": episode_id.hex(),
            }, ensure_ascii=False),
            summary=f"{pattern_type}: {record.layer_name} - {record.direction}",
            scope=MemoryScope.GLOBAL,
            provenance=Provenance(
                source="cip_pattern_extraction",
                project_id=f"layer_{record.layer_id}",
                confidence=0.9 if record.success else 0.7,
                extraction_method=pattern_type,
                model_version=record.direction,
            ),
            embedding=[0.0] * 1024,
            tags=[pattern_type, f"layer_{record.layer_id}", record.direction],
        )
        
        pattern_id = self.store.insert_node(pattern_node).id
        
        # Link pattern to episode
        self.store.insert_edge(Edge(
            id=generate_uuidv7(),
            src_id=episode_id,
            dst_id=pattern_id,
            type=EdgeType.DERIVED_FROM,
            provenance=Provenance(source="cip_pattern_link"),
        ))
    
    def _publish_evolution_event(self, record: EvolutionRecord, node_id: bytes):
        """Publish evolution event to Minerva event bus"""
        event_type = (
            EvolutionEventType.EVOLUTION_COMPLETED if record.success 
            else EvolutionEventType.EVOLUTION_FAILED
        )
        
        from minerva.events import Event
        event = Event(
            type=event_type,
            source="cip_hermes",
            payload={
                "record_id": record.record_id,
                "node_id": node_id.hex(),
                "layer_id": record.layer_id,
                "direction": record.direction,
                "success": record.success,
                "score": record.score,
            }
        )
        self.event_bus.publish(event)
    
    # ==================== Retrieval Operations ====================
    
    def search_evolution_history(
        self, 
        query: str, 
        layer_id: Optional[int] = None,
        direction: Optional[str] = None,
        success_only: Optional[bool] = None,
        k: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Semantic search over evolution history using Minerva hybrid search.
        Note: FTS layer filtering has schema limitation, so we filter post-search.
        FTS5 column prefix syntax (column:value) is avoided by using base query.
        """
        # Build query for vector search (with filters)
        search_query = query
        if layer_id is not None:
            search_query += f" layer:{layer_id}"
        if direction:
            search_query += f" direction:{direction}"
        if success_only is not None:
            search_query += f" {'success' if success_only else 'failure'}"
        
        # For hybrid search, use base query to avoid FTS5 column prefix syntax issues
        # FTS5 interprets "layer:1" as "search column 'layer' for value '1'"
        safe_query = query  # Base query without filter syntax for FTS
        
        # Use Minerva hybrid search with larger k for post-filtering
        results = self.search.search(
            query_text=query,  # Use vector-friendly query (with filters)
            query_embedding=[0.0] * 1024,  # TODO: real embedding
            k=k * 3
        )
        
        # Post-filter by layer, direction, success
        filtered = []
        layer_str = f"layer_{layer_id}" if layer_id is not None else None
        for r in results:
            match = True
            # Get tags from node (handles both old malformed and new correct format)
            raw_tags = r.node.tags or []
            # Normalize tags: handle both JSON string list and proper list
            normalized_tags = []
            for tag in raw_tags:
                # Handle malformed tags from old format: '["tag1", "tag2"]' -> split by comma and clean
                if isinstance(tag, str):
                    # Clean up malformed tags from split JSON: '["tag1", "tag2"]'
                    cleaned = tag.strip().strip('[]"')
                    if cleaned:
                        normalized_tags.append(cleaned)
                else:
                    normalized_tags.append(str(tag))
            
            if layer_id is not None and layer_str not in normalized_tags:
                match = False
            if direction and direction not in normalized_tags:
                match = False
            if success_only is not None:
                success_tag = "success" if success_only else "failure"
                if success_tag not in normalized_tags:
                    match = False
            
            if match:
                filtered.append(r)
        
        results = filtered[:k]

        return [
            {
                "node_id": r.node.id.hex(),
                "score": r.score,
                "rank": r.rank,
                "summary": self._extract_summary(r.node),
            }
            for r in results
        ]
        
        return [
            {
                "node_id": r.node.id.hex(),
                "score": r.score,
                "rank": r.rank,
                "summary": self._extract_summary(r.node),
            }
            for r in results
        ]
    
    def _extract_summary(self, node: Node) -> str:
        import msgpack
        payload = msgpack.unpackb(node.payload, raw=False)
        return payload.get("summary", "")[:200]
    
    def get_success_patterns(self, layer_id: int, k: int = 20) -> List[Dict[str, Any]]:
        """Get success patterns for a specific layer"""
        return self.search_evolution_history(
            query="success pattern",
            layer_id=layer_id,
            success_only=True,
            k=k
        )
    
    def get_failure_patterns(self, layer_id: int, k: int = 20) -> List[Dict[str, Any]]:
        """Get failure patterns for a specific layer"""
        return self.search_evolution_history(
            query="failure pattern",
            layer_id=layer_id,
            success_only=False,
            k=k
        )
    
    def get_evolution_graph(self, layer_id: Optional[int] = None) -> Dict[str, Any]:
        """
        Build evolution knowledge graph from Minerva nodes/edges.
        Returns nodes and edges for visualization.
        """
        # Query nodes
        filters = {}
        if layer_id is not None:
            filters["layer_id"] = layer_id
        
        nodes = self.store.query_nodes(
            limit=500,
            **filters
        )
        
        edges = self.store.get_edges(limit=1000)
        
        return {
            "nodes": [
                {
                    "id": n.id.hex(),
                    "type": n.type.value,
                    "layer": n.layer.value,
                    "scope": n.scope.value,
                    "importance": n.importance,
                }
                for n in nodes
            ],
            "edges": [
                {
                    "src": e.src_id.hex(),
                    "dst": e.dst_id.hex(),
                    "type": e.type.value,
                    "weight": e.weight,
                }
                for e in edges
            ],
        }
    
    def get_layer_evolution_stats(self, layer_id: int) -> Dict[str, Any]:
        """Get comprehensive evolution statistics for a layer"""
        success_patterns = self.get_success_patterns(layer_id)
        failure_patterns = self.get_failure_patterns(layer_id)
        
        layer_config = None
        if CIP_AVAILABLE:
            layer_config = get_layer_config(layer_id)
        
        return {
            "layer_id": layer_id,
            "layer_name": layer_config.name if layer_config else f"Layer_{layer_id}",
            "success_count": len(success_patterns),
            "failure_count": len(failure_patterns),
            "success_rate": len(success_patterns) / max(len(success_patterns) + len(failure_patterns), 1),
            "recent_successes": success_patterns[:5],
            "recent_failures": failure_patterns[:5],
            "layer_config": layer_config.parameters if layer_config else {},
        }
    
    # ==================== CIP Integration Helpers ====================
    
    def record_evolution_step(
        self,
        layer_id: int,
        direction: str,
        mutation_type: str,
        input_state: Dict,
        output_state: Dict,
        success: bool,
        score: float,
        fitness_improvement: float,
        generations: int,
        metadata: Dict = None,
    ) -> str:
        """Convenience method for CIP to record an evolution step"""
        layer_config = get_layer_config(layer_id) if CIP_AVAILABLE else None
        
        record = EvolutionRecord(
            record_id=f"evo_{int(time.time() * 1000)}",
            layer_id=layer_id,
            layer_name=layer_config.name if layer_config else f"Layer_{layer_id}",
            direction=direction,
            mutation_type=mutation_type,
            input_state=input_state,
            output_state=output_state,
            success=success,
            score=score,
            fitness_improvement=fitness_improvement,
            generations=generations,
            timestamp=time.time(),
            metadata=metadata or {},
        )
        
        return self.store_evolution_record(record)
    
    def check_layer_promotion_ready(self, layer_id: int, threshold: float = 0.7) -> bool:
        """Check if layer has enough successful evolutions for promotion"""
        stats = self.get_layer_evolution_stats(layer_id)
        return stats["success_rate"] >= threshold and stats["success_count"] >= 3
    
    def get_cross_layer_insights(self) -> List[Dict[str, Any]]:
        """Get insights across all layers"""
        insights = []
        for layer_id in range(12):
            stats = self.get_layer_evolution_stats(layer_id)
            if stats["success_count"] > 0:
                insight = {
                    "layer_id": layer_id,
                    "insight": f"Layer {stats['layer_name']}: {stats['success_rate']*100:.0f}% success rate",
                    "recommendation": self._generate_recommendation(stats),
                }
                insights.append(insight)
        return insights
    
    def _generate_recommendation(self, stats: Dict) -> str:
        if stats["success_rate"] < 0.3:
            return "Consider lateral direction or parameter adjustment"
        elif stats["success_rate"] > 0.7:
            return "Ready for meta-evolution or deeper optimization"
        else:
            return "Continue forward direction with current parameters"


# Convenience function
def create_cip_minerva_integration() -> CIPMinervaIntegration:
    """Factory function to create integration instance"""
    return CIPMinervaIntegration()
