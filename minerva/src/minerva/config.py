"""
Minerva V2 Configuration System - Enhanced with runtime hot-reload
"""

from __future__ import annotations
import os
import json
import time
import threading
from pathlib import Path
from pydantic import Field, validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional, Callable
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


class MinervaConfig(BaseSettings):
    """Global Minerva V2 configuration with environment variable support and hot-reload."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="MINERVA_",
        case_sensitive=False,
        extra="ignore",
    )
    
    # ============================================================
    # Paths
    # ============================================================
    data_dir: Path = Field(
        default=Path(os.environ.get("MINERVA_DATA_DIR", "E:/Minerva V2/data")),
        description="Root data directory for all Minerva data"
    )
    db_path: Path = Field(
        default=Path("minerva.db"),
        description="Main SQLite database file (relative to data_dir)"
    )
    vector_store_path: Path = Field(
        default=Path("vectors"),
        description="Vector store directory (relative to data_dir)"
    )
    cold_storage_path: Path = Field(
        default=Path("cold"),
        description="Cold storage for raw media files (relative to data_dir)"
    )
    logs_dir: Path = Field(
        default=Path("logs"),
        description="Logs directory (relative to data_dir)"
    )
    config_file: Path = Field(
        default=Path("config.json"),
        description="Runtime config file for hot-reload"
    )
    
    # ============================================================
    # Embedding Configuration
    # ============================================================
    embedding_model: str = Field(
        default="bge-m3",
        description="Embedding model: bge-m3 | qwen3-embedding-8b | jina-v3 | all-MiniLM-L6-v2"
    )
    embedding_dim: int = Field(default=1024, description="Embedding dimension (bge-m3=1024)")
    embedding_device: str = Field(default="cpu", description="cpu | cuda | directml")
    embedding_batch_size: int = Field(default=32)
    embedding_max_length: int = Field(default=8192)
    embedding_onnx_path: Optional[Path] = Field(default=None, description="Local ONNX model path")
    embedding_warmup_enabled: bool = Field(default=True, description="Pre-warm embedding index on startup")
    embedding_cache_size: int = Field(default=10000, description="LRU cache for embeddings")
    
    # ============================================================
    # LLM Gateway Configuration
    # ============================================================
    llm_provider: str = Field(default="openrouter", description="openrouter | openai | anthropic | ollama | lmstudio | custom")
    llm_base_url: str = Field(default="https://openrouter.ai/api/v1")
    llm_api_key: str = Field(default="")
    llm_model: str = Field(default="anthropic/claude-3.5-sonnet", description="Default LLM for extraction/synthesis")
    llm_small_model: str = Field(default="anthropic/claude-3.5-haiku", description="Fast/cheap model for classification")
    llm_max_tokens: int = Field(default=8192)
    llm_temperature: float = Field(default=0.1)
    llm_timeout: int = Field(default=120)
    llm_max_retries: int = Field(default=3)
    
    # Multi-provider pool (for cost/latency routing)
    llm_pool: dict = Field(default_factory=dict, description="Dict of provider configs")
    
    # ============================================================
    # Vector Engine (sqlite-vec / FAISS / LanceDB)
    # ============================================================
    vector_backend: str = Field(default="sqlite-vec", description="sqlite-vec | faiss | lancedb")
    vector_hnsw_m: int = Field(default=16)
    vector_hnsw_ef_construction: int = Field(default=200)
    vector_hnsw_ef_search: int = Field(default=64)
    vector_pq_bits: int = Field(default=8, description="Product quantization bits")
    vector_pq_segments: int = Field(default=64, description="PQ segments for IVFPQ")
    vector_ivf_nlist: int = Field(default=100, description="IVF nlist for FAISS")
    vector_shard_size: int = Field(default=100000, description="Vectors per shard")
    vector_incremental_update: bool = Field(default=True, description="Use incremental index updates")
    vector_rebuild_threshold: float = Field(default=0.3, description="Rebuild index after 30% updates")
    
    # ============================================================
    # Graph Engine
    # ============================================================
    graph_backend: str = Field(default="sqlite", description="sqlite | kuzu | falkordb")
    graph_max_hops: int = Field(default=3, description="Max hops for graph traversal")
    graph_community_algorithm: str = Field(default="leiden", description="leiden | louvain")
    graph_community_resolution: float = Field(default=1.0, description="Community detection resolution")
    graph_async_traversal: bool = Field(default=True, description="Async graph traversal")
    
    # ============================================================
    # FTS Engine
    # ============================================================
    fts_tokenizer: str = Field(default="unicode61", description="unicode61 | porter | simple")
    fts_bm25_k1: float = Field(default=1.2)
    fts_bm25_b: float = Field(default=0.75)
    fts_fuzzy_enabled: bool = Field(default=True, description="Enable fuzzy matching")
    fts_fuzzy_max_edit: int = Field(default=2, description="Max edit distance for fuzzy")
    
    # ============================================================
    # Memory Lifecycle (BEAM) - Enhanced
    # ============================================================
    working_memory_ttl_hours: int = Field(default=24, description="Working memory auto-promote TTL")
    working_memory_max_tokens: int = Field(default=8000, description="Max tokens in working memory")
    working_memory_soft_limit: float = Field(default=0.8, description="Trigger consolidation at 80% capacity")
    episodic_compression_ratio: float = Field(default=0.3, description="Target compression for episodic")
    episodic_cluster_min_size: int = Field(default=3, description="Min episodes to form cluster")
    episodic_cluster_similarity: float = Field(default=0.7, description="Min similarity for clustering")
    semantic_promotion_threshold: float = Field(default=0.7, description="Importance threshold for semantic promotion")
    consolidation_interval_minutes: int = Field(default=30, description="Background consolidation interval (minutes)")
    consolidation_batch_size: int = Field(default=100, description="Nodes per consolidation batch")
    dream_cycle_enabled: bool = Field(default=True, description="Enable offline dream cycle")
    dream_cycle_schedule: str = Field(default="0 3 * * *", description="Cron schedule for dream cycle (daily 3AM)")
    dream_cycle_max_duration_min: int = Field(default=60, description="Max dream cycle duration")
    forgetting_enabled: bool = Field(default=True)
    forgetting_min_importance: float = Field(default=0.1)
    forgetting_max_age_days: int = Field(default=365)
    forgetting_decay_rate: float = Field(default=0.01, description="Importance decay per day")
    
    # ============================================================
    # Event-Driven Consolidation (NEW)
    # ============================================================
    events_enabled: bool = Field(default=True, description="Enable event-driven consolidation")
    events_queue_size: int = Field(default=10000, description="Max events in queue")
    events_history_size: int = Field(default=50000, description="Max events in history")
    events_async_processing: bool = Field(default=True, description="Async event processing")
    events_batch_flush_interval: int = Field(default=5, description="Seconds between batch flushes")
    
    # ============================================================
    # Hybrid Search (Enhanced)
    # ============================================================
    hybrid_vector_weight: float = Field(default=0.5, description="Weight for vector results")
    hybrid_fts_weight: float = Field(default=0.3, description="Weight for FTS results")
    hybrid_graph_weight: float = Field(default=0.2, description="Weight for graph proximity")
    hybrid_rrf_k: int = Field(default=60, description="RRF constant k")
    hybrid_cascade_enabled: bool = Field(default=True, description="Enable cascade re-ranking")
    hybrid_cache_enabled: bool = Field(default=True, description="Cache hybrid search results")
    hybrid_cache_ttl_seconds: int = Field(default=300, description="Hybrid cache TTL")
    
    # ============================================================
    # Dual-Track Memory (EverOS)
    # ============================================================
    agent_memory_enabled: bool = Field(default=True)
    user_memory_enabled: bool = Field(default=True)
    dual_track_isolation: bool = Field(default=True, description="Strict scope isolation")
    dual_track_merge_policy: str = Field(default="prefer_agent", description="prefer_agent | prefer_user | merge")
    
    # ============================================================
    # Evolution Engine
    # ============================================================
    evolution_enabled: bool = Field(default=True)
    evolution_max_experiments: int = Field(default=5, description="Concurrent experiments")
    evolution_benchmark_suite: list[str] = Field(default=["locomo", "beam", "custom"])
    evolution_min_improvement: float = Field(default=0.02, description="Min relative improvement to accept")
    evolution_guard_metric: str = Field(default="recall_at_5", description="Metric to guard against regression")
    
    # ============================================================
    # Multi-Modal Understanding
    # ============================================================
    multimodal_enabled: bool = Field(default=True)
    
    # Code Understanding (Understand-Anything)
    code_understanding_enabled: bool = Field(default=True)
    code_tree_sitter_languages: list[str] = Field(default=[
        "python", "javascript", "typescript", "rust", "go", "java", "cpp", "c", "csharp"
    ])
    code_analysis_batch_size: int = Field(default=20)
    code_analysis_concurrency: int = Field(default=4)
    code_incremental_enabled: bool = Field(default=True)
    code_max_file_size_kb: int = Field(default=500)
    
    # Visual
    visual_clip_model: str = Field(default="openai/clip-vit-large-patch14")
    visual_scene_threshold: float = Field(default=0.3)
    visual_ocr_enabled: bool = Field(default=True)
    visual_chart_detection: bool = Field(default=True)
    
    # Audio
    audio_whisper_model: str = Field(default="large-v3")
    audio_vad_enabled: bool = Field(default=True)
    audio_diarization: bool = Field(default=True)
    
    # Video
    video_keyframe_interval: int = Field(default=5, description="Seconds between keyframes")
    video_max_duration_min: int = Field(default=60)
    
    # ============================================================
    # Protocol Servers
    # ============================================================
    mcp_enabled: bool = Field(default=True)
    mcp_transport: str = Field(default="stdio", description="stdio | sse | streamable-http")
    mcp_sse_port: int = Field(default=8080)
    mcp_http_port: int = Field(default=8081)
    
    grpc_enabled: bool = Field(default=True)
    grpc_port: int = Field(default=50051)
    grpc_max_message_size: int = Field(default=100 * 1024 * 1024)
    
    http_enabled: bool = Field(default=True)
    http_host: str = Field(default="0.0.0.0")
    http_port: int = Field(default=8082)
    http_cors_enabled: bool = Field(default=True)
    
    # ============================================================
    # Observability
    # ============================================================
    otel_enabled: bool = Field(default=True)
    otel_endpoint: str = Field(default="http://localhost:4317")
    otel_service_name: str = Field(default="minerva")
    log_level: str = Field(default="INFO")
    log_format: str = Field(default="json", description="json | console")
    metrics_interval_seconds: int = Field(default=60)
    
    # ============================================================
    # Security
    # ============================================================
    mtls_enabled: bool = Field(default=False)
    mtls_cert_path: Optional[Path] = Field(default=None)
    mtls_key_path: Optional[Path] = Field(default=None)
    rbac_enabled: bool = Field(default=True)
    audit_log_enabled: bool = Field(default=True)
    
    # ============================================================
    # Hermes Integration
    # ============================================================
    hermes_enabled: bool = Field(default=True)
    hermes_plugin_path: Path = Field(default=Path("E:/Minerva V2/minerva-hermes-plugin"))
    hermes_data_dir: Path = Field(default=Path("~/.hermes").expanduser())
    hermes_replace_native: bool = Field(default=True, description="Replace Hermes native memory")
    
    # ============================================================
    # Computed properties
    # ============================================================
    @property
    def full_db_path(self) -> Path:
        return self.data_dir / self.db_path
    
    @property
    def full_vector_path(self) -> Path:
        return self.data_dir / self.vector_store_path
    
    @property
    def full_cold_path(self) -> Path:
        return self.data_dir / self.cold_storage_path
    
    @property
    def full_logs_path(self) -> Path:
        return self.data_dir / self.logs_dir
    
    @property
    def full_config_path(self) -> Path:
        return self.data_dir / self.config_file


class ConfigFileHandler(FileSystemEventHandler):
    """Watch config file for changes."""
    
    def __init__(self, config: MinervaConfig, callbacks: list[Callable] = None):
        self.config = config
        self.callbacks = callbacks or []
    
    def on_modified(self, event):
        if event.src_path == str(self.config.full_config_path):
            print(f"Config file changed: {event.src_path}")
            self._reload_config()
    
    def _reload_config(self):
        try:
            if self.config.full_config_path.exists():
                with open(self.config.full_config_path, 'r') as f:
                    overrides = json.load(f)
                
                for key, value in overrides.items():
                    if hasattr(self.config, key):
                        setattr(self.config, key, value)
                
                for callback in self.callbacks:
                    callback(self.config)
                
                print("Config reloaded successfully")
        except Exception as e:
            print(f"Config reload error: {e}")


class ConfigManager:
    """Manages config with hot-reload capability."""
    
    def __init__(self):
        self.config = MinervaConfig()
        self._observer: Optional[Observer] = None
        self._callbacks: list[Callable] = []
    
    def start_watching(self) -> None:
        """Start watching config file for changes."""
        if self._observer:
            return
        
        self.config.data_dir.mkdir(parents=True, exist_ok=True)
        
        handler = ConfigFileHandler(self.config, self._callbacks)
        self._observer = Observer()
        self._observer.schedule(handler, str(self.config.data_dir), recursive=False)
        self._observer.start()
    
    def stop_watching(self) -> None:
        """Stop watching config file."""
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None
    
    def on_config_change(self, callback: Callable) -> None:
        """Register config change callback."""
        self._callbacks.append(callback)
    
    def save_config(self) -> None:
        """Save current config to file."""
        self.config.data_dir.mkdir(parents=True, exist_ok=True)
        
        config_dict = {}
        for field_name in self.config.model_fields:
            value = getattr(self.config, field_name)
            if not field_name.startswith('_'):
                config_dict[field_name] = str(value) if isinstance(value, Path) else value
        
        with open(self.config.full_config_path, 'w') as f:
            json.dump(config_dict, f, indent=2)
    
    def reload(self) -> MinervaConfig:
        """Reload config from environment and file."""
        self.config = MinervaConfig()
        
        if self.config.full_config_path.exists():
            with open(self.config.full_config_path, 'r') as f:
                overrides = json.load(f)
            
            for key, value in overrides.items():
                if hasattr(self.config, key):
                    setattr(self.config, key, value)
        
        return self.config


# Global instances
_config_manager: Optional[ConfigManager] = None
_config: Optional[MinervaConfig] = None


def get_config() -> MinervaConfig:
    global _config
    if _config is None:
        _config = MinervaConfig()
    return _config


def get_config_manager() -> ConfigManager:
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager


def reload_config() -> MinervaConfig:
    global _config
    manager = get_config_manager()
    _config = manager.reload()
    return _config
