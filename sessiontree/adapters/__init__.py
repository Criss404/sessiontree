"""Adapter registry: one HarnessAdapter per supported harness."""
from __future__ import annotations

from .base import HarnessAdapter
from .claude_code import ClaudeCodeAdapter
from .codebuddy import CodebuddyAdapter
from .hermes import HermesAdapter
from .mimocode import MimocodeAdapter
from .opencode import OpenCodeAdapter
from .pi import PiAdapter
from .qoder import QoderAdapter

ADAPTERS: dict[str, HarnessAdapter] = {
    "qoder": QoderAdapter(),
    "claude": ClaudeCodeAdapter(),
    "opencode": OpenCodeAdapter(),
    "mimocode": MimocodeAdapter(),
    "hermes": HermesAdapter(),
    "codebuddy": CodebuddyAdapter(),
    "pi": PiAdapter(),
}


def get_adapter(name: str) -> HarnessAdapter:
    return ADAPTERS[name]


def available_adapters(enabled: list[str] | None = None) -> list[HarnessAdapter]:
    """Adapters that are whitelisted (empty/None = all) AND present on this
    machine (data store exists with at least one project)."""
    return [
        adapter for name, adapter in ADAPTERS.items()
        if (not enabled or name in enabled) and adapter.is_available()
    ]
