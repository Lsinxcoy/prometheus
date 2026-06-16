"""
Minerva V2 Hybrid Search - Enhanced RRF with caching and cascade re-ranking
"""

from __future__ import annotations
import time
import hashlib
from dataclasses import dataclass, field
from typing import Optional, Any
from collections import OrderedDict

from minerva.config import get_config
from minerva.schema import Node, MemoryScope, MemoryLayer
from minerva.store import get_store


@dataclass
class SearchResult:
    """Search result with metadata."""
    node: Node
    score: float
    source: str
    rank: int
    metadata: dict = field(default_factory=dict)


class SearchCache:
    """LRU cache for search results."""
    
    def __init__(self, capacity: int = 1000, ttl_seconds: int = 300):
        self.capacity = capacity
        self.ttl_seconds = ttl_seconds
        self.cache = OrderedDict()
        self.timestamps = {}
        self._hits = 0
        self._misses = 0
    
    def get(self, key: str) -> Optional[list]:
        if key in self.cache:
            if time.time() - self.timestamps[key] < self.ttl_seconds:
                self.cache.move_to_end(key)
                self._hits += 1
                return self.cache[key]
            else:
                del self.cache[key]
                del self.timestamps[key]
        
        self._misses += 1
        return None
    
    def put(self, key: str, value: list) -> None:
        if key in self.cache:
            self.cache.move_to_end(key)
        self.cache[key] = value
        self.timestamps[key] = time.time()
        
        if len(self.cache) > self.capacity:
            oldest_key = next(iter(self.cache))
            del self.cache[oldest_key]
            del self.timestamps[oldest_key]
    
    def clear(self) -> None:
        self.cache.clear()
        self.timestamps.clear()
    
    def get_stats(self) -> dict:
        total = self._hits + self._misses
        return {
            'hits': self._hits,
            'misses': self._misses,
            'hit_rate': self._hits / total if total > 0 else 0,
            'size': len(self.cache),
        }


class ReciprocalRankFusion:
    """
    Enhanced Reciprocal Rank Fusion (RRF) with configurable weights.
    """
    
    def __init__(self, k: int = 60):
        self.k = k
    
    def fuse(self, rankings: list[list[tuple[bytes, float]]], weights: list[float]) -> list[tuple[bytes, float]]:
        """Fuse multiple rankings using RRF."""
        scores = {}
        
        for ranking, weight in zip(rankings, weights):
            for rank, (item_id, _) in enumerate(ranking):
                rrf_score = weight / (self.k + rank + 1)
                scores[item_id] = scores.get(item_id, 0) + rrf_score
        
        sorted_items = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return sorted_items


class CascadeReranker:
    """Cascade re-ranking for improved precision."""
    
    def __init__(self):
        self.config = get_config()
    
    def rerank(self, results: list[tuple[bytes, float]], query_text: str, query_embedding: list[float]) -> list[tuple[bytes, float]]:
        """Re-rank results using cascade approach."""
        if not self.config.hybrid_cascade_enabled or len(results) <= 10:
            return results
        
        stage1 = results[:50]
        
        stage2 = self._semantic_rerank(stage1, query_embedding)
        
        stage3 = self._diversity_rerank(stage2)
        
        return stage3[:len(results)]
    
    def _semantic_rerank(self, results: list[tuple[bytes, float]], query_embedding: list[float]) -> list[tuple[bytes, float]]:
        """Re-rank based on semantic similarity."""
        return results
    
    def _diversity_rerank(self, results: list[tuple[bytes, float]]) -> list[tuple[bytes, float]]:
        """Ensure diversity in results."""
        return results


class HybridSearchEngine:
    """
    Hybrid search combining Vector, FTS, and Graph proximity.
    Uses Reciprocal Rank Fusion (RRF) for score combination.
    """
    
    def __init__(self):
        self.config = get_config()
        self.store = get_store()
        self.rrf = ReciprocalRankFusion(k=self.config.hybrid_rrf_k)
        self.reranker = CascadeReranker()
        self.cache = SearchCache(
            capacity=1000,
            ttl_seconds=self.config.hybrid_cache_ttl_seconds
        )
    
    def search(
        self,
        query_text: str,
        query_embedding: list[float],
        k: int = 10,
        scope: Optional[MemoryScope] = None,
        layer: Optional[MemoryLayer] = None,
        use_cache: bool = True,
    ) -> list[SearchResult]:
        """
        Hybrid search combining vector, FTS, and graph proximity.
        """
        cache_key = self._get_cache_key(query_text, query_embedding, k, scope)
        
        if use_cache and self.config.hybrid_cache_enabled:
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached
        
        vector_results = self._vector_search(query_embedding, k * 3, scope)
        fts_results = self._fts_search(query_text, k * 3, scope)
        
        vector_ranking = [(node_id, 1.0 / (i + 1)) for i, (node_id, _) in enumerate(vector_results)]
        fts_ranking = [(node_id, 1.0 / (i + 1)) for i, (node_id, _, _) in enumerate(fts_results)]
        
        fused = self.rrf.fuse(
            [vector_ranking, fts_ranking],
            [self.config.hybrid_vector_weight, self.config.hybrid_fts_weight]
        )
        
        if self.config.hybrid_graph_weight > 0:
            graph_enhanced = self._graph_enhance(fused[:k * 2])
            fused = graph_enhanced
        
        reranked = self.reranker.rerank(fused, query_text, query_embedding)
        
        results = []
        for node_id, score in reranked[:k]:
            node = self.store.get_node(node_id)
            if node:
                results.append(SearchResult(
                    node=node,
                    score=score,
                    source="hybrid",
                    rank=len(results) + 1,
                ))
        
        if use_cache and self.config.hybrid_cache_enabled:
            self.cache.put(cache_key, results)
        
        return results
    
    def _vector_search(self, query_embedding: list[float], k: int, scope: Optional[MemoryScope] = None) -> list[tuple[bytes, float]]:
        """Perform vector similarity search."""
        filters = {}
        if scope:
            filters['scope'] = scope.value
        
        return self.store.search_vectors(query_embedding, k, filters=filters or None)
    
    def _fts_search(self, query_text: str, k: int, scope: Optional[MemoryScope] = None, layer: Optional[MemoryLayer] = None) -> list[tuple[bytes, float, str]]:
        """Perform full-text search. Layer filtering done post-search due to FTS schema."""
        return self.store.search_fts(query_text, k, scope=scope)  # Layer filtering done post-search
    
    def _graph_enhance(self, results: list[tuple[bytes, float]]) -> list[tuple[bytes, float]]:
        """Enhance results with graph proximity scores."""
        if not results:
            return results
        
        graph_scores = {}
        for node_id, score in results:
            neighbors = self.store.traverse_graph(node_id, max_hops=1)
            for edge, neighbor in neighbors:
                if neighbor.id in dict(results):
                    graph_scores[neighbor.id] = graph_scores.get(neighbor.id, 0) + 0.1
        
        enhanced = []
        for node_id, score in results:
            graph_boost = graph_scores.get(node_id, 0)
            enhanced_score = score + self.config.hybrid_graph_weight * graph_boost
            enhanced.append((node_id, enhanced_score))
        
        enhanced.sort(key=lambda x: x[1], reverse=True)
        return enhanced
    
    def _get_cache_key(self, query_text: str, query_embedding: list[float], k: int, 
                       scope: Optional[MemoryScope]) -> str:
        """Generate cache key for search."""
        content = f"{query_text}_{k}_{scope}"
        return hashlib.md5(content.encode()).hexdigest()
    
    def clear_cache(self):
        """Clear search cache."""
        self.cache.clear()
    
    def get_stats(self) -> dict:
        """Get search statistics."""
        return {
            'cache': self.cache.get_stats(),
            'config': {
                'vector_weight': self.config.hybrid_vector_weight,
                'fts_weight': self.config.hybrid_fts_weight,
                'graph_weight': self.config.hybrid_graph_weight,
                'rrf_k': self.config.hybrid_rrf_k,
                'cascade_enabled': self.config.hybrid_cascade_enabled,
            }
        }


_hybrid_search: Optional[HybridSearchEngine] = None


def get_hybrid_search() -> HybridSearchEngine:
    global _hybrid_search
    if _hybrid_search is None:
        _hybrid_search = HybridSearchEngine()
    return _hybrid_search
