"""销售线索自动去重与分配 · 最小可用 Demo。"""

from .models import (  # noqa: F401
    Decision,
    MasterLead,
    Region,
    Rule,
)
from .pipeline import ConfigUnresolved, load_config, run, resolve_slots  # noqa: F401

__all__ = [
    "Decision",
    "MasterLead",
    "Region",
    "Rule",
    "ConfigUnresolved",
    "load_config",
    "resolve_slots",
    "run",
]
__version__ = "0.1.0-demo"
