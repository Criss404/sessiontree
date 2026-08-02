"""pi adapter (earendil-works/pi).

pi's JSONL diverges from the Qoder/CC family in record shape: a first-line
``type:"session"`` header carries cwd, id, and the cross-file
``parentSession`` lineage link; conversation lines are ``type:"message"``
with a nested ``message.{role,content}`` (role user/assistant/toolResult,
content a list of typed blocks); the display name comes from
``type:"session_info"`` records (there is no AI title). The record-shape
hooks (_role_of/_uid_of/_text_of) let the family user_turns/preview run
unchanged; only parse_session_file is bespoke for the header/session_info
records. The session dir name wraps the cwd in double dashes. Lineage is
native (source: SessionHeader.parentSession), so supports_fork stays True.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

from .base import SessionMeta
from .jsonl_family import JsonlFamilyAdapter, _content_text, _msg_dict

PI_SESSIONS = Path.home() / ".pi" / "agent" / "sessions"


class PiAdapter(JsonlFamilyAdapter):
    name = "pi"
    display_name = "pi"
    supports_rename = True  # --session <id> -n "<name>" (see REQUIREMENTS §27.1)
    rename_quit_command = "/exit"

    # pi stores slash commands (/exit, …) as plain user messages, but real
    # prompts never begin with one; keep them as turns (same call-triggered
    # policy as the OpenCode family) rather than risk dropping a real prompt.
    SYNTHETIC_PREFIXES = ()
    WRAP_PREFIX = ""

    def projects_root(self) -> Path:
        override = os.environ.get("SESSIONTREE_PI_SESSIONS")
        return Path(override) if override else PI_SESSIONS

    def slug_for_cwd(self, cwd: Path) -> str:
        # pi: `--${cwd without leading slash, [/\:]->-}--`  (source: session-manager.js)
        s = re.sub(r"^[/\\]", "", str(cwd))
        s = re.sub(r"[/\\:]", "-", s)
        return f"--{s}--"

    # ---------- record-shape hooks (nested message.{role,content}) ----------

    def _role_of(self, rec: dict) -> str | None:
        if rec.get("type") != "message":
            return None
        role = _msg_dict(rec).get("role")
        return role if role in ("user", "assistant") else None

    def _uid_of(self, rec: dict):
        return rec.get("id")

    def _text_of(self, rec: dict) -> str:
        return _content_text(_msg_dict(rec).get("content"))

    # ---------- parsing (bespoke: header + session_info records) ----------

    def _parent_id_from(self, parent_session) -> str | None:
        """pi records parentSession as the parent's *file path*, not its id.
        Resolve it to the session id the way parse_session_file assigns one:
        the header id, falling back to the full filename stem (matching the
        ``path.stem`` fallback there)."""
        if not isinstance(parent_session, str) or not parent_session:
            return None
        p = Path(parent_session)
        try:
            with p.open("r", encoding="utf-8", errors="replace") as fh:
                head = json.loads(fh.readline())
            if isinstance(head, dict) and head.get("id"):
                return head["id"]
        except (OSError, json.JSONDecodeError):
            pass
        return p.name[:-6] if p.name.endswith(".jsonl") else p.stem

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
        seen: set[str] = set()
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                rtype = rec.get("type")
                if rtype == "session":  # header line
                    if rec.get("id"):
                        meta.session_id = rec["id"]
                    if isinstance(rec.get("cwd"), str):
                        meta.cwd = self.normalize_cwd(rec["cwd"])
                    if rec.get("parentSession"):
                        meta.forked_from_session = self._parent_id_from(rec["parentSession"])
                    continue
                if rtype == "session_info":  # user-set display name (latest wins)
                    if rec.get("name"):
                        meta.custom_title = rec["name"]
                    continue
                role = self._role_of(rec)
                if role is None:
                    continue
                ts = self._ts_of(rec)
                if ts and (meta.last_timestamp is None or ts > meta.last_timestamp):
                    meta.last_timestamp = ts
                if role == "user":
                    uid = self._uid_of(rec)
                    if not isinstance(uid, str):
                        uid = f"_line{len(seen)}"
                    if uid in seen or self._is_meta(rec):
                        continue
                    seen.add(uid)
                    text = self._clean_user_text(self._text_of(rec))
                    if text:
                        meta.message_count += 1
                        if meta.first_user_text is None:
                            meta.first_user_text = text
        if meta.message_count == 0 and meta.forked_from_session is None:
            return None
        return meta

    # user_turns / preview_user_texts inherit the family implementations, driven
    # by the record-shape hooks above.

    # ---------- spawn ----------

    def binary(self) -> str:
        return os.environ.get("SESSIONTREE_PI_BIN") or shutil.which("pi") or "pi"

    def missing_binary_hint(self) -> str:
        return "SESSIONTREE_PI_BIN"

    def resume_command(self, session: SessionMeta, fork: bool = False) -> list[str]:
        if fork:
            return [self.binary(), "--fork", session.session_id]
        return [self.binary(), "--session", session.session_id]
