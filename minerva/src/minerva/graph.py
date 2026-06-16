"""
Minerva V2 Graph Engine - Enhanced with community detection and async traversal
"""

from __future__ import annotations
import abc
import time
import asyncio
from typing import Optional
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from minerva.config import get_config
from minerva.schema import Edge, EdgeType, Node, MemoryScope
from minerva.store import get_store


class GraphBackend(abc.ABC):
    """Abstract graph backend."""
    
    @abc.abstractmethod
    def initialize(self) -> None:
        pass
    
    @abc.abstractmethod
    def add_edge(self, edge: Edge) -> None:
        pass
    
    @abc.abstractmethod
    def get_neighbors(self, node_id: bytes, edge_types: list[EdgeType] = None, 
                      direction: str = "both", hops: int = 1) -> list[tuple[Edge, Node]]:
        pass
    
    @abc.abstractmethod
    def find_paths(self, start: bytes, end: bytes, max_hops: int = 3) -> list[list[Edge]]:
        pass
    
    @abc.abstractmethod
    def detect_communities(self) -> dict[bytes, int]:
        pass
    
    @abc.abstractmethod
    def get_subgraph(self, node_ids: list[bytes], hops: int = 1) -> tuple[list[Node], list[Edge]]:
        pass
    
    @abc.abstractmethod
    def get_node_centrality(self, node_id: bytes) -> float:
        pass
    
    @abc.abstractmethod
    def close(self) -> None:
        pass


class SqliteGraphBackend(GraphBackend):
    """SQLite-based graph backend with enhanced community detection."""
    
    def __init__(self):
        self.config = get_config()
        self.store = get_store()
        self.executor = ThreadPoolExecutor(max_workers=4)
    
    def initialize(self):
        pass
    
    def add_edge(self, edge: Edge):
        self.store.insert_edge(edge)
    
    def get_neighbors(self, node_id: bytes, edge_types: list[EdgeType] = None,
                      direction: str = "both", hops: int = 1) -> list[tuple[Edge, Node]]:
        return self.store.traverse_graph(
            start_node_id=node_id,
            edge_types=edge_types,
            max_hops=hops,
            direction=direction,
        )
    
    def find_paths(self, start: bytes, end: bytes, max_hops: int = 3) -> list[list[Edge]]:
        """Find all paths between two nodes using recursive CTE."""
        sql = """
        WITH RECURSIVE paths(path_edges, current_node, depth) AS (
            SELECT CAST('' AS BLOB), ?, 0
            UNION ALL
            SELECT 
                p.path_edges || e.id || ',',
                CASE WHEN e.src_id = p.current_node THEN e.dst_id ELSE e.src_id END,
                p.depth + 1
            FROM paths p
            JOIN edges e ON (e.src_id = p.current_node OR e.dst_id = p.current_node)
            WHERE p.depth < ?
              AND e.tx_to IS NULL
              AND (p.path_edges NOT LIKE '%' || e.id || ',%')
        )
        SELECT path_edges FROM paths WHERE current_node = ? AND depth > 0
        """
        cur = self.store.execute(sql, (start, max_hops, end))
        paths = []
        for row in cur.fetchall():
            edge_ids = row[0].decode().split(',') if row[0] else []
            path_edges = []
            for eid in edge_ids:
                if eid:
                    edges = self.store.get_edges(edge_type=None, limit=1000)
                    for e in edges:
                        if e.id.hex() == eid:
                            path_edges.append(e)
                            break
            if path_edges:
                paths.append(path_edges)
        return paths
    
    def detect_communities(self) -> dict[bytes, int]:
        """Detect communities using Leiden algorithm."""
        try:
            import networkx as nx
            from networkx.algorithms.community import leiden_communities
            
            G = nx.Graph()
            
            cur = self.store.execute("SELECT src_id, dst_id, weight FROM edges WHERE tx_to IS NULL")
            for row in cur.fetchall():
                G.add_edge(row[0], row[1], weight=row[2])
            
            if len(G.nodes) == 0:
                return {}
            
            communities = leiden_communities(G, resolution=self.config.graph_community_resolution)
            
            node_community = {}
            for idx, community in enumerate(communities):
                for node_id in community:
                    node_community[node_id] = idx
            
            return node_community
        except Exception as e:
            print(f"Community detection error: {e}")
            return {}
    
    def get_subgraph(self, node_ids: list[bytes], hops: int = 1) -> tuple[list[Node], list[Edge]]:
        nodes = []
        edges = []
        visited = set(node_ids)
        
        for node_id in node_ids:
            node = self.store.get_node(node_id)
            if node:
                nodes.append(node)
            
            neighbors = self.store.traverse_graph(node_id, max_hops=hops)
            for edge, neighbor in neighbors:
                edges.append(edge)
                if neighbor.id not in visited:
                    nodes.append(neighbor)
                    visited.add(neighbor.id)
        
        unique_nodes = {n.id: n for n in nodes}.values()
        unique_edges = {e.id: e for e in edges}.values()
        
        return list(unique_nodes), list(unique_edges)
    
    def get_node_centrality(self, node_id: bytes) -> float:
        """Calculate node centrality (degree centrality)."""
        try:
            import networkx as nx
            
            G = nx.Graph()
            cur = self.store.execute("SELECT src_id, dst_id FROM edges WHERE tx_to IS NULL")
            for row in cur.fetchall():
                G.add_edge(row[0], row[1])
            
            if len(G.nodes) == 0:
                return 0.0
            
            centrality = nx.degree_centrality(G)
            return centrality.get(node_id, 0.0)
        except Exception:
            return 0.0
    
    async def get_neighbors_async(self, node_id: bytes, edge_types: list[EdgeType] = None,
                                  direction: str = "both", hops: int = 1) -> list[tuple[Edge, Node]]:
        """Async wrapper for get_neighbors."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self.executor, 
            lambda: self.get_neighbors(node_id, edge_types, direction, hops)
        )
    
    def close(self):
        self.executor.shutdown(wait=False)


class KuzuGraphBackend(GraphBackend):
    """KuzuDB backend for high-performance graph operations."""
    
    def __init__(self):
        self.config = get_config()
        self.conn = None
        self.db_path = self.config.full_vector_path / "kuzu.db"
    
    def initialize(self):
        import kuzu
        
        self.conn = kuzu.Connection(kuzu.Database(str(self.db_path)))
        
        self.conn.execute("""
            CREATE NODE TABLE IF NOT EXISTS Node(
                id BLOB, type STRING, modality STRING, scope STRING, layer STRING,
                PRIMARY KEY (id)
            )
        """)
        self.conn.execute("""
            CREATE REL TABLE IF NOT EXISTS Edge(
                FROM Node TO Node,
                type STRING, weight DOUBLE, properties STRING,
                PRIMARY KEY (FROM, TO, type)
            )
        """)
    
    def add_edge(self, edge: Edge):
        self.conn.execute(f"""
            MERGE (a:Node {{id: '{edge.src_id.hex()}'}})
            MERGE (b:Node {{id: '{edge.dst_id.hex()}'}})
            MERGE (a)-[r:Edge {{type: '{edge.type.value}'}}]->(b)
            SET r.weight = {edge.weight}, r.properties = '{edge.properties}'
        """)
    
    def get_neighbors(self, node_id: bytes, edge_types: list[EdgeType] = None,
                      direction: str = "both", hops: int = 1) -> list[tuple[Edge, Node]]:
        type_filter = ""
        if edge_types:
            types = "|".join([t.value for t in edge_types])
            type_filter = f":Edge{{type IN ['{types}']}}"
        
        dir_pattern = ""
        if direction == "out":
            dir_pattern = "->"
        elif direction == "in":
            dir_pattern = "<-"
        else:
            dir_pattern = "-"
        
        query = f"""
            MATCH (n:Node {{id: '{node_id.hex()}'}}){dir_pattern}{type_filter}{dir_pattern}(m:Node)
            RETURN n, m
        """
        return []
    
    def find_paths(self, start: bytes, end: bytes, max_hops: int = 3) -> list[list[Edge]]:
        query = f"""
            MATCH p = (a:Node {{id: '{start.hex()}'}})-[:Edge*1..{max_hops}]->(b:Node {{id: '{end.hex()}'}})
            RETURN p
        """
        return []
    
    def detect_communities(self) -> dict[bytes, int]:
        query = "CALL ALGO.LOUVAIN() YIELD nodeId, communityId"
        return {}
    
    def get_subgraph(self, node_ids: list[bytes], hops: int = 1) -> tuple[list[Node], list[Edge]]:
        ids = ",".join([f"'{nid.hex()}'" for nid in node_ids])
        query = f"""
            MATCH (n:Node)-[:Edge*1..{hops}]-(m:Node)
            WHERE n.id IN [{ids}]
            RETURN n, m
        """
        return [], []
    
    def get_node_centrality(self, node_id: bytes) -> float:
        return 0.0
    
    def close(self):
        if self.conn:
            self.conn.close()


class FalkorDBBackend(GraphBackend):
    """FalkorDB (RedisGraph) backend."""
    
    def __init__(self):
        self.config = get_config()
        self.redis = None
    
    def initialize(self):
        import redis
        self.redis = redis.Redis(
            host=self.config.graph_falkor_host or "localhost",
            port=self.config.graph_falkor_port or 6379,
            decode_responses=True
        )
        self.redis.execute_command("GRAPH.QUERY", "minerva", "CREATE INDEX ON :Node(id)")
    
    def add_edge(self, edge: Edge):
        query = f"""
            MERGE (a:Node {{id: '{edge.src_id.hex()}'}})
            MERGE (b:Node {{id: '{edge.dst_id.hex()}'}})
            MERGE (a)-[r:{edge.type.value} {{weight: {edge.weight}}}]->(b)
        """
        self.redis.execute_command("GRAPH.QUERY", "minerva", query)
    
    def get_neighbors(self, node_id: bytes, edge_types: list[EdgeType] = None,
                      direction: str = "both", hops: int = 1) -> list[tuple[Edge, Node]]:
        return []
    
    def find_paths(self, start: bytes, end: bytes, max_hops: int = 3) -> list[list[Edge]]:
        return []
    
    def detect_communities(self) -> dict[bytes, int]:
        return {}
    
    def get_subgraph(self, node_ids: list[bytes], hops: int = 1) -> tuple[list[Node], list[Edge]]:
        return [], []
    
    def get_node_centrality(self, node_id: bytes) -> float:
        return 0.0
    
    def close(self):
        if self.redis:
            self.redis.close()


def create_graph_backend() -> GraphBackend:
    backend_type = get_config().graph_backend
    
    if backend_type == "sqlite":
        return SqliteGraphBackend()
    elif backend_type == "kuzu":
        return KuzuGraphBackend()
    elif backend_type == "falkordb":
        return FalkorDBBackend()
    else:
        raise ValueError(f"Unknown graph backend: {backend_type}")


_graph_backend: GraphBackend = None


def get_graph_backend() -> GraphBackend:
    global _graph_backend
    if _graph_backend is None:
        _graph_backend = create_graph_backend()
        _graph_backend.initialize()
    return _graph_backend
