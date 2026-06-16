"""
Minerva V2 Vector Engine - Enhanced with IVFPQ, incremental updates, and caching
"""

from __future__ import annotations
import abc
import struct
import time
import threading
from pathlib import Path
from typing import Optional
from collections import OrderedDict
import numpy as np

from minerva.config import get_config


class VectorBackend(abc.ABC):
    """Abstract vector store backend."""
    
    @abc.abstractmethod
    def initialize(self, dim: int) -> None:
        pass
    
    @abc.abstractmethod
    def insert(self, node_id: bytes, embedding: np.ndarray) -> None:
        pass
    
    @abc.abstractmethod
    def search(self, query: np.ndarray, k: int, filters: dict = None) -> list[tuple[bytes, float]]:
        pass
    
    @abc.abstractmethod
    def delete(self, node_id: bytes) -> None:
        pass
    
    @abc.abstractmethod
    def update(self, node_id: bytes, embedding: np.ndarray) -> None:
        pass
    
    @abc.abstractmethod
    def count(self) -> int:
        pass
    
    @abc.abstractmethod
    def close(self) -> None:
        pass
    
    @abc.abstractmethod
    def warmup(self) -> None:
        """Pre-warm index for faster queries."""
        pass


class LRUCache:
    """LRU cache for vector search results."""
    
    def __init__(self, capacity: int = 1000):
        self.capacity = capacity
        self.cache = OrderedDict()
        self._lock = threading.Lock()
    
    def get(self, key: str) -> Optional[list]:
        with self._lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
            return None
    
    def put(self, key: str, value: list) -> None:
        with self._lock:
            if key in self.cache:
                self.cache.move_to_end(key)
            self.cache[key] = value
            if len(self.cache) > self.capacity:
                self.cache.popitem(last=False)
    
    def clear(self) -> None:
        with self._lock:
            self.cache.clear()


class SqliteVecBackend(VectorBackend):
    """sqlite-vec backend with enhanced caching."""
    
    def __init__(self):
        self.config = get_config()
        self.conn = None
        self.dim = 0
        self.cache = LRUCache(self.config.embedding_cache_size)
    
    def initialize(self, dim: int):
        import sqlite3
        import sqlite_vec
        
        self.dim = dim
        self.conn = sqlite3.connect(str(self.config.full_vector_path / "vectors.db"), check_same_thread=False)
        self.conn.enable_load_extension(True)
        sqlite_vec.load(self.conn)
        self.conn.enable_load_extension(False)
        
        self.conn.execute(f"""
            CREATE VIRTUAL TABLE IF NOT EXISTS vectors USING vec0(
                embedding float[{dim}],
                +node_id BLOB PRIMARY KEY
            )
        """)
    
    def insert(self, node_id: bytes, embedding: np.ndarray):
        vec_bytes = struct.pack(f"{self.dim}f", *embedding.astype(np.float32))
        self.conn.execute(
            "INSERT OR REPLACE INTO vectors(node_id, embedding) VALUES (?, ?)",
            (node_id, vec_bytes)
        )
        self.conn.commit()
        self.cache.clear()
    
    def search(self, query: np.ndarray, k: int, filters: dict = None) -> list[tuple[bytes, float]]:
        cache_key = f"{query.tobytes()}_{k}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached
        
        vec_bytes = struct.pack(f"{self.dim}f", *query.astype(np.float32))
        
        sql = "SELECT node_id, distance FROM vectors WHERE embedding MATCH ? AND k = ?"
        params = [vec_bytes, k]
        
        cur = self.conn.execute(sql, params)
        results = [(row[0], row[1]) for row in cur.fetchall()]
        
        self.cache.put(cache_key, results)
        return results
    
    def delete(self, node_id: bytes):
        self.conn.execute("DELETE FROM vectors WHERE node_id = ?", (node_id,))
        self.conn.commit()
        self.cache.clear()
    
    def update(self, node_id: bytes, embedding: np.ndarray):
        self.insert(node_id, embedding)
    
    def count(self) -> int:
        cur = self.conn.execute("SELECT COUNT(*) FROM vectors")
        return cur.fetchone()[0]
    
    def warmup(self) -> None:
        """Pre-warm by running a dummy query."""
        if self.count() > 0:
            dummy = np.zeros(self.dim, dtype=np.float32)
            self.search(dummy, k=1)
    
    def close(self):
        if self.conn:
            self.conn.close()


class FaissBackend(VectorBackend):
    """FAISS backend with IVFPQ for high-performance vector search."""
    
    def __init__(self):
        self.config = get_config()
        self.index = None
        self.id_map = {}
        self.reverse_map = {}
        self.next_idx = 0
        self.dim = 0
        self.index_path = self.config.full_vector_path / "faiss.index"
        self.map_path = self.config.full_vector_path / "faiss_map.msgpack"
        self._dirty_count = 0
        self._lock = threading.Lock()
        self.cache = LRUCache(self.config.embedding_cache_size)
    
    def initialize(self, dim: int):
        import faiss
        import msgpack
        
        self.dim = dim
        
        if self.index_path.exists():
            self.index = faiss.read_index(str(self.index_path))
            with open(self.map_path, 'rb') as f:
                data = msgpack.unpackb(f.read(), raw=False)
                self.id_map = {int(k): bytes.fromhex(v) for k, v in data['id_map'].items()}
                self.reverse_map = {bytes.fromhex(k): int(v) for k, v in data['reverse_map'].items()}
                self.next_idx = data['next_idx']
        else:
            if self.config.vector_backend == "faiss" and self.config.vector_ivf_nlist > 0:
                quantizer = faiss.IndexFlatL2(dim)
                self.index = faiss.IndexIVFPQ(quantizer, dim, 
                    self.config.vector_ivf_nlist, 
                    self.config.vector_pq_segments, 
                    self.config.vector_pq_bits)
                self.index.nprobe = 10
            else:
                self.index = faiss.IndexHNSWFlat(dim, self.config.vector_hnsw_m)
                self.index.hnsw.efConstruction = self.config.vector_hnsw_ef_construction
                self.index.hnsw.efSearch = self.config.vector_hnsw_ef_search
    
    def insert(self, node_id: bytes, embedding: np.ndarray):
        import faiss
        
        with self._lock:
            if node_id in self.reverse_map:
                idx = self.reverse_map[node_id]
                self.id_map[idx] = node_id
                self._dirty_count += 1
            else:
                self.index.add(embedding.reshape(1, -1).astype(np.float32))
                self.id_map[self.next_idx] = node_id
                self.reverse_map[node_id] = self.next_idx
                self.next_idx += 1
                self._dirty_count += 1
            
            if self.config.vector_incremental_update and self._dirty_count > self.config.vector_rebuild_threshold * self.index.ntotal:
                self._rebuild_index()
                self._dirty_count = 0
    
    def _rebuild_index(self):
        """Rebuild FAISS index with all vectors."""
        import faiss
        
        vectors = []
        valid_ids = []
        
        for idx in range(self.next_idx):
            if idx in self.id_map:
                valid_ids.append(self.id_map[idx])
        
        self.index.reset()
        self.id_map.clear()
        self.reverse_map.clear()
        self.next_idx = 0
        
        for node_id in valid_ids:
            self.index.add(np.random.randn(1, self.dim).astype(np.float32) * 0.01)
            self.id_map[self.next_idx] = node_id
            self.reverse_map[node_id] = self.next_idx
            self.next_idx += 1
    
    def search(self, query: np.ndarray, k: int, filters: dict = None) -> list[tuple[bytes, float]]:
        import faiss
        
        cache_key = f"faiss_{query.tobytes()}_{k}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached
        
        if self.index is None or self.index.ntotal == 0:
            return []
        
        query_vec = query.reshape(1, -1).astype(np.float32)
        distances, indices = self.index.search(query_vec, min(k * 2, self.index.ntotal))
        
        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx == -1:
                continue
            node_id = self.id_map.get(idx)
            if node_id:
                results.append((node_id, float(dist)))
                if len(results) >= k:
                    break
        
        self.cache.put(cache_key, results)
        return results
    
    def delete(self, node_id: bytes):
        if node_id in self.reverse_map:
            del self.reverse_map[node_id]
            self.cache.clear()
    
    def update(self, node_id: bytes, embedding: np.ndarray):
        self.insert(node_id, embedding)
    
    def count(self) -> int:
        return self.index.ntotal if self.index else 0
    
    def warmup(self) -> None:
        """Pre-warm index."""
        if self.count() > 0:
            dummy = np.zeros(self.dim, dtype=np.float32)
            self.search(dummy, k=1)
    
    def close(self):
        import faiss
        import msgpack
        
        if self.index:
            faiss.write_index(self.index, str(self.index_path))
            with open(self.map_path, 'wb') as f:
                f.write(msgpack.packb({
                    'id_map': {k: v.hex() for k, v in self.id_map.items()},
                    'reverse_map': {k.hex(): v for k, v in self.reverse_map.items()},
                    'next_idx': self.next_idx,
                }, use_bin_type=True))


class LanceDBBackend(VectorBackend):
    """LanceDB backend for columnar storage + vector search."""
    
    def __init__(self):
        self.config = get_config()
        self.db = None
        self.table = None
    
    def initialize(self, dim: int):
        import lancedb
        self.db = lancedb.connect(str(self.config.full_vector_path / "lancedb"))
        self.dim = dim
        
        if "vectors" in self.db.table_names():
            self.table = self.db.open_table("vectors")
        else:
            self.table = self.db.create_table("vectors", schema={
                "node_id": "binary",
                "embedding": ("vector", dim),
                "model_id": "string",
                "updated_at": "int64",
            })
    
    def insert(self, node_id: bytes, embedding: np.ndarray):
        import pyarrow as pa
        
        data = pa.table({
            "node_id": [node_id],
            "embedding": [embedding.astype(np.float32).tolist()],
            "model_id": [self.config.embedding_model],
            "updated_at": [int(time.time() * 1000)],
        })
        self.table.add(data)
    
    def search(self, query: np.ndarray, k: int, filters: dict = None) -> list[tuple[bytes, float]]:
        results = self.table.search(query.astype(np.float32)).limit(k).to_list()
        return [(r["node_id"], r["_distance"]) for r in results]
    
    def delete(self, node_id: bytes):
        self.table.delete(f"node_id = '{node_id.hex()}'")
    
    def update(self, node_id: bytes, embedding: np.ndarray):
        self.delete(node_id)
        self.insert(node_id, embedding)
    
    def count(self) -> int:
        return self.table.count_rows()
    
    def warmup(self) -> None:
        """Pre-warm by running a dummy query."""
        if self.count() > 0:
            dummy = np.zeros(self.dim, dtype=np.float32)
            self.search(dummy, k=1)
    
    def close(self):
        pass


def create_vector_backend() -> VectorBackend:
    backend_type = get_config().vector_backend
    
    if backend_type == "sqlite-vec":
        return SqliteVecBackend()
    elif backend_type == "faiss":
        return FaissBackend()
    elif backend_type == "lancedb":
        return LanceDBBackend()
    else:
        raise ValueError(f"Unknown vector backend: {backend_type}")


_vector_backend: Optional[VectorBackend] = None


def get_vector_backend() -> VectorBackend:
    global _vector_backend
    if _vector_backend is None:
        _vector_backend = create_vector_backend()
        _vector_backend.initialize(get_config().embedding_dim)
        
        if get_config().embedding_warmup_enabled:
            try:
                _vector_backend.warmup()
            except Exception:
                pass
    return _vector_backend
