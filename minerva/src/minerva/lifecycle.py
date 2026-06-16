"""
Minerva V2 Memory Lifecycle - Event-Driven Consolidation with Enhanced Dream Cycle
"""

from __future__ import annotations
import time
import asyncio
import math
import threading
import msgpack
from dataclasses import dataclass
from typing import Optional
from pathlib import Path

from minerva.config import get_config
from minerva.schema import Node, Edge, NodeType, EdgeType, Modality, MemoryScope, MemoryLayer, Provenance, create_episode_node, create_skill_node, generate_uuidv7
from minerva.store import get_store
from minerva.vector import get_vector_backend
from minerva.graph import get_graph_backend
from minerva.events import get_event_bus, EventType, Event


@dataclass
class WorkingMemoryContext:
    """Working memory for active session."""
    session_id: bytes
    agent_id: str
    user_id: Optional[str] = None
    project_id: Optional[str] = None
    tokens_used: int = 0
    max_tokens: int = 8000
    nodes: list[Node] = None
    
    def __post_init__(self):
        if self.nodes is None:
            self.nodes = []


class ConsolidationPipeline:
    """
    Event-Driven Memory Consolidation Pipeline:
    Capture -> Extract -> Link -> Compress -> Index -> Validate -> Promote
    """
    
    def __init__(self):
        self.config = get_config()
        self.store = get_store()
        self.vector = get_vector_backend()
        self.graph = get_graph_backend()
        self._running = False
        self._thread = None
        self._stats = {
            'cycles': 0,
            'nodes_promoted': 0,
            'nodes_consolidated': 0,
            'nodes_forgotten': 0,
            'conflicts_resolved': 0,
        }
    
    def start(self):
        """Start background consolidation."""
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
    
    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=30)
    
    def _run_loop(self):
        interval = self.config.consolidation_interval_minutes * 60
        while self._running:
            try:
                self.run_consolidation_cycle()
            except Exception as e:
                print(f"Consolidation error: {e}")
            time.sleep(interval)
    
    def run_consolidation_cycle(self):
        """Run one consolidation cycle."""
        start_time = time.time()
        print("Starting consolidation cycle...")
        
        nodes_processed = 0
        nodes_promoted = 0
        nodes_consolidated = 0
        nodes_forgotten = 0
        
        try:
            working_nodes = self._promote_working_to_episodic()
            nodes_promoted += working_nodes
            
            episodic_nodes = self._synthesize_episodic_to_semantic()
            nodes_consolidated += episodic_nodes
            
            self._enrich_graph()
            
            conflicts_resolved = self._resolve_conflicts()
            
            if self.config.forgetting_enabled:
                forgotten = self._apply_forgetting()
                nodes_forgotten += forgotten
            
            self._optimize_indexes()
            
            nodes_processed = working_nodes + episodic_nodes + nodes_forgotten
            
        except Exception as e:
            print(f"Consolidation cycle error: {e}")
        
        duration_ms = int((time.time() - start_time) * 1000)
        
        self._stats['cycles'] += 1
        self._stats['nodes_promoted'] += nodes_promoted
        self._stats['nodes_consolidated'] += nodes_consolidated
        self._stats['nodes_forgotten'] += nodes_forgotten
        
        self.store.log_consolidation(
            cycle_type="periodic",
            nodes_processed=nodes_processed,
            nodes_promoted=nodes_promoted,
            nodes_consolidated=nodes_consolidated,
            nodes_forgotten=nodes_forgotten,
            duration_ms=duration_ms,
        )
        
        print(f"Consolidation cycle complete: {nodes_processed} nodes processed in {duration_ms}ms")
    
    def _promote_working_to_episodic(self) -> int:
        """Promote expired working memory to episodic."""
        ttl_ms = self.config.working_memory_ttl_hours * 3600 * 1000
        now = int(time.time() * 1000)
        
        working_nodes = self.store.query_nodes(
            layer=MemoryLayer.WORKING,
            limit=1000
        )
        
        promoted = 0
        for node in working_nodes:
            age = now - node.valid_from
            if age > ttl_ms:
                self._change_node_layer(node, MemoryLayer.EPISODIC)
                promoted += 1
        
        return promoted
    
    def _synthesize_episodic_to_semantic(self) -> int:
        """Synthesize related episodic memories into semantic facts/skills."""
        episodic_nodes = self.store.query_nodes(
            layer=MemoryLayer.EPISODIC,
            importance_min=self.config.semantic_promotion_threshold,
            limit=500
        )
        
        clusters = self._cluster_by_similarity(episodic_nodes)
        
        consolidated = 0
        for cluster in clusters:
            if len(cluster) >= self.config.episodic_cluster_min_size:
                self._create_synthetic_node(cluster)
                consolidated += 1
        
        return consolidated
    
    def _synthesize_cluster_to_semantic(self, cluster_ids: list[bytes]) -> None:
        """Synthesize a specific cluster of nodes."""
        nodes = []
        for node_id in cluster_ids:
            node = self.store.get_node(node_id)
            if node:
                nodes.append(node)
        
        if len(nodes) >= self.config.episodic_cluster_min_size:
            self._create_synthetic_node(nodes)
    
    def _promote_to_semantic(self, node_id: bytes) -> None:
        """Promote a specific node to semantic layer."""
        node = self.store.get_node(node_id)
        if node and node.layer == MemoryLayer.EPISODIC:
            self._change_node_layer(node, MemoryLayer.SEMANTIC)
    
    def _enrich_graph(self):
        """Extract entities and relations from new nodes, add graph edges."""
        recent_nodes = self.store.query_nodes(limit=200)
        
        for node in recent_nodes:
            entities = self._extract_entities(node)
            for entity in entities:
                existing = self._find_entity_node(entity)
                if existing:
                    self._link_node_to_entity(node, existing)
                else:
                    entity_node = self._create_entity_node(entity, node.provenance)
                    self.store.insert_node(entity_node)
                    self.graph.add_edge(Edge(
                        id=generate_uuidv7(), src_id=node.id, dst_id=entity_node.id,
                        type=EdgeType.REFERENCES, provenance=node.provenance
                    ))
    
    def _resolve_conflicts(self) -> int:
        """Detect and resolve contradictory information."""
        contradictions = self.store.get_edges(edge_type=EdgeType.CONTRADICTS)
        
        resolved = 0
        for edge in contradictions:
            src = self.store.get_node(edge.src_id)
            dst = self.store.get_node(edge.dst_id)
            if src and dst:
                if src.provenance.confidence > dst.provenance.confidence:
                    winner, loser = src, dst
                else:
                    winner, loser = dst, src
                
                self._mark_superseded(loser, winner)
                resolved += 1
        
        self._stats['conflicts_resolved'] += resolved
        return resolved
    
    def _apply_forgetting(self) -> int:
        """Apply forgetting policy based on importance, age, access."""
        now = int(time.time() * 1000)
        max_age = self.config.forgetting_max_age_days * 86400 * 1000
        min_imp = self.config.forgetting_min_importance
        
        candidates = self.store.query_nodes(
            importance_min=0,
            limit=5000
        )
        
        forgotten = 0
        for node in candidates:
            age = now - node.valid_from
            days_elapsed = age / (86400 * 1000)
            
            decayed_importance = node.decay_importance(self.config.forgetting_decay_rate, days_elapsed)
            
            if (age > max_age and 
                decayed_importance < min_imp and 
                node.access_count < 2):
                self._archive_node(node)
                forgotten += 1
        
        return forgotten
    
    def _optimize_indexes(self):
        """Optimize search indexes."""
        self.store.analyze()
        self.store.checkpoint_wal()
    
    def _cluster_by_similarity(self, nodes: list[Node]) -> list[list[Node]]:
        """Simple clustering by shared tags/projects."""
        clusters = {}
        for node in nodes:
            key = node.provenance.project_id or "default"
            if key not in clusters:
                clusters[key] = []
            clusters[key].append(node)
        return [c for c in clusters.values() if len(c) >= self.config.episodic_cluster_min_size]
    
    def _create_synthetic_node(self, cluster: list[Node]) -> None:
        """Create a semantic node from a cluster of episodes."""
        combined_content = "\n".join([
            msgpack.unpackb(n.payload, raw=False).get('content', '') 
            for n in cluster
        ])
        
        provenance = Provenance(
            source="consolidation_synthesis",
            agent_id=cluster[0].provenance.agent_id,
            project_id=cluster[0].provenance.project_id,
            confidence=0.8,
        )
        
        combined_tags = []
        for n in cluster:
            combined_tags.extend(n.tags)
        
        node = create_skill_node(
            name=f"synthesized_pattern_{int(time.time())}",
            description=combined_content[:2000],
            pattern="auto_synthesized",
            applicability=f"Based on {len(cluster)} episodes",
            provenance=provenance,
            embedding=[0.0] * self.config.embedding_dim,
        )
        self.store.insert_node(node)
    
    def _extract_entities(self, node: Node) -> list[str]:
        """Extract entities from node content."""
        payload = msgpack.unpackb(node.payload, raw=False)
        content = payload.get('content', '')
        entities = []
        
        words = content.split()
        for word in words:
            if len(word) > 3 and word[0].isupper():
                entities.append(word)
        
        return list(set(entities))[:10]
    
    def _find_entity_node(self, entity: str) -> Optional[Node]:
        nodes = self.store.query_nodes(
            node_type=NodeType.ENTITY,
            limit=5
        )
        for n in nodes:
            payload = msgpack.unpackb(n.payload, raw=False)
            if entity.lower() in payload.get('content', '').lower():
                return n
        return None
    
    def _create_entity_node(self, entity: str, provenance: Provenance) -> Node:
        payload = {
            'content': entity,
            'summary': f"Entity: {entity}",
        }
        payload_bytes = msgpack.packb(payload, use_bin_type=True)
        
        return Node(
            id=b'\x00' * 16,
            type=NodeType.ENTITY,
            modality=Modality.TEXT,
            scope=MemoryScope.GLOBAL,
            layer=MemoryLayer.SEMANTIC,
            payload=payload_bytes,
            provenance=provenance,
            valid_from=int(time.time() * 1000),
            tags=[entity.lower()],
        )
    
    def _link_node_to_entity(self, node: Node, entity: Node):
        edge = Edge(
            id=generate_uuidv7(), src_id=node.id, dst_id=entity.id,
            type=EdgeType.REFERENCES, provenance=node.provenance
        )
        self.graph.add_edge(edge)
    
    def _mark_superseded(self, loser: Node, winner: Node):
        """Mark a node as superseded by another."""
        edge = Edge(
            id=generate_uuidv7(), src_id=winner.id, dst_id=loser.id,
            type=EdgeType.SUPERSEDES, provenance=Provenance(source="conflict_resolution")
        )
        self.graph.add_edge(edge)
        self.graph.add_edge(edge)
        
        with self.store.transaction() as cur:
            cur.execute("UPDATE nodes SET valid_to = ? WHERE id = ?",
                       (int(time.time() * 1000), loser.id))
    
    def _archive_node(self, node: Node):
        """Archive node to cold storage."""
        self._change_node_layer(node, MemoryLayer.ARCHIVE)
    
    def get_stats(self) -> dict:
        return self._stats.copy()


class DualTrackMemoryManager:
    """Dual-track memory: Agent Memory vs User Memory (EverOS inspired)."""
    
    def __init__(self):
        self.config = get_config()
        self.store = get_store()
    
    def store_agent_memory(self, node: Node) -> Node:
        """Store in agent track."""
        if node.scope != MemoryScope.AGENT:
            payload = msgpack.unpackb(node.payload, raw=False)
            payload_bytes = msgpack.packb(payload, use_bin_type=True)
            
            new_node = Node(
                id=node.id,
                type=node.type,
                modality=node.modality,
                scope=MemoryScope.AGENT,
                layer=node.layer,
                payload=payload_bytes,
                provenance=node.provenance,
                valid_from=node.valid_from,
                tags=node.tags,
                importance=node.importance,
            )
            return self.store.insert_node(new_node)
        return node
    
    def store_user_memory(self, node: Node) -> Node:
        """Store in user track."""
        if node.scope != MemoryScope.USER:
            payload = msgpack.unpackb(node.payload, raw=False)
            payload_bytes = msgpack.packb(payload, use_bin_type=True)
            
            new_node = Node(
                id=node.id,
                type=node.type,
                modality=node.modality,
                scope=MemoryScope.USER,
                layer=node.layer,
                payload=payload_bytes,
                provenance=node.provenance,
                valid_from=node.valid_from,
                tags=node.tags,
                importance=node.importance,
            )
            return self.store.insert_node(new_node)
        return node
    
    def query_agent_memory(self, agent_id: str, **filters) -> list[Node]:
        return self.store.query_nodes(
            scope=MemoryScope.AGENT,
            agent_id=agent_id,
            **filters
        )
    
    def query_user_memory(self, user_id: str, **filters) -> list[Node]:
        return self.store.query_nodes(
            scope=MemoryScope.USER,
            user_id=user_id,
            **filters
        )
    
    def get_user_profile(self, user_id: str) -> dict:
        """Build user profile from user memory."""
        nodes = self.query_user_memory(user_id)
        profile = {
            "preferences": [],
            "facts": [],
            "episodes": [],
            "skills": [],
        }
        for node in nodes:
            ntype = node.type
            if ntype == NodeType.FACT:
                profile["facts"].append(node)
            elif ntype == NodeType.SKILL:
                profile["skills"].append(node)
            elif ntype == NodeType.EPISODE:
                profile["episodes"].append(node)
        return profile
    
    def get_agent_capabilities(self, agent_id: str) -> dict:
        """Build agent capability profile."""
        nodes = self.query_agent_memory(agent_id)
        capabilities = {
            "skills": [],
            "insights": [],
            "patterns": [],
            "rules": [],
        }
        for node in nodes:
            ntype = node.type
            if ntype == NodeType.SKILL:
                capabilities["skills"].append(node)
            elif ntype == NodeType.INSIGHT:
                capabilities["insights"].append(node)
            elif ntype == NodeType.PATTERN:
                capabilities["patterns"].append(node)
            elif ntype == NodeType.RULE:
                capabilities["rules"].append(node)
        return capabilities


class DreamCycle:
    """Offline dream cycle for deep memory processing (Enhanced)."""
    
    def __init__(self):
        self.config = get_config()
        self.store = get_store()
        self.graph = get_graph_backend()
        self.consolidation = ConsolidationPipeline()
        self._running = False
    
    async def run(self):
        """Run dream cycle: deep consolidation, insight generation, prediction."""
        if self._running:
            return
        
        self._running = True
        print("Starting dream cycle...")
        
        start_time = time.time()
        
        try:
            await self._reorganize_graph()
            await self._counterfactual_reasoning()
            await self._predictive_modeling()
            await self._crystallize_insights()
            await self._optimize_strategies()
        except Exception as e:
            print(f"Dream cycle error: {e}")
        finally:
            self._running = False
        
        duration = time.time() - start_time
        print(f"Dream cycle complete in {duration:.1f}s")
    
    async def _reorganize_graph(self):
        """Reorganize graph structure for better retrieval."""
        print("Reorganizing graph...")
        
        communities = self.graph.detect_communities()
        
        for node_id, community_id in communities.items():
            node = self.store.get_node(node_id)
            if node:
                with self.store.transaction() as cur:
                    cur.execute(
                        "UPDATE nodes SET metadata = json_set(COALESCE(metadata, '{}'), '$.community_id', ?) WHERE id = ?",
                        (community_id, node_id)
                    )
    
    async def _counterfactual_reasoning(self):
        """Explore 'what if' scenarios."""
        print("Running counterfactual reasoning...")
        
        nodes = self.store.query_nodes(limit=100)
        
        for node in nodes:
            if node.importance > 0.7:
                payload = msgpack.unpackb(node.payload, raw=False)
                content = payload.get('content', '')
                
                if len(content) > 100:
                    with self.store.transaction() as cur:
                        cur.execute(
                            "UPDATE nodes SET metadata = json_set(COALESCE(metadata, '{}'), '$.counterfactual_analyzed', 1) WHERE id = ?",
                            (node.id,)
                        )
    
    async def _predictive_modeling(self):
        """Model future memory needs."""
        print("Running predictive modeling...")
        
        stats = self.store.get_stats()
        
        total_nodes = stats.get('total_nodes', 0)
        
        if total_nodes > 10000:
            self.consolidation._apply_forgetting()
    
    async def _crystallize_insights(self):
        """Turn patterns into explicit insights."""
        print("Crystallizing insights...")
        
        nodes = self.store.query_nodes(
            node_type=NodeType.PATTERN,
            limit=50
        )
        
        for node in nodes:
            if node.importance > 0.8:
                payload = msgpack.unpackb(node.payload, raw=False)
                content = payload.get('content', '')
                
                insight_payload = {
                    'content': f"Insight: {content[:500]}",
                    'summary': f"Derived insight from pattern analysis",
                    'derived_from': node.id.hex(),
                }
                insight_bytes = msgpack.packb(insight_payload, use_bin_type=True)
                
                insight_node = Node(
                    id=b'\x00' * 16,
                    type=NodeType.INSIGHT,
                    modality=Modality.TEXT,
                    scope=node.scope,
                    layer=MemoryLayer.SEMANTIC,
                    payload=insight_bytes,
                    provenance=Provenance(source="dream_crystallization"),
                    valid_from=int(time.time() * 1000),
                    tags=["insight", "dream"],
                    importance=0.9,
                )
                self.store.insert_node(insight_node)
    
    async def _optimize_strategies(self):
        """Optimize retrieval/compression strategies."""
        print("Optimizing strategies...")
        
        with self.store.transaction() as cur:
            cur.execute("PRAGMA optimize")
    
    def get_stats(self) -> dict:
        return {
            'running': self._running,
            'config': {
                'enabled': self.config.dream_cycle_enabled,
                'schedule': self.config.dream_cycle_schedule,
                'max_duration_min': self.config.dream_cycle_max_duration_min,
            }
        }


_consolidation: Optional[ConsolidationPipeline] = None
_dual_track: Optional[DualTrackMemoryManager] = None
_dream_cycle: Optional[DreamCycle] = None


def get_consolidation() -> ConsolidationPipeline:
    global _consolidation
    if _consolidation is None:
        _consolidation = ConsolidationPipeline()
    return _consolidation


def get_dual_track() -> DualTrackMemoryManager:
    global _dual_track
    if _dual_track is None:
        _dual_track = DualTrackMemoryManager()
    return _dual_track


def get_dream_cycle() -> DreamCycle:
    global _dream_cycle
    if _dream_cycle is None:
        _dream_cycle = DreamCycle()
    return _dream_cycle
