"""
Tests for Minerva V2 Core
"""

import pytest
import time
import tempfile
from pathlib import Path

from minerva.config import MinervaConfig
from minerva.schema import (
    Node, Edge, NodeType, EdgeType, Modality, MemoryScope, MemoryLayer,
    Provenance, generate_uuidv7, compute_checksum,
    create_episode_node, create_skill_node
)


@pytest.fixture
def temp_config(tmp_path):
    """Create temporary config for testing."""
    config = MinervaConfig(
        data_dir=tmp_path,
        embedding_dim=128,
    )
    return config


@pytest.fixture
def sample_provenance():
    """Create sample provenance."""
    return Provenance(
        source="test",
        agent_id="test_agent",
        session_id="test_session",
        confidence=0.9,
    )


class TestSchema:
    """Test schema definitions."""
    
    def test_generate_uuidv7(self):
        """Test UUIDv7 generation."""
        uuid1 = generate_uuidv7()
        uuid2 = generate_uuidv7()
        
        assert len(uuid1) == 16
        assert len(uuid2) == 16
        assert uuid1 != uuid2
    
    def test_compute_checksum(self):
        """Test checksum computation."""
        data = b"test data"
        checksum1 = compute_checksum(data)
        checksum2 = compute_checksum(data)
        
        assert checksum1 == checksum2
        assert len(checksum1) == 8
    
    def test_provenance_serialization(self, sample_provenance):
        """Test provenance serialization."""
        bytes_data = sample_provenance.to_bytes()
        restored = Provenance.from_bytes(bytes_data)
        
        assert restored.source == sample_provenance.source
        assert restored.agent_id == sample_provenance.agent_id
        assert restored.confidence == sample_provenance.confidence
    
    def test_create_episode_node(self, sample_provenance):
        """Test episode node creation."""
        node = create_episode_node(
            content="Test content",
            summary="Test summary",
            scope=MemoryScope.USER,
            provenance=sample_provenance,
            embedding=[0.0] * 128,
        )
        
        assert node.type == NodeType.EPISODE
        assert node.modality == Modality.TEXT
        assert node.scope == MemoryScope.USER
        assert node.layer == MemoryLayer.EPISODIC
        assert node.is_alive
        assert node.age_ms >= 0
    
    def test_create_skill_node(self, sample_provenance):
        """Test skill node creation."""
        node = create_skill_node(
            name="test_skill",
            description="A test skill",
            pattern="test pattern",
            applicability="testing",
            provenance=sample_provenance,
            embedding=[0.0] * 128,
        )
        
        assert node.type == NodeType.SKILL
        assert node.scope == MemoryScope.AGENT
        assert node.importance == 0.8
    
    def test_node_importance_decay(self):
        """Test node importance decay."""
        node = create_episode_node(
            content="Test",
            summary="Test",
            scope=MemoryScope.USER,
            provenance=Provenance(source="test"),
            embedding=[0.0] * 128,
        )
        
        initial_importance = node.importance
        node.decay_importance(0.01, 30)
        
        assert node.importance < initial_importance
    
    def test_node_importance_boost(self):
        """Test node importance boost."""
        node = create_episode_node(
            content="Test",
            summary="Test",
            scope=MemoryScope.USER,
            provenance=Provenance(source="test"),
            embedding=[0.0] * 128,
        )
        
        initial_importance = node.importance
        node.boost_importance(0.2)
        
        assert node.importance > initial_importance
        assert node.importance <= 1.0


class TestEventBus:
    """Test event system."""
    
    def test_event_publish_subscribe(self):
        """Test event publishing and subscription."""
        from minerva.events import EventBus, Event, EventType
        
        bus = EventBus()
        received_events = []
        
        def handler(event):
            received_events.append(event)
        
        bus.subscribe(EventType.NODE_CREATED, handler)
        
        event = Event(type=EventType.NODE_CREATED, source="test")
        bus.publish(event)
        
        assert len(received_events) == 1
        assert received_events[0].type == EventType.NODE_CREATED
    
    def test_event_unsubscribe(self):
        """Test event unsubscription."""
        from minerva.events import EventBus, Event, EventType
        
        bus = EventBus()
        received_events = []
        
        def handler(event):
            received_events.append(event)
        
        sub_id = bus.subscribe(EventType.NODE_CREATED, handler)
        bus.unsubscribe(sub_id)
        
        event = Event(type=EventType.NODE_CREATED, source="test")
        bus.publish(event)
        
        assert len(received_events) == 0
    
    def test_event_stats(self):
        """Test event statistics."""
        from minerva.events import EventBus, Event, EventType
        
        bus = EventBus()
        initial_count = bus.get_stats().get(EventType.NODE_CREATED, 0)
        
        for _ in range(5):
            bus.publish(Event(type=EventType.NODE_CREATED, source="test"))
        
        stats = bus.get_stats()
        assert stats[EventType.NODE_CREATED] == initial_count + 5


class TestSearchCache:
    """Test search cache."""
    
    def test_cache_put_get(self):
        """Test cache put and get."""
        from minerva.hybrid_search import SearchCache
        
        cache = SearchCache(capacity=10, ttl_seconds=60)
        
        cache.put("key1", ["result1"])
        result = cache.get("key1")
        
        assert result == ["result1"]
    
    def test_cache_expiry(self):
        """Test cache expiry."""
        from minerva.hybrid_search import SearchCache
        
        cache = SearchCache(capacity=10, ttl_seconds=0)
        
        cache.put("key1", ["result1"])
        time.sleep(0.1)
        result = cache.get("key1")
        
        assert result is None
    
    def test_cache_stats(self):
        """Test cache statistics."""
        from minerva.hybrid_search import SearchCache
        
        cache = SearchCache(capacity=10, ttl_seconds=60)
        
        cache.put("key1", ["result1"])
        cache.get("key1")
        cache.get("key2")
        
        stats = cache.get_stats()
        assert stats['hits'] == 1
        assert stats['misses'] == 1
        assert stats['hit_rate'] == 0.5


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
