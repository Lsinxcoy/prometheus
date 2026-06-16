"""
Minerva V2 Event System - Event-Driven Memory Consolidation
Replaces batch processing with reactive, real-time memory management.
"""

from __future__ import annotations
import time
import asyncio
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Any, Optional
from collections import defaultdict
import queue


class EventType(str, Enum):
    """Memory event types."""
    NODE_CREATED = "node.created"
    NODE_UPDATED = "node.updated"
    NODE_ACCESSED = "node.accessed"
    NODE_DELETED = "node.deleted"
    
    EDGE_CREATED = "edge.created"
    EDGE_DELETED = "edge.deleted"
    
    SESSION_STARTED = "session.started"
    SESSION_ENDED = "session.ended"
    
    WORKING_MEMORY_FULL = "working_memory.full"
    WORKING_MEMORY_EXPIRED = "working_memory.expired"
    
    EPISODIC_CLUSTER_READY = "episodic.cluster_ready"
    SEMANTIC_PROMOTION_READY = "semantic.promotion_ready"
    
    CONFLICT_DETECTED = "conflict.detected"
    FORGETTING_DUE = "forgetting.due"
    
    DREAM_CYCLE_TRIGGERED = "dream_cycle.triggered"
    
    VECTOR_INDEX_DIRTY = "vector.index_dirty"
    GRAPH_EDGE_MISSING = "graph.edge_missing"


@dataclass
class Event:
    """Memory event payload."""
    type: EventType
    timestamp: int = field(default_factory=lambda: int(time.time() * 1000))
    source: str = "system"
    node_id: Optional[bytes] = None
    edge_id: Optional[bytes] = None
    session_id: Optional[bytes] = None
    payload: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)


@dataclass
class EventSubscription:
    """Event subscription handle."""
    event_type: EventType
    callback: Callable[[Event], None]
    priority: int = 0
    filter_fn: Optional[Callable[[Event], bool]] = None
    once: bool = False
    id: str = ""


class EventBus:
    """
    In-process event bus with priority queues and async support.
    Enables reactive memory consolidation instead of batch processing.
    """
    
    _instance: Optional['EventBus'] = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if hasattr(self, '_initialized'):
            return
        self._initialized = True
        
        self._subscriptions: dict[EventType, list[EventSubscription]] = defaultdict(list)
        self._wildcard_subscriptions: list[EventSubscription] = []
        self._event_queue: queue.PriorityQueue = queue.PriorityQueue()
        self._history: list[Event] = []
        self._max_history = 10000
        self._stats = defaultdict(int)
        
        self._processing = False
        self._worker_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
    
    def subscribe(
        self,
        event_type: EventType,
        callback: Callable[[Event], None],
        priority: int = 0,
        filter_fn: Optional[Callable[[Event], bool]] = None,
        once: bool = False,
    ) -> str:
        """Subscribe to an event type."""
        import uuid
        sub_id = str(uuid.uuid4())[:8]
        
        subscription = EventSubscription(
            event_type=event_type,
            callback=callback,
            priority=priority,
            filter_fn=filter_fn,
            once=once,
            id=sub_id,
        )
        
        if event_type == EventType.NODE_ACCESSED:
            self._wildcard_subscriptions.append(subscription)
        else:
            self._subscriptions[event_type].append(subscription)
            self._subscriptions[event_type].sort(key=lambda s: s.priority, reverse=True)
        
        return sub_id
    
    def unsubscribe(self, subscription_id: str) -> bool:
        """Remove a subscription."""
        for event_type, subs in self._subscriptions.items():
            for i, sub in enumerate(subs):
                if sub.id == subscription_id:
                    subs.pop(i)
                    return True
        
        for i, sub in enumerate(self._wildcard_subscriptions):
            if sub.id == subscription_id:
                self._wildcard_subscriptions.pop(i)
                return True
        
        return False
    
    def publish(self, event: Event) -> None:
        """Publish an event (synchronous, immediate dispatch)."""
        self._stats[event.type] += 1
        self._history.append(event)
        
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history // 2:]
        
        self._dispatch_event(event)
    
    def publish_async(self, event: Event) -> None:
        """Publish an event to the queue for async processing."""
        priority = self._get_event_priority(event)
        self._event_queue.put((priority, time.time(), event))
    
    def _dispatch_event(self, event: Event) -> None:
        """Dispatch event to all matching subscribers."""
        subs = self._subscriptions.get(event.type, [])
        subs_to_remove = []
        
        for sub in subs:
            try:
                if sub.filter_fn and not sub.filter_fn(event):
                    continue
                
                sub.callback(event)
                
                if sub.once:
                    subs_to_remove.append(sub)
            except Exception as e:
                print(f"Event handler error: {e}")
        
        for sub in subs_to_remove:
            if sub in self._subscriptions[event.type]:
                self._subscriptions[event.type].remove(sub)
    
    def _get_event_priority(self, event: Event) -> int:
        """Get priority for event queue ordering."""
        priority_map = {
            EventType.WORKING_MEMORY_FULL: 100,
            EventType.WORKING_MEMORY_EXPIRED: 90,
            EventType.CONFLICT_DETECTED: 80,
            EventType.FORGETTING_DUE: 70,
            EventType.NODE_CREATED: 50,
            EventType.NODE_ACCESSED: 10,
        }
        return priority_map.get(event.type, 50)
    
    def start_processing(self) -> None:
        """Start background event processing."""
        if self._processing:
            return
        
        self._processing = True
        self._stop_event.clear()
        self._worker_thread = threading.Thread(target=self._process_loop, daemon=True)
        self._worker_thread.start()
    
    def stop_processing(self) -> None:
        """Stop background event processing."""
        self._processing = False
        self._stop_event.set()
        if self._worker_thread:
            self._worker_thread.join(timeout=5)
    
    def _process_loop(self) -> None:
        """Background event processing loop."""
        while self._processing:
            try:
                try:
                    priority, timestamp, event = self._event_queue.get(timeout=0.1)
                    self._dispatch_event(event)
                except queue.Empty:
                    continue
            except Exception as e:
                print(f"Event processing error: {e}")
    
    def get_stats(self) -> dict:
        """Get event statistics."""
        return dict(self._stats)
    
    def get_history(self, event_type: Optional[EventType] = None, limit: int = 100) -> list[Event]:
        """Get event history."""
        if event_type:
            events = [e for e in self._history if e.type == event_type]
        else:
            events = self._history
        return events[-limit:]


class MemoryEventHandler:
    """
    Handles memory lifecycle events for event-driven consolidation.
    """
    
    def __init__(self):
        self.event_bus = EventBus()
        self._setup_handlers()
    
    def _setup_handlers(self) -> None:
        """Register event handlers."""
        self.event_bus.subscribe(EventType.WORKING_MEMORY_FULL, self._handle_working_memory_full, priority=100)
        self.event_bus.subscribe(EventType.WORKING_MEMORY_EXPIRED, self._handle_working_memory_expired, priority=90)
        self.event_bus.subscribe(EventType.EPISODIC_CLUSTER_READY, self._handle_episodic_cluster, priority=80)
        self.event_bus.subscribe(EventType.SEMANTIC_PROMOTION_READY, self._handle_semantic_promotion, priority=70)
        self.event_bus.subscribe(EventType.CONFLICT_DETECTED, self._handle_conflict, priority=80)
        self.event_bus.subscribe(EventType.FORGETTING_DUE, self._handle_forgetting, priority=60)
        self.event_bus.subscribe(EventType.NODE_ACCESSED, self._handle_node_accessed, priority=10)
    
    def _handle_working_memory_full(self, event: Event) -> None:
        """Handle working memory capacity reached."""
        from minerva.lifecycle import get_consolidation
        consolidation = get_consolidation()
        consolidation._promote_working_to_episodic()
    
    def _handle_working_memory_expired(self, event: Event) -> None:
        """Handle expired working memory entries."""
        from minerva.lifecycle import get_consolidation
        consolidation = get_consolidation()
        consolidation._promote_working_to_episodic()
    
    def _handle_episodic_cluster(self, event: Event) -> None:
        """Handle ready episodic cluster for semantic synthesis."""
        from minerva.lifecycle import get_consolidation
        consolidation = get_consolidation()
        cluster_ids = event.payload.get('cluster_ids', [])
        if cluster_ids:
            consolidation._synthesize_cluster_to_semantic(cluster_ids)
    
    def _handle_semantic_promotion(self, event: Event) -> None:
        """Handle semantic memory promotion."""
        from minerva.lifecycle import get_consolidation
        consolidation = get_consolidation()
        node_id = event.node_id
        if node_id:
            consolidation._promote_to_semantic(node_id)
    
    def _handle_conflict(self, event: Event) -> None:
        """Handle detected conflict between memories."""
        from minerva.lifecycle import get_consolidation
        consolidation = get_consolidation()
        consolidation._resolve_conflicts()
    
    def _handle_forgetting(self, event: Event) -> None:
        """Handle forgetting due event."""
        from minerva.lifecycle import get_consolidation
        consolidation = get_consolidation()
        consolidation._apply_forgetting()
    
    def _handle_node_accessed(self, event: Event) -> None:
        """Handle node access - update importance and prevent forgetting."""
        node_id = event.node_id
        if node_id:
            from minerva.store import get_store
            store = get_store()
            store.update_node_access(node_id)


_event_bus: Optional[EventBus] = None
_event_handler: Optional[MemoryEventHandler] = None


def get_event_bus() -> EventBus:
    global _event_bus
    if _event_bus is None:
        _event_bus = EventBus()
    return _event_bus


def get_event_handler() -> MemoryEventHandler:
    global _event_handler
    if _event_handler is None:
        _event_handler = MemoryEventHandler()
    return _event_handler
