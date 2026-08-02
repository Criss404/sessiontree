"""Qoder adapter: ~/.qoder/projects JSONL sessions, spawned via qodercli."""
from __future__ import annotations

import os
from pathlib import Path

from .jsonl_family import JsonlFamilyAdapter

QODER_PROJECTS = Path.home() / ".qoder" / "projects"
QODER_BIN = os.environ.get("SESSIONTREE_QODER_BIN", "qodercli")


class QoderAdapter(JsonlFamilyAdapter):
    name = "qoder"
    display_name = "Qoder"
    supports_rename = True  # --resume <id> -n "<name>" writes custom-title on startup (verified)

    # verified against real Qoder data (v1.7.1); do not copy to other harnesses
    SYNTHETIC_PREFIXES = (
        "<command-", "<local-command", "<system-reminder", "<task-notification",
        "[Request interrupted by user",
        "Goal still active - model has not called",
    )
    WRAP_PREFIX = "The user sent a new message while you were working:"

    def projects_root(self) -> Path:
        override = os.environ.get("SESSIONTREE_QODER_PROJECTS")
        return Path(override) if override else QODER_PROJECTS

    def binary(self) -> str:
        return QODER_BIN

    def missing_binary_hint(self) -> str:
        return "SESSIONTREE_QODER_BIN"

    def slug_for_cwd(self, cwd: Path) -> str:
        return str(cwd).replace("/", "-").replace(".", "-")
