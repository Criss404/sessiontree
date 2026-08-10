"""CodeBuddy Code adapter.

Data lives in ~/.codebuddy/projects/<slug>/<uuid>.jsonl — the same layout as
the Qoder/Claude Code family and the same title records (ai-title /
custom-title). The record shape diverges: conversation lines are
type:"message" with a top-level role and content=[{type:input_text|
output_text, text}], and timestamps are epoch milliseconds. Subagent
transcripts live in per-session subdirectories, so the project glob never
sees them. Fork lineage is unverified (no forkedFrom observed in real data);
the family parser picks it up for free if a future version records it, and
sessiontree's sidecar lineage covers forks spawned from the tree.
"""
from __future__ import annotations

import os
import re
import shutil
from datetime import datetime
from pathlib import Path

from .jsonl_family import JsonlFamilyAdapter

CODEBUDDY_PROJECTS = Path.home() / ".codebuddy" / "projects"


class CodebuddyAdapter(JsonlFamilyAdapter):
    name = "codebuddy"
    display_name = "CodeBuddy"

    # verified against 105 real user records (2026-07-30); NOT copied from Qoder/CC.
    # All junk is <...>-tagged; real prompts never start with "<".
    SYNTHETIC_PREFIXES = ("<system-reminder", "<command-", "<local-command")
    WRAP_PREFIX = ""  # no interrupt-wrapper observed

    # ---------- record shape ----------

    def _role_of(self, rec: dict) -> str | None:
        if rec.get("type") == "message" and rec.get("role") in ("user", "assistant"):
            return rec["role"]
        return None

    def _uid_of(self, rec: dict):
        return rec.get("id")

    def _looks_like_user_line(self, line: str) -> bool:
        return (('"type":"message"' in line or '"type": "message"' in line)
                and ('"role":"user"' in line or '"role": "user"' in line))

    def _text_of(self, rec: dict) -> str:
        content = rec.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = [b.get("text", "") for b in content
                     if isinstance(b, dict) and b.get("type") in ("input_text", "output_text")]
            return "\n".join(p for p in parts if p)
        return ""

    def _ts_of(self, rec: dict) -> datetime | None:
        ts = rec.get("timestamp")
        if isinstance(ts, (int, float)) and ts > 0:
            return datetime.fromtimestamp(ts / 1000).astimezone()
        return None

    # ---------- location & spawn ----------

    def projects_root(self) -> Path:
        override = os.environ.get("SESSIONTREE_CODEBUDDY_PROJECTS")
        return Path(override) if override else CODEBUDDY_PROJECTS

    def slug_for_cwd(self, cwd: Path) -> str:
        # /home/user/proj -> home-user-proj (leading slash dropped, then non-alnum -> '-')
        return re.sub(r"[^A-Za-z0-9]", "-", str(cwd).lstrip("/"))

    def binary(self) -> str:
        return (
            os.environ.get("SESSIONTREE_CODEBUDDY_BIN")
            or shutil.which("codebuddy")
            or "codebuddy"
        )

    def missing_binary_hint(self) -> str:
        return "SESSIONTREE_CODEBUDDY_BIN"
