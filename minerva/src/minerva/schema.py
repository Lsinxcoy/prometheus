"""
Minerva V2 Core Schema Definitions - Enhanced with versioning and provenance
"""

from __future__ import annotations
import enum
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional
from pydantic import BaseModel, Field, ConfigDict
import msgpack


class NodeType(str, enum.Enum):
    """All supported memory node types."""
    # Episodic
    EPISODE = "Episode"
    EVENT = "Event"
    INTERACTION = "Interaction"
    CONVERSATION = "Conversation"
    TASK = "Task"
    
    # Semantic/Procedural
    FACT = "Fact"
    CONCEPT = "Concept"
    SKILL = "Skill"
    PATTERN = "Pattern"
    INSIGHT = "Insight"
    RULE = "Rule"
    PROCEDURE = "Procedure"
    
    # Entities & Code
    ENTITY = "Entity"
    CODE_UNIT = "CodeUnit"
    FILE = "File"
    MODULE = "Module"
    CLASS = "Class"
    FUNCTION = "Function"
    API = "API"
    
    # Domain/Business
    DOMAIN = "Domain"
    FLOW = "Flow"
    STEP = "Step"
    ARTIFACT = "Artifact"
    BUSINESS_RULE = "BusinessRule"
    
    # Decision/Hypothesis
    DECISION = "Decision"
    HYPOTHESIS = "Hypothesis"
    EVALUATION = "Evaluation"
    
    # Multi-modal
    DOCUMENT = "Document"
    IMAGE = "Image"
    AUDIO = "Audio"
    VIDEO = "Video"
    
    # Meta
    METADATA = "Metadata"
    TAG = "Tag"
    TOPIC = "Topic"


class EdgeType(str, enum.Enum):
    """All supported relationship types."""
    # Temporal
    PRECEDES = "precedes"
    FOLLOWS = "follows"
    CONTAINS_TEMPORAL = "contains_temporal"
    DURING = "during"
    CONCURRENT = "concurrent"
    
    # Causal
    CAUSES = "causes"
    ENABLES = "enables"
    TRIGGERS = "triggers"
    PREVENTS = "prevents"
    INHIBITS = "inhibits"
    
    # Structural
    CONTAINS = "contains"
    PART_OF = "part_of"
    DEPENDS_ON = "depends_on"
    IMPORTS = "imports"
    EXTENDS = "extends"
    IMPLEMENTS = "implements"
    CALLS = "calls"
    OVERRIDES = "overrides"
    
    # Semantic
    RELATES_TO = "relates_to"
    SIMILAR_TO = "similar_to"
    CONTRASTS = "contrasts"
    ELABORATES = "elaborates"
    SUMMARIZES = "summarizes"
    INSTANTIATES = "instantiates"
    SPECIALIZES = "specializes"
    GENERALIZES = "generalizes"
    
    # Reference/Attribution
    REFERENCES = "references"
    CITES = "cites"
    AUTHORED_BY = "authored_by"
    OWNED_BY = "owned_by"
    DERIVED_FROM = "derived_from"
    
    # Conflict/Validation
    CONTRADICTS = "contradicts"
    SUPPORTS = "supports"
    VALIDATES = "validates"
    REFUTES = "refutes"
    SUPERSEDES = "supersedes"
    
    # Modalities
    DESCRIBES = "describes"
    DEPICTS = "depicts"
    TRANSCRIBES = "transcribes"
    
    # Code-specific
    DEFINES = "defines"
    USES = "uses"
    MODIFIES = "modifies"
    TESTS = "tests"
    
    # Memory lifecycle
    PROMOTED_TO = "promoted_to"
    CONSOLIDATED_INTO = "consolidated_into"
    FORGOTTEN_FROM = "forgotten_from"


class Modality(str, enum.Enum):
    TEXT = "text"
    CODE = "code"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    DOCUMENT = "document"
    STRUCTURED = "structured"
    MIXED = "mixed"


class MemoryScope(str, enum.Enum):
    """Dual-track memory scopes (EverOS inspired)."""
    AGENT = "agent"
    USER = "user"
    GLOBAL = "global"
    PROJECT = "project"
    SESSION = "session"


class MemoryLayer(str, enum.Enum):
    """BEAM three-layer architecture (Mnemosyne inspired)."""
    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    ARCHIVE = "archive"


@dataclass(slots=True)
class Provenance:
    """Full provenance tracking for every node/edge."""
    source: str
    agent_id: Optional[str] = None
    session_id: Optional[str] = None
    user_id: Optional[str] = None
    project_id: Optional[str] = None
    confidence: float = 1.0
    verified_at: Optional[int] = None
    verified_by: Optional[str] = None
    contributors: list[str] = field(default_factory=list)
    extraction_method: Optional[str] = None
    model_version: Optional[str] = None
    processing_time_ms: int = 0
    parent_id: Optional[bytes] = None
    lineage: list[bytes] = field(default_factory=list)

    def to_bytes(self) -> bytes:
        import dataclasses
        return msgpack.packb(dataclasses.asdict(self), use_bin_type=True)

    @staticmethod
    def from_bytes(data: bytes) -> Provenance:
        return Provenance(**msgpack.unpackb(data, raw=False))
    
    def merge(self, other: 'Provenance') -> 'Provenance':
        """Merge two provenance records."""
        return Provenance(
            source=f"{self.source}+{other.source}",
            agent_id=self.agent_id or other.agent_id,
            session_id=self.session_id or other.session_id,
            user_id=self.user_id or other.user_id,
            project_id=self.project_id or other.project_id,
            confidence=min(self.confidence, other.confidence),
            contributors=list(set(self.contributors + other.contributors)),
            lineage=self.lineage + [other.parent_id] if other.parent_id else self.lineage,
        )


@dataclass(slots=True)
class Node:
    """Universal memory node - all types share this structure."""
    id: bytes
    type: NodeType
    modality: Modality
    scope: MemoryScope
    layer: MemoryLayer
    payload: bytes
    provenance: Provenance
    valid_from: int
    valid_to: Optional[int] = None
    tx_from: int = 0
    tx_to: Optional[int] = None
    branch: str = "main"
    version: int = 1
    importance: float = 0.5
    access_count: int = 0
    last_accessed: int = 0
    tags: list[str] = field(default_factory=list)
    checksum: bytes = b""
    parent_id: Optional[bytes] = None
    child_ids: list[bytes] = field(default_factory=list)
    embedding_id: Optional[str] = None
    metadata: dict = field(default_factory=dict)

    @property
    def is_alive(self) -> bool:
        now = int(time.time() * 1000)
        return self.valid_to is None or self.valid_to > now

    @property
    def age_ms(self) -> int:
        return int(time.time() * 1000) - self.valid_from
    
    @property
    def age_days(self) -> float:
        return self.age_ms / (86400 * 1000)
    
    @property
    def is_fresh(self) -> bool:
        return self.age_ms < 86400 * 1000  # Less than 1 day old
    
    def decay_importance(self, decay_rate: float, days_elapsed: float) -> float:
        """Apply importance decay."""
        import math
        self.importance *= math.exp(-decay_rate * days_elapsed)
        return self.importance
    
    def boost_importance(self, boost: float) -> float:
        """Boost importance on access."""
        self.importance = min(1.0, self.importance + boost)
        return self.importance


@dataclass(slots=True)
class Edge:
    """Universal relationship edge."""
    id: bytes
    src_id: bytes
    dst_id: bytes
    type: EdgeType
    weight: float = 1.0
    properties: dict = field(default_factory=dict)
    provenance: Provenance = field(default_factory=lambda: Provenance(source="system"))
    valid_from: int = 0
    valid_to: Optional[int] = None
    tx_from: int = 0
    tx_to: Optional[int] = None
    branch: str = "main"
    confidence: float = 1.0
    metadata: dict = field(default_factory=dict)

    def to_bytes(self) -> bytes:
        return msgpack.packb({
            "id": self.id,
            "src_id": self.src_id,
            "dst_id": self.dst_id,
            "type": self.type.value,
            "weight": self.weight,
            "properties": self.properties,
            "provenance": self.provenance.__dict__,
            "valid_from": self.valid_from,
            "valid_to": self.valid_to,
            "tx_from": self.tx_from,
            "tx_to": self.tx_to,
            "branch": self.branch,
            "confidence": self.confidence,
        }, use_bin_type=True)


class NodePayload(BaseModel):
    """Structured payload for different node types."""
    model_config = ConfigDict(extra="allow")

    content: str = ""
    summary: str = ""
    raw_ref: Optional[str] = None

    embedding_model: str = ""
    embedding_dim: int = 0
    embedding_id: Optional[str] = None

    language: Optional[str] = None
    ast_path: Optional[str] = None
    signature: Optional[str] = None
    complexity: Optional[float] = None
    dependencies: list[str] = field(default_factory=list)
    callers: list[str] = field(default_factory=list)

    entity_type: Optional[str] = None
    aliases: list[str] = field(default_factory=list)
    attributes: dict = field(default_factory=dict)

    domain_name: Optional[str] = None
    flow_name: Optional[str] = None
    step_order: Optional[int] = None
    business_criticality: Optional[str] = None

    status: Optional[str] = None
    evidence: list[str] = field(default_factory=list)
    alternatives: list[str] = field(default_factory=list)
    rationale: str = ""

    mime_type: Optional[str] = None
    dimensions: Optional[tuple[int, int]] = None
    duration_ms: Optional[int] = None
    sample_rate: Optional[int] = None
    transcription: Optional[str] = None
    ocr_text: Optional[str] = None
    keyframes: list[dict] = field(default_factory=list)

    keywords: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    sentiment: Optional[float] = None
    custom: dict = field(default_factory=dict)
    
    quality_score: float = 0.0
    completeness: float = 0.0
    last_verified: Optional[int] = None


def generate_uuidv7() -> bytes:
    """Generate UUIDv7 (time-ordered, 16 bytes)."""
    ms = int(time.time() * 1000)
    uuid_bytes = ms.to_bytes(6, 'big') + uuid.uuid4().bytes[6:]
    return uuid_bytes


def compute_checksum(data: bytes) -> bytes:
    """XXH64 checksum for content deduplication."""
    import xxhash
    return xxhash.xxh64(data).digest()


def create_episode_node(
    content: str,
    summary: str,
    scope: MemoryScope,
    provenance: Provenance,
    embedding: list[float],
    tags: list[str] = None,
    importance: float = 0.5,
) -> Node:
    payload = NodePayload(
        content=content,
        summary=summary,
        embedding_model=provenance.model_version or "unknown",
        embedding_dim=len(embedding),
        keywords=tags or [],
    ).model_dump()
    payload_bytes = msgpack.packb(payload, use_bin_type=True)
    return Node(
        id=generate_uuidv7(),
        type=NodeType.EPISODE,
        modality=Modality.TEXT,
        scope=scope,
        layer=MemoryLayer.EPISODIC,
        payload=payload_bytes,
        provenance=provenance,
        valid_from=int(time.time() * 1000),
        tags=tags or [],
        importance=importance,
        checksum=compute_checksum(payload_bytes),
    )


def create_code_unit_node(
    file_path: str,
    language: str,
    unit_type: str,
    name: str,
    signature: str,
    content: str,
    summary: str,
    provenance: Provenance,
    embedding: list[float],
    dependencies: list[str] = None,
    complexity: float = 0.0,
) -> Node:
    payload = NodePayload(
        content=content,
        summary=summary,
        language=language,
        signature=f"{unit_type} {name}{signature}",
        complexity=complexity,
        dependencies=dependencies or [],
        embedding_model=provenance.model_version or "unknown",
        embedding_dim=len(embedding),
        keywords=[language, unit_type, name],
    ).model_dump()
    payload_bytes = msgpack.packb(payload, use_bin_type=True)
    return Node(
        id=generate_uuidv7(),
        type=NodeType.CODE_UNIT,
        modality=Modality.CODE,
        scope=MemoryScope.PROJECT,
        layer=MemoryLayer.SEMANTIC,
        payload=payload_bytes,
        provenance=provenance,
        valid_from=int(time.time() * 1000),
        tags=[language, unit_type, name],
        checksum=compute_checksum(payload_bytes),
    )


def create_domain_node(
    domain_name: str,
    description: str,
    flows: list[str],
    provenance: Provenance,
    embedding: list[float],
) -> Node:
    payload = NodePayload(
        content=description,
        summary=description[:500],
        domain_name=domain_name,
        embedding_model=provenance.model_version or "unknown",
        embedding_dim=len(embedding),
        keywords=["domain", domain_name] + flows,
    ).model_dump()
    payload_bytes = msgpack.packb(payload, use_bin_type=True)
    return Node(
        id=generate_uuidv7(),
        type=NodeType.DOMAIN,
        modality=Modality.TEXT,
        scope=MemoryScope.GLOBAL,
        layer=MemoryLayer.SEMANTIC,
        payload=payload_bytes,
        provenance=provenance,
        valid_from=int(time.time() * 1000),
        tags=["domain", domain_name],
        checksum=compute_checksum(payload_bytes),
    )


def create_skill_node(
    name: str,
    description: str,
    pattern: str,
    applicability: str,
    provenance: Provenance,
    embedding: list[float],
) -> Node:
    payload = NodePayload(
        content=f"{description}\n\nPattern: {pattern}\n\nApplicability: {applicability}",
        summary=description[:500],
        keywords=["skill", name, pattern],
        custom={"pattern": pattern, "applicability": applicability},
    ).model_dump()
    payload_bytes = msgpack.packb(payload, use_bin_type=True)
    return Node(
        id=generate_uuidv7(),
        type=NodeType.SKILL,
        modality=Modality.TEXT,
        scope=MemoryScope.AGENT,
        layer=MemoryLayer.SEMANTIC,
        payload=payload_bytes,
        provenance=provenance,
        valid_from=int(time.time() * 1000),
        tags=["skill", name],
        importance=0.8,
        checksum=compute_checksum(payload_bytes),
    )


def create_file_node(
    file_path: str,
    language: str,
    content: list,
    summary: str,
    provenance: Provenance,
    embedding: list[float],
) -> Node:
    payload = NodePayload(
        content=f"File: {file_path}\nLanguage: {language}\nUnits: {len(content)}",
        summary=summary[:500],
        language=language,
        keywords=[language, "file"],
    ).model_dump()
    payload_bytes = msgpack.packb(payload, use_bin_type=True)
    return Node(
        id=generate_uuidv7(),
        type=NodeType.FILE,
        modality=Modality.CODE,
        scope=MemoryScope.PROJECT,
        layer=MemoryLayer.SEMANTIC,
        payload=payload_bytes,
        provenance=provenance,
        valid_from=int(time.time() * 1000),
        tags=[language, "file"],
        checksum=compute_checksum(payload_bytes),
    )
