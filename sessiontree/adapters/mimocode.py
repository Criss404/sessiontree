"""Mimocode adapter: OpenCode-family SQLite store.

Mimocode (binary: mimo) is an OpenCode derivative — same session/message/part
event-sourced SQLite layout and the same --session/--fork CLI surface, so this
adapter only overrides the divergence points: DB path, binary discovery, and
the internal-child signal (checkpoint sub-sessions titled "checkpoint-writer: …"
instead of OpenCode's "(@… subagent)" marker).
"""
from __future__ import annotations

import os
import shutil
import sqlite3
from pathlib import Path

from .opencode import OpenCodeAdapter

MIMOCODE_DB = Path.home() / ".local" / "share" / "mimocode" / "mimocode.db"
_CHECKPOINT_PREFIX = "checkpoint-writer:"


class MimocodeAdapter(OpenCodeAdapter):
    name = "mimocode"
    display_name = "Mimocode"

    def _db_path(self) -> Path:
        override = os.environ.get("SESSIONTREE_MIMOCODE_DB")
        return Path(override) if override else MIMOCODE_DB

    def _is_internal_child(self, row: sqlite3.Row) -> bool:
        return bool(row["parent_id"]) and (row["title"] or "").startswith(_CHECKPOINT_PREFIX)

    def _part_is_turn_text(self, part: dict) -> bool:
        # mimocode marks injected prompts (skill triggers, reminders) with synthetic:true
        return super()._part_is_turn_text(part) and not part.get("synthetic")

    def binary(self) -> str:
        home_bin = Path.home() / ".mimocode" / "bin" / "mimo"
        return (
            os.environ.get("SESSIONTREE_MIMOCODE_BIN")
            or shutil.which("mimo")
            or (str(home_bin) if home_bin.is_file() else None)
            or "mimo"
        )

    def missing_binary_hint(self) -> str:
        return "SESSIONTREE_MIMOCODE_BIN"
