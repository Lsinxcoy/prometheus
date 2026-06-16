"""
Minerva V2 Core Package - Enhanced Agent Memory System
"""

from .config import get_config, MinervaConfig, get_config_manager
from .schema import (
    Node, Edge, NodeType, EdgeType, Modality, MemoryScope, MemoryLayer,
    Provenance, NodePayload, generate_uuidv7, compute_checksum,
    create_episode_node, create_code_unit_node, create_domain_node, create_skill_node
)
from .store import get_store, MinervaStore
from .vector import get_vector_backend, VectorBackend
from .graph import get_graph_backend, GraphBackend
from .lifecycle import get_consolidation, get_dual_track, get_dream_cycle
from .understanding import get_code_pipeline
from .events import get_event_bus, get_event_handler, EventType, Event
from .hybrid_search import get_hybrid_search

__version__ = "2.0.0"
__all__ = [
    "get_config", "MinervaConfig", "get_config_manager",
    "Node", "Edge", "NodeType", "EdgeType", "Modality", "MemoryScope", "MemoryLayer",
    "Provenance", "NodePayload", "generate_uuidv7", "compute_checksum",
    "create_episode_node", "create_code_unit_node", "create_domain_node", "create_skill_node",
    "get_store", "MinervaStore",
    "get_vector_backend", "VectorBackend",
    "get_graph_backend", "GraphBackend",
    "get_consolidation", "get_dual_track", "get_dream_cycle",
    "get_code_pipeline",
    "get_event_bus", "get_event_handler", "EventType", "Event",
    "get_hybrid_search",
]
