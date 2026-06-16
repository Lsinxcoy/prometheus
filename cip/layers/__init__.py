"""CIP Hermes v2 Evolution Layers."""

from .base import EvolutionLayer
from .L0_meta_params import MetaParamsLayer
from .L1_strategy import StrategyLayer
from .L2_skill import SkillLayer
from .L3_config import ConfigLayer
from .L4_code import CodeLayer
from .L5_meta_evolution import MetaEvolutionLayer
from .L6_prompt import PromptLayer
from .L7_tool import ToolLayer
from .L8_memory import MemoryLayer
from .L9_knowledge import KnowledgeLayer
from .L10_collaboration import CollaborationLayer
from .L11_architecture import ArchitectureLayer

__all__ = [
    "EvolutionLayer",
    "MetaParamsLayer",
    "StrategyLayer",
    "SkillLayer",
    "ConfigLayer",
    "CodeLayer",
    "MetaEvolutionLayer",
    "PromptLayer",
    "ToolLayer",
    "MemoryLayer",
    "KnowledgeLayer",
    "CollaborationLayer",
    "ArchitectureLayer",
]

LAYER_REGISTRY = {
    0: MetaParamsLayer,
    1: StrategyLayer,
    2: SkillLayer,
    3: ConfigLayer,
    4: CodeLayer,
    5: MetaEvolutionLayer,
    6: PromptLayer,
    7: ToolLayer,
    8: MemoryLayer,
    9: KnowledgeLayer,
    10: CollaborationLayer,
    11: ArchitectureLayer,
}
