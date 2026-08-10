"""Shared parsing for JSONL-family harnesses (Qoder, Claude Code).

Subclasses override only the divergence points: junk-record prefixes,
cwd normalization, the spawn binary, and the projects-root/slug pair used to
resolve the current directory's project. Spawn itself lives in the base class.
"""
from __future__ import annotations

import json
from abc import abstractmethod
from datetime import datetime
from pathlib import Path

from ..i18n import tr
from .base import ConversationTurn, HarnessAdapter, SessionMeta, UserTurn


def _content_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
        return "\n".join(p for p in parts if p)
    return ""


def _msg_dict(rec: dict) -> dict:
    """rec['message'] as a dict, or {} for missing/null/non-dict (bad data)."""
    msg = rec.get("message")
    return msg if isinstance(msg, dict) else {}


def _parse_timestamp(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class JsonlFamilyAdapter(HarnessAdapter):
    # per-harness junk list: verify against real data, never copy across harnesses
    SYNTHETIC_PREFIXES: tuple[str, ...] = ()
    # interrupt-wrapper that embeds the real prompt inside; "" = this harness has none
    WRAP_PREFIX: str = ""

    @abstractmethod
    def slug_for_cwd(self, cwd: Path) -> str: ...

    def normalize_cwd(self, raw: str) -> str | None:
        """Recorded cwd -> locally usable path; None means unusable on this machine."""
        return raw

    # ---------- record-shape hooks (Qoder/CC defaults; CodeBuddy overrides) ----------

    def _role_of(self, rec: dict) -> str | None:
        """'user'/'assistant' for conversation records, None for plumbing."""
        rtype = rec.get("type")
        if rtype in ("user", "assistant") and not rec.get("isSidechain"):
            return rtype
        return None

    def _is_meta(self, rec: dict) -> bool:
        return bool(rec.get("isMeta"))

    def _uid_of(self, rec: dict):
        return rec.get("uuid")

    def _text_of(self, rec: dict) -> str:
        return _content_text(_msg_dict(rec).get("content"))

    def _ts_of(self, rec: dict) -> datetime | None:
        return _parse_timestamp(rec.get("timestamp"))

    def _assistant_key_of(self, rec: dict):
        """Key grouping the streaming snapshots of one assistant message.
        Qoder/CC emit several records per message (same nested message.id);
        real-data check: each key has at most ONE text-bearing record, so the
        rebuild keeps that record's text and the reply comes out complete."""
        mid = _msg_dict(rec).get("id")
        if isinstance(mid, str) and mid:
            return mid
        rid = rec.get("id")
        if isinstance(rid, str) and rid:
            return rid
        return self._uid_of(rec)

    def _identity_of(self, rec: dict, role: str):
        """Stable record identity for fork-copy detection. None = no identity:
        the _lineN fallback is position-dependent and must never be used for
        cross-file matching (it would wrongly exclude the branch's own records)."""
        ident = self._assistant_key_of(rec) if role == "assistant" else self._uid_of(rec)
        return ident if isinstance(ident, str) else None

    def conversation_ids(self, path: Path) -> set[str]:
        ids: set[str] = set()
        try:
            fh = path.open("r", encoding="utf-8", errors="replace")
        except OSError:
            return ids
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                role = self._role_of(rec)
                if role is None or self._is_meta(rec):
                    continue
                ident = self._identity_of(rec, role)
                if ident is not None:
                    ids.add(ident)
        return ids

    def conversation_turns(self, session: SessionMeta, exclude_ids: set[str] | None = None) -> list[ConversationTurn]:
        turns: list[ConversationTurn] = []
        try:
            fh = session.path.open("r", encoding="utf-8", errors="replace")
        except OSError:
            return []
        seen_users: set[str] = set()
        assistant_seen: set[str] = set()
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                role = self._role_of(rec)
                if role is None or self._is_meta(rec):
                    continue
                ident = self._identity_of(rec, role)
                if exclude_ids is not None and ident is not None and ident in exclude_ids:
                    continue  # copied fork prefix: not this branch's own content
                ts = self._ts_of(rec)
                if role == "user":
                    if ident is None:
                        ident = f"_line{len(seen_users)}"
                    if ident in seen_users:
                        continue
                    seen_users.add(ident)
                    text = self._clean_user_text(self._text_of(rec))
                    if text:
                        turns.append(ConversationTurn("user", text, ts))
                else:
                    text = self._text_of(rec)
                    if text.strip() and ident is not None and ident not in assistant_seen:
                        assistant_seen.add(ident)
                        turns.append(ConversationTurn("assistant", text, ts))
        return turns

    # ---------- parsing ----------

    def _clean_user_text(self, text: str) -> str:
        """Real prompt text, or '' for harness plumbing records."""
        stripped = text.strip()
        if self.WRAP_PREFIX and stripped.startswith(self.WRAP_PREFIX):
            # the interrupt wrapper carries the real prompt inside
            inner = stripped[len(self.WRAP_PREFIX):].split("\n\nIMPORTANT:", 1)[0]
            return inner.strip()
        if stripped.startswith(self.SYNTHETIC_PREFIXES):
            return ""
        return stripped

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
        seen_uuids: set[str] = set()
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
                if "forkedFrom" in rec and isinstance(rec["forkedFrom"], dict):
                    meta.forked_from_session = rec["forkedFrom"].get("sessionId")
                    meta.forked_from_message = rec["forkedFrom"].get("messageUuid")
                if meta.cwd is None and isinstance(rec.get("cwd"), str):
                    meta.cwd = self.normalize_cwd(rec["cwd"])
                if rtype == "ai-title":
                    meta.ai_title = rec.get("aiTitle") or meta.ai_title
                    continue
                if rtype == "custom-title":
                    meta.custom_title = rec.get("customTitle") or meta.custom_title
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
                        uid = f"_line{len(seen_uuids)}"
                    if uid not in seen_uuids and not self._is_meta(rec):
                        seen_uuids.add(uid)
                        text = self._clean_user_text(self._text_of(rec))
                        if text:
                            # Only real user turns count; command/tool-result records are plumbing.
                            meta.message_count += 1
                            if meta.first_user_text is None:
                                meta.first_user_text = text
        if meta.message_count == 0 and meta.forked_from_session is None:
            # Empty shells (e.g. aborted startups) add noise without information.
            return None
        return meta

    def scan_project(self, project_dir: Path) -> list[SessionMeta]:
        sessions = []
        for path in sorted(project_dir.glob("*.jsonl")):
            meta = self.parse_session_file(path)
            if meta is not None:
                sessions.append(meta)
        return sessions

    def list_projects(self) -> list[Path]:
        root = self.projects_root()
        if not root.is_dir():
            return []
        return sorted((d for d in root.iterdir() if d.is_dir() and any(d.glob("*.jsonl"))), key=lambda d: d.name)

    def resolve_project(self, args_project: str | None) -> Path | None:
        root = self.projects_root()
        slug = args_project or self.slug_for_cwd(Path.cwd())
        cand = root / slug
        return cand if cand.is_dir() else None

    def rename_applied(self, session: SessionMeta, new_name: str) -> bool:
        meta = self.parse_session_file(session.path)
        return meta is not None and new_name in (meta.custom_title, meta.ai_title)

    def preview_user_texts(self, session: SessionMeta, head: int = 3, tail: int = 3, width: int = 120) -> list[str]:
        texts = self._preview_texts(session)
        shown = [t[:width] + ("…" if len(t) > width else "") for t in texts]
        if len(shown) <= head + tail:
            return shown
        return shown[:head] + [tr("preview.total", n=len(texts))] + shown[-tail:]

    # cursor-move hot path: cached per file by (mtime, size), so browsing a big
    # session never re-parses the whole file on every highlight; active sessions
    # invalidate and pay one light scan (~30 ms on a 22 MB file vs 185 ms full parse)
    _preview_cache: dict[str, tuple[float, int, list[str]]] = {}

    def _preview_texts(self, session: SessionMeta) -> list[str]:
        try:
            st = session.path.stat()
        except OSError:
            return []
        cached = self._preview_cache.get(str(session.path))
        if cached is not None and cached[0] == st.st_mtime and cached[1] == st.st_size:
            return cached[2]
        texts = self._scan_user_texts(session.path)
        self._preview_cache[str(session.path)] = (st.st_mtime, st.st_size, texts)
        return texts

    def _looks_like_user_line(self, line: str) -> bool:
        """Cheap line-level hint for the preview scan; the exact verdict stays
        with _role_of, so a false positive here only costs one json.loads.
        Matches both compact JSON (real harness data: "type":"user") and the
        space-padded variant (test fixtures). Subclasses with a bespoke record
        shape override this (CodeBuddy: type:"message" + role:"user"; Codex:
        event_msg + user_message)."""
        return ('"type":"user"' in line or '"type": "user"' in line
                or '"role":"user"' in line or '"role": "user"' in line)

    def _scan_user_texts(self, path: Path) -> list[str]:
        texts: list[str] = []
        try:
            fh = path.open("r", encoding="utf-8", errors="replace")
        except OSError:
            return []
        with fh:
            for line in fh:
                line = line.strip()
                if not line or not self._looks_like_user_line(line):
                    continue  # fast pre-filter: most records are assistant/tool
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if self._role_of(rec) != "user" or self._is_meta(rec):
                    continue
                text = self._clean_user_text(self._text_of(rec))
                if not text:
                    continue
                texts.append(" ".join(text.split()))
        return texts

    def user_turns(self, session: SessionMeta) -> list[UserTurn]:
        """All real user turns with full text, matching parse_session_file's count."""
        turns: list[UserTurn] = []
        try:
            fh = session.path.open("r", encoding="utf-8", errors="replace")
        except OSError:
            return []
        seen_uuids: set[str] = set()
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if self._role_of(rec) != "user" or self._is_meta(rec):
                    continue
                uid = self._uid_of(rec)
                if not isinstance(uid, str):
                    uid = f"_line{len(seen_uuids)}"
                if uid in seen_uuids:
                    continue
                seen_uuids.add(uid)
                text = self._clean_user_text(self._text_of(rec))
                if not text:
                    continue
                turns.append(UserTurn(index=len(turns) + 1, text=text, timestamp=self._ts_of(rec)))
        return turns
