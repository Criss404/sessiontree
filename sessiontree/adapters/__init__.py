"""Adapter registry: one HarnessAdapter per supported harness.

Order = market-share-first (REQUIREMENTS §31.3): claude, codex, opencode,
pi, qoder first five; the rest keep their original relative order.
"""
from __future__ import annotations

from .base import HarnessAdapter
from .claude_code import ClaudeCodeAdapter
from .codebuddy import CodebuddyAdapter
from .codex import CodexAdapter
from .deepseek import DeepSeekAdapter
from .hermes import HermesAdapter
from .mimocode import MimocodeAdapter
from .opencode import OpenCodeAdapter
from .pi import PiAdapter
from .qoder import QoderAdapter

ADAPTERS: dict[str, HarnessAdapter] = {
    "claude": ClaudeCodeAdapter(),
    "codex": CodexAdapter(),
    "opencode": OpenCodeAdapter(),
    "pi": PiAdapter(),
    "qoder": QoderAdapter(),
    "deepseek": DeepSeekAdapter(),
    "mimocode": MimocodeAdapter(),
    "hermes": HermesAdapter(),
    "codebuddy": CodebuddyAdapter(),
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
