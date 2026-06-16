"""CIP Hermes v2 Evolution Organs.

Five LLM-driven organs forming a continuous evolution pipeline:
    饕餮 (Taotie)  → 女娲 (Nuwa)  → 达尔文 (Darwin) → 进化池 (Pool) → 守卫 (Guard)
    Ingest/DNA       Candidate        Variant           Sandbox        Promotion
                     Generation       Mutation           Validation     Decision
"""

from .base import BaseOrgan, OrganContext, OrganState
from .taotie import Taotie
from .nuwa import Nuwa
from .darwin import Darwin
from .pool import Pool
from .guard import Guard
from .life import Life

__all__ = [
    "BaseOrgan",
    "OrganContext",
    "OrganState",
    "Taotie",
    "Nuwa",
    "Darwin",
    "Pool",
    "Guard",
    "Life",
]

ORGAN_REGISTRY = {
    "taotie": Taotie,
    "nuwa": Nuwa,
    "darwin": Darwin,
    "pool": Pool,
    "guard": Guard,
}

PIPELINE_ORDER = ["taotie", "nuwa", "darwin", "pool", "guard"]
