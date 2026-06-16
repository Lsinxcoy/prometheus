"""
Minerva V2 Storage Engine - Enhanced Triple Store with Event Integration
"""

from __future__ import annotations
import sqlite3
import sqlite_vec
import struct
import time
import threading
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Optional, Iterator, Any
import msgpack
import xxhash

from minerva.config import get_config
from minerva.schema import Node, Edge, NodeType, EdgeType, Modality, MemoryScope, MemoryLayer, Provenance, NodePayload


class MinervaStore:
    """
    Triple-store memory engine with event integration:
    - SQLite: Primary storage (nodes, edges, metadata, FTS5)
    - sqlite-vec: Vector similarity search
    - FTS5: Full-text search with BM25
    All operations in single ACID transaction with event publishing.
    """
    
    _instance: Optional['MinervaStore'] = None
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
        self.config = get_config()
        self.config.data_dir.mkdir(parents=True, exist_ok=True)
        self.config.full_vector_path.mkdir(parents=True, exist_ok=True)
        self.config.full_cold_path.mkdir(parents=True, exist_ok=True)
        self.config.full_logs_path.mkdir(parents=True, exist_ok=True)
        
        self._conn: Optional[sqlite3.Connection] = None
        self._init_database()
    
    def _init_database(self):
        """Initialize database with all tables and indexes."""
        self._conn = sqlite3.connect(
            str(self.config.full_db_path),
            check_same_thread=False,
            isolation_level=None,
        )
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA busy_timeout=30000")
        self._conn.execute("PRAGMA cache_size=-65536")  # 64MB cache
        self._conn.execute("PRAGMA temp_store=MEMORY")
        self._conn.execute("PRAGMA mmap_size=536870912")  # 512MB mmap
        
        self._conn.enable_load_extension(True)
        sqlite_vec.load(self._conn)
        self._conn.enable_load_extension(False)
        
        self._create_tables()
        self._create_indexes()
        self._create_fts()
        self._create_vector_table()
        self._create_views()
    
    def _create_tables(self):
        """Create core tables."""
        sql = """
        CREATE TABLE IF NOT EXISTS nodes (
            id BLOB PRIMARY KEY,
            type TEXT NOT NULL,
            modality TEXT NOT NULL,
            scope TEXT NOT NULL,
            layer TEXT NOT NULL,
            payload BLOB NOT NULL,
            provenance BLOB NOT NULL,
            valid_from INTEGER NOT NULL,
            valid_to INTEGER,
            tx_from INTEGER NOT NULL,
            tx_to INTEGER,
            branch TEXT DEFAULT 'main',
            version INTEGER DEFAULT 1,
            importance REAL DEFAULT 0.5,
            access_count INTEGER DEFAULT 0,
            last_accessed INTEGER DEFAULT 0,
            tags TEXT DEFAULT '[]',
            checksum BLOB,
            parent_id BLOB,
            child_ids TEXT DEFAULT '[]',
            embedding_id TEXT,
            metadata TEXT DEFAULT '{}',
            rowid INTEGER
        );
        
        CREATE TABLE IF NOT EXISTS edges (
            id BLOB PRIMARY KEY,
            src_id BLOB NOT NULL,
            dst_id BLOB NOT NULL,
            type TEXT NOT NULL,
            weight REAL DEFAULT 1.0,
            properties BLOB DEFAULT '{}',
            provenance BLOB NOT NULL,
            valid_from INTEGER NOT NULL,
            valid_to INTEGER,
            tx_from INTEGER NOT NULL,
            tx_to INTEGER,
            branch TEXT DEFAULT 'main',
            confidence REAL DEFAULT 1.0,
            metadata TEXT DEFAULT '{}',
            UNIQUE(src_id, dst_id, type, branch, valid_from)
        ) STRICT;
        
        CREATE TABLE IF NOT EXISTS sessions (
            id BLOB PRIMARY KEY,
            agent_id TEXT NOT NULL,
            user_id TEXT,
            project_id TEXT,
            started_at INTEGER NOT NULL,
            ended_at INTEGER,
            summary TEXT,
            token_budget INTEGER DEFAULT 8000,
            state BLOB,
            UNIQUE(agent_id, project_id, started_at)
        ) STRICT;
        
        CREATE TABLE IF NOT EXISTS vector_index (
            node_id BLOB PRIMARY KEY,
            embedding BLOB NOT NULL,
            model_id TEXT NOT NULL,
            dim INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        ) STRICT;
        
        CREATE TABLE IF NOT EXISTS evolution_experiments (
            id BLOB PRIMARY KEY,
            type TEXT NOT NULL,
            hypothesis TEXT NOT NULL,
            config_before BLOB NOT NULL,
            config_after BLOB NOT NULL,
            benchmark TEXT NOT NULL,
            metrics_before BLOB NOT NULL,
            metrics_after BLOB NOT NULL,
            status TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            decided_at INTEGER
        ) STRICT;
        
        CREATE TABLE IF NOT EXISTS projects (
            id BLOB PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            description TEXT,
            root_path TEXT,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            settings BLOB DEFAULT '{}'
        ) STRICT;
        
        CREATE TABLE IF NOT EXISTS access_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp INTEGER NOT NULL,
            actor_type TEXT NOT NULL,
            actor_id TEXT NOT NULL,
            action TEXT NOT NULL,
            resource_type TEXT NOT NULL,
            resource_id BLOB NOT NULL,
            success INTEGER NOT NULL,
            details TEXT
        ) STRICT;
        
        CREATE TABLE IF NOT EXISTS consolidation_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp INTEGER NOT NULL,
            cycle_type TEXT NOT NULL,
            nodes_processed INTEGER DEFAULT 0,
            nodes_promoted INTEGER DEFAULT 0,
            nodes_consolidated INTEGER DEFAULT 0,
            nodes_forgotten INTEGER DEFAULT 0,
            duration_ms INTEGER DEFAULT 0,
            details TEXT
        ) STRICT;
        
        CREATE TABLE IF NOT EXISTS event_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            source TEXT,
            node_id BLOB,
            edge_id BLOB,
            session_id BLOB,
            payload TEXT,
            processed INTEGER DEFAULT 0
        ) STRICT;
        """
        self._conn.executescript(sql)
    
    def _create_indexes(self):
        """Create performance indexes."""
        sql = """
        CREATE INDEX IF NOT EXISTS idx_nodes_type ON nodes(type);
        CREATE INDEX IF NOT EXISTS idx_nodes_scope ON nodes(scope);
        CREATE INDEX IF NOT EXISTS idx_nodes_layer ON nodes(layer);
        CREATE INDEX IF NOT EXISTS idx_nodes_valid ON nodes(valid_from, valid_to);
        CREATE INDEX IF NOT EXISTS idx_nodes_branch ON nodes(branch);
        CREATE INDEX IF NOT EXISTS idx_nodes_importance ON nodes(importance DESC);
        CREATE INDEX IF NOT EXISTS idx_nodes_modality ON nodes(modality);
        CREATE INDEX IF NOT EXISTS idx_nodes_access ON nodes(last_accessed DESC, access_count DESC);
        CREATE INDEX IF NOT EXISTS idx_nodes_parent ON nodes(parent_id);
        CREATE INDEX IF NOT EXISTS idx_nodes_embedding ON nodes(embedding_id);
        
        CREATE INDEX IF NOT EXISTS idx_nodes_scope_layer_valid ON nodes(scope, layer, valid_from, valid_to);
        CREATE INDEX IF NOT EXISTS idx_nodes_type_scope ON nodes(type, scope);
        
        CREATE INDEX IF NOT EXISTS idx_edges_src ON edges(src_id);
        CREATE INDEX IF NOT EXISTS idx_edges_dst ON edges(dst_id);
        CREATE INDEX IF NOT EXISTS idx_edges_type ON edges(type);
        CREATE INDEX IF NOT EXISTS idx_edges_valid ON edges(valid_from, valid_to);
        CREATE INDEX IF NOT EXISTS idx_edges_branch ON edges(branch);
        CREATE INDEX IF NOT EXISTS idx_edges_src_type ON edges(src_id, type);
        CREATE INDEX IF NOT EXISTS idx_edges_dst_type ON edges(dst_id, type);
        
        CREATE INDEX IF NOT EXISTS idx_sessions_agent ON sessions(agent_id);
        CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
        CREATE INDEX IF NOT EXISTS idx_sessions_project ON sessions(project_id);
        CREATE INDEX IF NOT EXISTS idx_sessions_time ON sessions(started_at DESC);
        
        CREATE INDEX IF NOT EXISTS idx_vector_model ON vector_index(model_id);
        
        CREATE INDEX IF NOT EXISTS idx_evolution_status ON evolution_experiments(status);
        CREATE INDEX IF NOT EXISTS idx_evolution_type ON evolution_experiments(type);
        
        CREATE INDEX IF NOT EXISTS idx_access_time ON access_log(timestamp DESC);
        CREATE INDEX IF NOT EXISTS idx_access_actor ON access_log(actor_type, actor_id);
        CREATE INDEX IF NOT EXISTS idx_access_resource ON access_log(resource_type, resource_id);
        
        CREATE INDEX IF NOT EXISTS idx_consolidation_time ON consolidation_log(timestamp DESC);
        CREATE INDEX IF NOT EXISTS idx_event_type ON event_log(event_type);
        CREATE INDEX IF NOT EXISTS idx_event_processed ON event_log(processed);
        """
        self._conn.executescript(sql)
    
    def _create_fts(self):
        """Create FTS5 virtual table for full-text search."""
        sql = """
        CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(
            content, summary, tags, metadata,
            node_id UNINDEXED,
            tokenize='unicode61 remove_diacritics 1'
        );
        """
        self._conn.executescript(sql)
    
    def _create_vector_table(self):
        """Create sqlite-vec virtual table for vector search."""
        dim = self.config.embedding_dim
        sql = f"""
        CREATE VIRTUAL TABLE IF NOT EXISTS vec_nodes USING vec0(
            embedding float[{dim}],
            +node_id BLOB PRIMARY KEY
        );
        """
        self._conn.execute(sql)
    
    def _create_views(self):
        """Create convenient views."""
        sql = """
        CREATE VIEW IF NOT EXISTS current_nodes AS
        SELECT *, datetime(valid_from/1000, 'unixepoch') as valid_from_dt,
               datetime(valid_to/1000, 'unixepoch') as valid_to_dt
        FROM nodes
        WHERE (valid_to IS NULL OR valid_to > strftime('%s','now')*1000)
          AND (tx_to IS NULL);
        
        CREATE VIEW IF NOT EXISTS current_edges AS
        SELECT *
        FROM edges
        WHERE (valid_to IS NULL OR valid_to > strftime('%s','now')*1000)
          AND (tx_to IS NULL);
        
        CREATE VIEW IF NOT EXISTS working_memory AS
        SELECT * FROM current_nodes WHERE layer = 'working';
        
        CREATE VIEW IF NOT EXISTS episodic_memory AS
        SELECT * FROM current_nodes WHERE layer = 'episodic';
        
        CREATE VIEW IF NOT EXISTS semantic_memory AS
        SELECT * FROM current_nodes WHERE layer = 'semantic';
        
        CREATE VIEW IF NOT EXISTS archive_memory AS
        SELECT * FROM current_nodes WHERE layer = 'archive';
        
        CREATE VIEW IF NOT EXISTS agent_memory AS
        SELECT * FROM current_nodes WHERE scope = 'agent';
        
        CREATE VIEW IF NOT EXISTS user_memory AS
        SELECT * FROM current_nodes WHERE scope = 'user';
        
        CREATE VIEW IF NOT EXISTS project_memory AS
        SELECT * FROM current_nodes WHERE scope = 'project';
        """
        self._conn.executescript(sql)
    
    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Cursor]:
        """ACID transaction context manager."""
        cursor = self._conn.cursor()
        try:
            cursor.execute("BEGIN IMMEDIATE")
            yield cursor
            cursor.execute("COMMIT")
        except Exception:
            cursor.execute("ROLLBACK")
            raise
        finally:
            cursor.close()
    
    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        return self._conn.execute(sql, params)
    
    def executemany(self, sql: str, params: list[tuple]) -> sqlite3.Cursor:
        return self._conn.executemany(sql, params)
    
    def insert_node(self, node: Node, publish_events: bool = True) -> Node:
        """Insert a new node with event publishing and UUID collision handling."""
        import json
        from minerva.schema import generate_uuidv7, compute_checksum
        
        max_retries = 3
        for attempt in range(max_retries):
            try:
                payload_dict = msgpack.unpackb(node.payload, raw=False)
                
                content = payload_dict.get('content', '')
                summary = payload_dict.get('summary', '')
                tags = json.dumps(node.tags) if node.tags else '[]'
                metadata = json.dumps(payload_dict.get('metadata', {}))
                
                with self.transaction() as cur:
                    cur.execute("""
                        INSERT INTO nodes (id, type, modality, scope, layer, payload, provenance,
                                         valid_from, valid_to, tx_from, tx_to, branch, version,
                                         importance, access_count, last_accessed, tags, checksum,
                                         parent_id, child_ids, embedding_id, metadata, rowid)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                    """, (
                        node.id,
                        node.type.value,
                        node.modality.value,
                        node.scope.value,
                        node.layer.value,
                        node.payload,
                        node.provenance.to_bytes(),
                        node.valid_from,
                        node.valid_to,
                        node.tx_from or int(time.time() * 1000),
                        node.tx_to,
                        node.branch,
                        node.version,
                        node.importance,
                        node.access_count,
                        node.last_accessed,
                        tags,
                        node.checksum,
                        node.parent_id,
                        json.dumps([c.hex() for c in node.child_ids]) if node.child_ids else '[]',
                        node.embedding_id,
                        json.dumps(node.metadata) if node.metadata else '{}',
                    ))

                    cur.execute("""
                        INSERT INTO nodes_fts(content, summary, tags, metadata, node_id)
                        VALUES (?, ?, ?, ?, ?)
                    """, (content, summary, tags, metadata, node.id.hex()))
                break
            except sqlite3.IntegrityError as e:
                if "UNIQUE constraint failed" in str(e) and "nodes.id" in str(e) and attempt < max_retries - 1:
                    node.id = generate_uuidv7()
                    node.checksum = compute_checksum(node.payload)
                    continue
                raise
        
        if publish_events:
            self._publish_event('node.created', node_id=node.id, payload={'type': node.type.value})
        
        return node
    
    def get_node(self, node_id: bytes, branch: str = "main") -> Optional[Node]:
        cur = self._conn.execute("""
            SELECT id, type, modality, scope, layer, payload, provenance,
                   valid_from, valid_to, tx_from, tx_to, branch, version,
                   importance, access_count, last_accessed, tags, checksum,
                   parent_id, child_ids, embedding_id, metadata
            FROM nodes
            WHERE id = ? AND branch = ? AND (tx_to IS NULL)
            ORDER BY valid_from DESC LIMIT 1
        """, (node_id, branch))
        row = cur.fetchone()
        if not row:
            return None
        return self._row_to_node(row)
    
    def update_node_access(self, node_id: bytes):
        """Update access statistics and publish event."""
        now = int(time.time() * 1000)
        with self.transaction() as cur:
            cur.execute("""
                UPDATE nodes SET access_count = access_count + 1, last_accessed = ?
                WHERE id = ? AND tx_to IS NULL
            """, (now, node_id))
        
        self._publish_event('node.accessed', node_id=node_id)
    
    def query_nodes(
        self,
        node_type: Optional[NodeType] = None,
        scope: Optional[MemoryScope] = None,
        layer: Optional[MemoryLayer] = None,
        modality: Optional[Modality] = None,
        project_id: Optional[str] = None,
        agent_id: Optional[str] = None,
        user_id: Optional[str] = None,
        importance_min: float = 0.0,
        importance_max: float = 1.0,
        limit: int = 100,
        offset: int = 0,
        branch: str = "main",
        order_by: str = "importance DESC, last_accessed DESC",
    ) -> list[Node]:
        conditions = ["tx_to IS NULL", "branch = ?"]
        params = [branch]
        
        if node_type:
            conditions.append("type = ?")
            params.append(node_type.value)
        if scope:
            conditions.append("scope = ?")
            params.append(scope.value)
        if layer:
            conditions.append("layer = ?")
            params.append(layer.value)
        if modality:
            conditions.append("modality = ?")
            params.append(modality.value)
        if importance_min > 0:
            conditions.append("importance >= ?")
            params.append(importance_min)
        if importance_max < 1.0:
            conditions.append("importance <= ?")
            params.append(importance_max)
        # Note: provenance is msgpack, not JSON - filtering done in Python
        
        where = " AND ".join(conditions)
        sql = f"""
            SELECT id, type, modality, scope, layer, payload, provenance,
                   valid_from, valid_to, tx_from, tx_to, branch, version,
                   importance, access_count, last_accessed, tags, checksum,
                   parent_id, child_ids, embedding_id, metadata
            FROM nodes
            WHERE {where}
            ORDER BY {order_by}
            LIMIT ? OFFSET ?
        """
        params.extend([limit, offset])
        
        cur = self._conn.execute(sql, params)
        nodes = [self._row_to_node(row) for row in cur.fetchall()]
        
        # Filter by provenance fields in Python (msgpack, not JSON)
        if project_id or agent_id or user_id:
            filtered = []
            for node in nodes:
                match = True
                if project_id and node.provenance.project_id != project_id:
                    match = False
                if agent_id and node.provenance.agent_id != agent_id:
                    match = False
                if user_id and node.provenance.user_id != user_id:
                    match = False
                if match:
                    filtered.append(node)
            nodes = filtered
        
        return nodes
    
    def _row_to_node(self, row: tuple) -> Node:
        import json
        provenance = Provenance.from_bytes(row[6])
        parent_id = row[17] if row[17] else None
        child_ids = [bytes.fromhex(c) for c in json.loads(row[18])] if row[18] else []
        embedding_id = row[19]
        metadata = json.loads(row[20]) if row[20] else {}
        
        return Node(
            id=row[0],
            type=NodeType(row[1]),
            modality=Modality(row[2]),
            scope=MemoryScope(row[3]),
            layer=MemoryLayer(row[4]),
            payload=row[5],
            provenance=provenance,
            valid_from=row[7],
            valid_to=row[8],
            tx_from=row[9],
            tx_to=row[10],
            branch=row[11],
            version=row[12],
            importance=row[13],
            access_count=row[14],
            last_accessed=row[15],
            tags=row[16].split(',') if row[16] else [],
            checksum=row[17] if row[17] else b'',
            parent_id=parent_id,
            child_ids=child_ids,
            embedding_id=embedding_id,
            metadata=metadata,
        )
    
    def insert_edge(self, edge: Edge, publish_events: bool = True) -> Edge:
        """Insert a new edge with event publishing, handling duplicates."""
        import json
        
        # Use INSERT OR IGNORE to handle duplicate edges (unique constraint on src/dst/type/branch/valid_from)
        with self.transaction() as cur:
            cur.execute("""
                INSERT OR IGNORE INTO edges (id, src_id, dst_id, type, weight, properties,
                                         provenance, valid_from, valid_to, tx_from, tx_to, branch,
                                         confidence, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                edge.id,
                edge.src_id,
                edge.dst_id,
                edge.type.value,
                edge.weight,
                msgpack.packb(edge.properties, use_bin_type=True),
                edge.provenance.to_bytes(),
                edge.valid_from,
                edge.valid_to,
                edge.tx_from or int(time.time() * 1000),
                edge.tx_to,
                edge.branch,
                edge.confidence,
                json.dumps(edge.metadata) if edge.metadata else '{}',
            ))
        
        if publish_events:
            self._publish_event('edge.created', edge_id=edge.id, payload={'type': edge.type.value})
        
        return edge
    
    def get_edges(
        self,
        src_id: Optional[bytes] = None,
        dst_id: Optional[bytes] = None,
        edge_type: Optional[EdgeType] = None,
        branch: str = "main",
        limit: int = 100,
    ) -> list[Edge]:
        conditions = ["tx_to IS NULL", "branch = ?"]
        params = [branch]
        
        if src_id:
            conditions.append("src_id = ?")
            params.append(src_id)
        if dst_id:
            conditions.append("dst_id = ?")
            params.append(dst_id)
        if edge_type:
            conditions.append("type = ?")
            params.append(edge_type.value)
        
        where = " AND ".join(conditions)
        sql = f"""
            SELECT id, src_id, dst_id, type, weight, properties, provenance,
                   valid_from, valid_to, tx_from, tx_to, branch, confidence, metadata
            FROM edges
            WHERE {where}
            LIMIT ?
        """
        params.append(limit)
        
        cur = self._conn.execute(sql, params)
        edges = []
        for row in cur.fetchall():
            import json
            edges.append(Edge(
                id=row[0], src_id=row[1], dst_id=row[2],
                type=EdgeType(row[3]), weight=row[4],
                properties=msgpack.unpackb(row[5], raw=False) if row[5] else {},
                provenance=Provenance.from_bytes(row[6]),
                valid_from=row[7], valid_to=row[8],
                tx_from=row[9], tx_to=row[10], branch=row[11],
                confidence=row[12],
                metadata=json.loads(row[13]) if row[13] else {},
            ))
        return edges
    
    def traverse_graph(
        self,
        start_node_id: bytes,
        edge_types: Optional[list[EdgeType]] = None,
        max_hops: int = 3,
        direction: str = "both",
        branch: str = "main",
    ) -> list[tuple[Edge, Node]]:
        results = []
        visited = {start_node_id}
        current_level = {start_node_id}
        
        for hop in range(max_hops):
            next_level = set()
            for node_id in current_level:
                edges = self._get_neighbors(node_id, edge_types, direction, branch)
                for edge, neighbor in edges:
                    results.append((edge, neighbor))
                    if neighbor.id not in visited:
                        visited.add(neighbor.id)
                        next_level.add(neighbor.id)
            if not next_level:
                break
            current_level = next_level
        
        return results
    
    def _get_neighbors(
        self,
        node_id: bytes,
        edge_types: Optional[list[EdgeType]],
        direction: str,
        branch: str,
    ) -> list[tuple[Edge, Node]]:
        conditions = ["tx_to IS NULL", "branch = ?"]
        params = [branch]
        
        if direction in ("out", "both"):
            conditions.append("(src_id = ?)")
            params.append(node_id)
        if direction in ("in", "both"):
            conditions.append("(dst_id = ?)")
            params.append(node_id)
        
        if edge_types:
            type_conditions = " OR ".join(["type = ?"] * len(edge_types))
            conditions.append(f"({type_conditions})")
            params.extend([t.value for t in edge_types])
        
        where = " AND ".join(conditions)
        sql = f"SELECT * FROM edges WHERE {where}"
        
        cur = self._conn.execute(sql, params)
        neighbors = []
        for row in cur.fetchall():
            import json
            edge = Edge(
                id=row[0], src_id=row[1], dst_id=row[2],
                type=EdgeType(row[3]), weight=row[4],
                properties=msgpack.unpackb(row[5], raw=False) if row[5] else {},
                provenance=Provenance.from_bytes(row[6]),
                valid_from=row[7], valid_to=row[8],
                tx_from=row[9], tx_to=row[10], branch=row[11],
                confidence=row[12] if len(row) > 12 else 1.0,
                metadata=json.loads(row[13]) if len(row) > 13 and row[13] else {},
            )
            neighbor_id = edge.dst_id if edge.src_id == node_id else edge.src_id
            neighbor = self.get_node(neighbor_id, branch)
            if neighbor:
                neighbors.append((edge, neighbor))
        return neighbors
    
    def insert_vector(self, node_id: bytes, embedding: list[float], model_id: str):
        dim = len(embedding)
        vec_bytes = struct.pack(f"{dim}f", *embedding)
        
        with self.transaction() as cur:
            cur.execute(
                "INSERT INTO vec_nodes(node_id, embedding) VALUES (?, ?)",
                (node_id, vec_bytes)
            )
            cur.execute("""
                INSERT OR REPLACE INTO vector_index (node_id, embedding, model_id, dim, updated_at)
                VALUES (?, ?, ?, ?, ?)
            """, (node_id, vec_bytes, model_id, dim, int(time.time() * 1000)))
    
    def search_vectors(
        self,
        query_embedding: list[float],
        k: int = 10,
        model_id: Optional[str] = None,
        filters: Optional[dict] = None,
    ) -> list[tuple[bytes, float]]:
        dim = len(query_embedding)
        vec_bytes = struct.pack(f"{dim}f", *query_embedding)
        
        sql = """
            SELECT v.node_id, v.distance
            FROM vec_nodes v
            WHERE v.embedding MATCH ? AND k = ?
            ORDER BY v.distance
        """
        params = [vec_bytes, k * 3]
        
        cur = self._conn.execute(sql, params)
        results = [(row[0], row[1]) for row in cur.fetchall()]
        
        if model_id or filters:
            filtered = []
            for node_id, distance in results:
                if model_id:
                    cur = self._conn.execute(
                        "SELECT model_id FROM vector_index WHERE node_id = ?", (node_id,)
                    )
                    row = cur.fetchone()
                    if not row or row[0] != model_id:
                        continue
                
                if filters:
                    cur = self._conn.execute(
                        "SELECT provenance FROM nodes WHERE id = ? AND tx_to IS NULL", (node_id,)
                    )
                    row = cur.fetchone()
                    if not row:
                        continue
                    provenance = __import__('msgpack').unpackb(row[0], raw=False)
                    match = True
                    for key, value in filters.items():
                        if provenance.get(key) != value:
                            match = False
                            break
                    if not match:
                        continue
                
                filtered.append((node_id, distance))
            return filtered[:k]
        
        return results[:k]
    
    def search_fts(
        self,
        query: str,
        k: int = 10,
        scope: Optional[MemoryScope] = None,
        layer: Optional[MemoryLayer] = None,
    ) -> list[tuple[bytes, float, str]]:
        conditions = ["n.tx_to IS NULL"]
        params = [query]
        
        if scope:
            conditions.append("n.scope = ?")
            params.append(scope.value)
        if layer:
            conditions.append("n.layer = ?")
            params.append(layer.value)
        
        where_clause = " AND ".join(conditions)
        
        sql = f"""
            SELECT n.id, bm25(nodes_fts) as rank, 
                   nodes_fts.summary as summary
            FROM nodes_fts
            JOIN nodes n ON nodes_fts.node_id = lower(hex(n.id))
            WHERE nodes_fts MATCH ? 
              AND {where_clause}
            ORDER BY rank
            LIMIT ?
        """
        params.append(k)
        
        cur = self._conn.execute(sql, params)
        return [(row[0], row[1], row[2]) for row in cur.fetchall()]
    
    def create_session(self, session_data: dict) -> bytes:
        import uuid
        session_id = uuid.uuid4().bytes
        now = int(time.time() * 1000)
        
        with self.transaction() as cur:
            cur.execute("""
                INSERT INTO sessions (id, agent_id, user_id, project_id, started_at, token_budget, state)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                session_id,
                session_data['agent_id'],
                session_data.get('user_id'),
                session_data.get('project_id'),
                now,
                session_data.get('token_budget', 8000),
                msgpack.packb(session_data.get('state', {}), use_bin_type=True),
            ))
        
        self._publish_event('session.started', session_id=session_id, payload=session_data)
        return session_id
    
    def end_session(self, session_id: bytes, summary: str):
        now = int(time.time() * 1000)
        with self.transaction() as cur:
            cur.execute("""
                UPDATE sessions SET ended_at = ?, summary = ? WHERE id = ?
            """, (now, summary, session_id))
        
        self._publish_event('session.ended', session_id=session_id, payload={'summary': summary})
    
    def log_consolidation(self, cycle_type: str, nodes_processed: int, nodes_promoted: int,
                          nodes_consolidated: int, nodes_forgotten: int, duration_ms: int,
                          details: str = None):
        now = int(time.time() * 1000)
        with self.transaction() as cur:
            cur.execute("""
                INSERT INTO consolidation_log (timestamp, cycle_type, nodes_processed, 
                    nodes_promoted, nodes_consolidated, nodes_forgotten, duration_ms, details)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (now, cycle_type, nodes_processed, nodes_promoted, nodes_consolidated,
                  nodes_forgotten, duration_ms, details))
    
    def log_event(self, event_type: str, source: str, node_id: bytes = None,
                  edge_id: bytes = None, session_id: bytes = None, payload: dict = None):
        import json
        now = int(time.time() * 1000)
        with self.transaction() as cur:
            cur.execute("""
                INSERT INTO event_log (timestamp, event_type, source, node_id, edge_id, 
                    session_id, payload, processed)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0)
            """, (now, event_type, source, node_id, edge_id, session_id,
                  json.dumps(payload) if payload else None))
    
    def _publish_event(self, event_type: str, **kwargs):
        """Publish event to event bus if enabled."""
        if not self.config.events_enabled:
            return
        
        try:
            from minerva.events import get_event_bus, Event, EventType
            event_bus = get_event_bus()
            
            try:
                event_type_enum = EventType(event_type)
            except ValueError:
                return
            
            event = Event(
                type=event_type_enum,
                source="store",
                **kwargs
            )
            event_bus.publish(event)
        except ImportError:
            pass
    
    def vacuum(self):
        self._conn.execute("VACUUM")
    
    def analyze(self):
        self._conn.execute("ANALYZE")
    
    def checkpoint_wal(self):
        self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    
    def get_stats(self) -> dict:
        """Get database statistics."""
        stats = {}
        
        cur = self._conn.execute("SELECT COUNT(*) FROM nodes WHERE tx_to IS NULL")
        stats['total_nodes'] = cur.fetchone()[0]
        
        cur = self._conn.execute("SELECT COUNT(*) FROM edges WHERE tx_to IS NULL")
        stats['total_edges'] = cur.fetchone()[0]
        
        cur = self._conn.execute("SELECT layer, COUNT(*) FROM nodes WHERE tx_to IS NULL GROUP BY layer")
        stats['nodes_by_layer'] = dict(cur.fetchall())
        
        cur = self._conn.execute("SELECT scope, COUNT(*) FROM nodes WHERE tx_to IS NULL GROUP BY scope")
        stats['nodes_by_scope'] = dict(cur.fetchall())
        
        cur = self._conn.execute("SELECT type, COUNT(*) FROM nodes WHERE tx_to IS NULL GROUP BY type")
        stats['nodes_by_type'] = dict(cur.fetchall())
        
        return stats
    
    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


_store: Optional[MinervaStore] = None


def get_store() -> MinervaStore:
    global _store
    if _store is None:
        _store = MinervaStore()
    return _store
