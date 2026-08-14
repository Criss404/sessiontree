"""DeepSeek Harness (dsh) adapter: sessions in ~/.dsh/sessions/**/session.jsonl.zstd.

dsh is DeepSeek's official agent harness (github.com/deepseek-ai/deepseek-harness,
developer preview). The event vocabulary is the opencode family
(agent/inbox/spliced, user/message, assistant/message, session/title,
turn/step start/end), stored as a zstd-compressed JSONL whose first line is the
session header. Lineage is native: the header carries parentSession + seedLength
(the seed mechanism), so forks restore directly instead of being recorded by
sessiontree. Project workspaces are indexed in ~/.dsh/storages/workspace.json.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path

from .base import HarnessAdapter, SessionMeta, UserTurn

DSH_HOME = Path.home() / ".dsh"

try:
    import zstandard
except ImportError:  # pragma: no cover - dependency is declared; degrade at call sites
    zstandard = None


class DeepSeekAdapter(HarnessAdapter):
    name = "deepseek"
    display_name = "DeepSeek"

    # fork is seeded natively (header.parentSession) but the CLI flag for an
    # external fork is not settled in the developer preview
    supports_fork = False
    fork_hint = ""

    # ---------- paths ----------

    def _dsh_home(self) -> Path:
        override = os.environ.get("SESSIONTREE_DEEPSEEK_HOME")
        return Path(override) if override else DSH_HOME

    def _sessions_root(self) -> Path:
        return self._dsh_home() / "sessions"

    def projects_root(self) -> Path:
        return self._dsh_home()

    def _workspace_map(self) -> dict[str, dict]:
        """project path string -> {session_ids: set, archived: set} from workspace.json."""
        ws = self._dsh_home() / "storages" / "workspace.json"
        try:
            data = json.loads(ws.read_text())
        except (OSError, json.JSONDecodeError):
            return {}
        tables = data.get("tables") or {}
        out: dict[str, dict] = {}
        for entry in (tables.get("workspaces") or {}).values():
            path = entry.get("path")
            if not path:
                continue
            out[str(path)] = {
                "session_ids": set(entry.get("sessionIds") or []),
                "archived": set(entry.get("archivedSessionIds") or []),
            }
        return out

    def _session_files(self) -> list[Path]:
        root = self._sessions_root()
        if not root.is_dir():
            return []
        try:
            return sorted(root.glob("*/*/session.jsonl.zstd"))
        except OSError:
            return []

    def _decode(self, path: Path) -> str | None:
        try:
            raw = path.read_bytes()
        except OSError:
            return None
        if zstandard is None:
            return None
        try:
            # dsh appends frames incrementally; a single decompress() call
            # chokes on the concatenated stream, so read via the stream reader
            import io
            reader = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw))
            try:
                return reader.read().decode("utf-8", errors="replace")
            finally:
                reader.close()
        except Exception:
            return None

    def _parse(self, path: Path) -> tuple[dict | None, list[dict]]:
        """(header, events) from a session artifact; (None, []) on failure."""
        text = self._decode(path)
        if not text:
            return None, []
        header = None
        events: list[dict] = []
        for line in text.splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("type") == "session" and header is None:
                header = rec
            else:
                events.append(rec)
        return header, events

    # ---------- projects ----------

    def list_projects(self) -> list[Path]:
        projects = [Path(p) for p in self._workspace_map()]
        if projects:
            return projects
        # no workspace index: derive from session headers' cwd
        seen: dict[str, Path] = {}
        for f in self._session_files():
            header, _ = self._parse(f)
            cwd = header.get("cwd") if header else None
            if cwd:
                seen[cwd] = Path(cwd)
        return list(seen.values())

    def resolve_project(self, args_project: str | None) -> Path | None:
        projects = self.list_projects()
        if args_project:
            for p in projects:
                if str(p) == args_project or p.name == args_project:
                    return p
            return None
        cwd = str(Path.cwd())
        return Path(cwd) if cwd in {str(p) for p in projects} else None

    # ---------- sessions ----------

    def _build_meta(self, path: Path, header: dict, events: list[dict]) -> SessionMeta:
        sid = header.get("id") or path.parent.name
        cwd = header.get("cwd")
        title = None
        user_texts: list[tuple[str, datetime | None]] = []
        last_ts: datetime | None = None
        for ev in events:
            t = ev.get("time")
            ts = None
            if isinstance(t, (int, float)):
                ts = datetime.fromtimestamp(t / 1000)
                if last_ts is None or ts > last_ts:
                    last_ts = ts
            kind = ev.get("type")
            data = ev.get("data") or {}
            if kind == "session/title":
                title = data.get("title") or data.get("text") or title
            elif kind == "agent/inbox/spliced":
                for msg in data.get("inserted") or []:
                    if msg.get("role") == "user":
                        text = self._part_text(msg.get("content"))
                        if text:
                            user_texts.append((text, ts))
            elif kind == "user/message":
                text = self._part_text(data.get("content")) or data.get("text")
                if text:
                    user_texts.append((text, ts))
        mtime = 0.0
        try:
            mtime = path.stat().st_mtime
        except OSError:
            pass
        first = user_texts[0][0] if user_texts else None
        return SessionMeta(
            session_id=sid,
            path=path,
            project_slug=Path(cwd).name if cwd else "",
            cwd=cwd,
            forked_from_session=header.get("parentSession"),
            ai_title=title,
            first_user_text=first,
            message_count=len(user_texts),
            last_timestamp=last_ts,
            mtime=mtime,
        )

    @staticmethod
    def _part_text(content) -> str:
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            parts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
            return "\n".join(p for p in parts if p).strip()
        return ""

    def scan_project(self, project_dir: Path) -> list[SessionMeta]:
        target = str(project_dir)
        workspace_ids: set[str] | None = None
        for path, info in self._workspace_map().items():
            if path == target:
                workspace_ids = info["session_ids"]
                break
        metas: list[SessionMeta] = []
        for f in self._session_files():
            sid = f.parent.name
            if workspace_ids is not None and sid not in workspace_ids:
                continue
            header, events = self._parse(f)
            if header is None:
                continue
            if header.get("origin") == "subagent":
                continue
            if header.get("cwd") != target:
                continue
            metas.append(self._build_meta(f, header, events))
        return metas

    def user_turns(self, session: SessionMeta) -> list[UserTurn]:
        header, events = self._parse(session.path)
        if header is None:
            return []
        turns: list[UserTurn] = []
        for ev in events:
            t = ev.get("time")
            ts = datetime.fromtimestamp(t / 1000) if isinstance(t, (int, float)) else None
            data = ev.get("data") or {}
            texts: list[str] = []
            if ev.get("type") == "agent/inbox/spliced":
                for msg in data.get("inserted") or []:
                    if msg.get("role") == "user":
                        text = self._part_text(msg.get("content"))
                        if text:
                            texts.append(text)
            elif ev.get("type") == "user/message":
                text = self._part_text(data.get("content")) or data.get("text")
                if text:
                    texts.append(text)
            if texts:
                turns.append(UserTurn(index=len(turns) + 1, text="\n".join(texts), timestamp=ts))
        return turns

    # ---------- spawn ----------

    def binary(self) -> str:
        return (
            os.environ.get("SESSIONTREE_DEEPSEEK_BIN")
            or shutil.which("dsh")
            or "dsh"
        )

    def missing_binary_hint(self) -> str:
        return "SESSIONTREE_DEEPSEEK_BIN"

    def resume_command(self, session: SessionMeta, fork: bool = False) -> list[str]:
        return [self.binary(), "--profile", "tui", "--resume", session.session_id]

    def ask_command(self, prompt: str) -> list[str]:
        return [self.binary(), "--profile", "headless", prompt]
