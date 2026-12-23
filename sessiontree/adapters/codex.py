"""codex adapter (OpenAI Codex CLI).

Codex stores one rollout per session under ``sessions/<YYYY>/<MM>/<DD>/`` as
``{type, timestamp, payload}``-wrapped lines — a bespoke shape, not the
Qoder/CC family (REQUIREMENTS §31). User prompts live in ``event_msg``
payloads with ``type == "user_message"`` and the text in ``payload.message``
(a plain string); assistant text lives in ``response_item`` payloads with
``type == "message"`` (role "developer", content a list of input_text
blocks); token_count / task_* / reasoning / function_call(*) / web_search_*
are plumbing. session_meta carries session_id and cwd; there is no title
record. Forks (including /side chats, thread_source "tui_side_chat") record
their parent in forked_from_id and hold only their own records, so no copied
prefix has to be cut; the sidecar layer still covers forks that lack the field.
Subagent threads (thread_source "subagent", parent_thread_id) reuse the parent's
session_id and are internal, so they are skipped. Projects are grouped by cwd.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from .base import SessionMeta
from .jsonl_family import JsonlFamilyAdapter

CODEX_SESSIONS = Path.home() / ".codex" / "sessions"


class CodexAdapter(JsonlFamilyAdapter):
    name = "codex"
    display_name = "Codex"
    supports_fork = True
    supports_rename = False

    SYNTHETIC_PREFIXES = ()
    WRAP_PREFIX = ""

    def projects_root(self) -> Path:
        override = os.environ.get("SESSIONTREE_CODEX_SESSIONS")
        return Path(override) if override else CODEX_SESSIONS

    def slug_for_cwd(self, cwd: Path) -> str:
        # cwd-mode project identity: the project *is* the directory
        return str(cwd)

    # ---------- record-shape hooks (type/timestamp/payload wrapper) ----------

    def _payload(self, rec: dict) -> dict:
        p = rec.get("payload")
        return p if isinstance(p, dict) else {}

    def _role_of(self, rec: dict) -> str | None:
        p = self._payload(rec)
        if rec.get("type") == "event_msg" and p.get("type") == "user_message":
            return "user"
        if self._is_user_item(rec):
            return "user"
        if rec.get("type") == "response_item" and p.get("type") == "message":
            return "assistant"
        return None

    def _is_user_item(self, rec: dict) -> bool:
        """Newer Codex CLIs no longer emit user_message; prompts arrive as item_completed UserMessage items."""
        p = self._payload(rec)
        item = p.get("item")
        return (rec.get("type") == "event_msg" and p.get("type") == "item_completed"
                and isinstance(item, dict) and item.get("type") == "UserMessage")

    def _is_meta(self, rec: dict) -> bool:
        return False

    def _uid_of(self, rec: dict):
        return None  # user_message carries no id; the family falls back to _lineN

    def _looks_like_user_line(self, line: str) -> bool:
        if '"event_msg"' not in line:
            return False
        return '"user_message"' in line or '"UserMessage"' in line

    def _text_of(self, rec: dict) -> str:
        p = self._payload(rec)
        if rec.get("type") == "event_msg" and p.get("type") == "user_message":
            msg = p.get("message")
            return msg if isinstance(msg, str) else ""
        if self._is_user_item(rec):
            parts = [c.get("text", "") for c in p["item"].get("content", [])
                     if isinstance(c, dict) and c.get("type") == "text"]
            return "\n".join(x for x in parts if x)
        if rec.get("type") == "response_item" and p.get("type") == "message":
            parts = [b.get("text", "") for b in p.get("content", []) if isinstance(b, dict)]
            return "\n".join(x for x in parts if x)
        return ""

    # ---------- parsing (bespoke: session_meta header + event_msg turns) ----------

    def parse_session_file(self, path: Path) -> SessionMeta | None:
        meta = SessionMeta(session_id=path.stem, path=path, project_slug=path.parent.name)
        try:
            meta.mtime = path.stat().st_mtime
        except OSError:
            pass
        try:
            fh = path.open("r", encoding="utf-8", errors="replace")
        except OSError:
            return None
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("type") == "session_meta":
                    p = self._payload(rec)
                    if p.get("thread_source") == "subagent" or p.get("parent_thread_id"):
                        return None
                    if p.get("session_id"):
                        meta.session_id = p["session_id"]
                    if isinstance(p.get("cwd"), str):
                        meta.cwd = self.normalize_cwd(p["cwd"])
                    if p.get("forked_from_id"):
                        meta.forked_from_session = p["forked_from_id"]
                    elif p.get("parent_session_id"):
                        meta.forked_from_session = p["parent_session_id"]
                    continue
                role = self._role_of(rec)
                if role is None:
                    continue
                ts = self._ts_of(rec)
                if ts and (meta.last_timestamp is None or ts > meta.last_timestamp):
                    meta.last_timestamp = ts
                if role == "user":
                    text = self._clean_user_text(self._text_of(rec))
                    if text:
                        meta.message_count += 1
                        if meta.first_user_text is None:
                            meta.first_user_text = text
        if meta.message_count == 0 and meta.forked_from_session is None:
            return None
        return meta

    # ---------- projects: grouped by the cwd recorded in session_meta ----------

    def _all_files(self) -> list[Path]:
        root = self.projects_root()
        if not root.is_dir():
            return []
        return sorted(root.glob("**/*.jsonl"))

    def scan_project(self, project_dir: Path) -> list[SessionMeta]:
        sessions = []
        for path in self._all_files():
            meta = self.parse_session_file(path)
            if meta is not None and meta.cwd is not None and Path(meta.cwd) == project_dir:
                sessions.append(meta)
        return sessions

    def list_projects(self) -> list[Path]:
        seen: dict[str, Path] = {}
        for path in self._all_files():
            meta = self.parse_session_file(path)
            if meta is not None and meta.cwd:
                seen.setdefault(meta.cwd, Path(meta.cwd))
        return sorted(seen.values(), key=lambda d: str(d))

    def resolve_project(self, args_project: str | None) -> Path | None:
        if args_project:
            for d in self.list_projects():
                if str(d) == args_project or d.name == args_project:
                    return d
            return None
        cwd = Path.cwd()
        for d in self.list_projects():
            if d == cwd:
                return d
        return None

    # user_turns / preview_user_texts inherit the family implementations, driven
    # by the record-shape hooks above.

    # ---------- spawn ----------

    def binary(self) -> str:
        return (os.environ.get("SESSIONTREE_CODEX_BIN")
                or shutil.which("codex")
                or str(Path.home() / ".local" / "bin" / "codex")
                or "codex")

    def missing_binary_hint(self) -> str:
        return "SESSIONTREE_CODEX_BIN"

    def resume_command(self, session: SessionMeta, fork: bool = False) -> list[str]:
        if fork:
            return [self.binary(), "fork", session.session_id]
        return [self.binary(), "resume", session.session_id]

    def ask_command(self, prompt: str) -> list[str]:
        return [self.binary(), "exec", prompt]
