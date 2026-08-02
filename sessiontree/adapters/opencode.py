"""OpenCode adapter: sessions live in a SQLite DB, read-only.

OpenCode stores everything in ~/.local/share/opencode/opencode.db (SQLite,
event-sourced). Unlike the JSONL family this is a database, not per-session
files, so this adapter subclasses HarnessAdapter directly. A "project" is a
distinct session.directory (there are no per-project folders on disk).

parent_id mixes two relations: user forks (CLI --fork) and subagent task
sub-sessions. The latter are internal task spawns (OpenCode's analog of
isSidechain) and are filtered out — detected by the auto-appended
"(@<name> subagent)" title marker (verified 16/16, 0 root false positives).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from .base import HarnessAdapter, SessionMeta, UserTurn

OPENCODE_DB = Path.home() / ".local" / "share" / "opencode" / "opencode.db"
_SUBAGENT_TITLE_RE = re.compile(r"\(@[\w.\-]+ subagent\)\s*$")


class OpenCodeAdapter(HarnessAdapter):
    name = "opencode"
    display_name = "OpenCode"

    def _db_path(self) -> Path:
        override = os.environ.get("SESSIONTREE_OPENCODE_DB")
        return Path(override) if override else OPENCODE_DB

    def _connect(self) -> sqlite3.Connection | None:
        db = self._db_path()
        if not db.is_file():
            return None
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            con.row_factory = sqlite3.Row
            return con
        except sqlite3.Error:
            return None

    def projects_root(self) -> Path:
        return self._db_path().parent

    def is_available(self) -> bool:
        con = self._connect()
        if con is None:
            return False
        try:
            return con.execute("SELECT 1 FROM session LIMIT 1").fetchone() is not None
        except sqlite3.Error:
            return False
        finally:
            con.close()

    # ---------- projects ----------

    def _distinct_dirs(self, con: sqlite3.Connection) -> list[str]:
        try:
            return [r[0] for r in con.execute(
                "SELECT DISTINCT directory FROM session WHERE directory IS NOT NULL ORDER BY directory")]
        except sqlite3.Error:
            return []

    def list_projects(self) -> list[Path]:
        con = self._connect()
        if con is None:
            return []
        try:
            return [Path(d) for d in self._distinct_dirs(con)]
        finally:
            con.close()

    def resolve_project(self, args_project: str | None) -> Path | None:
        con = self._connect()
        if con is None:
            return None
        try:
            dirs = self._distinct_dirs(con)
        finally:
            con.close()
        if args_project:
            for d in dirs:
                if d == args_project or Path(d).name == args_project:
                    return Path(d)
            return None
        cwd = str(Path.cwd())
        return Path(cwd) if cwd in dirs else None

    # ---------- sessions ----------

    def _part_is_turn_text(self, part: dict) -> bool:
        """Text parts that count as real prompt content; subclasses add junk filters."""
        return part.get("type") == "text" and bool(part.get("text"))

    def _turns(self, con: sqlite3.Connection, session_id: str) -> list[UserTurn]:
        """User turns for one session: user messages + their text parts."""
        try:
            msgs = con.execute(
                "SELECT id, time_created, data FROM message WHERE session_id=? ORDER BY time_created",
                (session_id,)).fetchall()
        except sqlite3.Error:
            return []
        turns: list[UserTurn] = []
        for m in msgs:
            try:
                if json.loads(m["data"]).get("role") != "user":
                    continue
            except (json.JSONDecodeError, TypeError):
                continue
            parts = con.execute(
                "SELECT data FROM part WHERE message_id=? ORDER BY time_created", (m["id"],)).fetchall()
            texts = []
            for (pdata,) in parts:
                try:
                    p = json.loads(pdata)
                except (json.JSONDecodeError, TypeError):
                    continue
                if self._part_is_turn_text(p):
                    texts.append(p["text"])
            text = "\n".join(texts).strip()
            if not text:
                continue
            ts = datetime.fromtimestamp(m["time_created"] / 1000) if m["time_created"] else None
            turns.append(UserTurn(index=len(turns) + 1, text=text, timestamp=ts))
        return turns

    def _build_meta(self, con: sqlite3.Connection, row: sqlite3.Row) -> SessionMeta:
        turns = self._turns(con, row["id"])
        meta = SessionMeta(
            session_id=row["id"],
            path=self._db_path(),  # informational; OpenCode has no per-session file
            project_slug=Path(row["directory"]).name if row["directory"] else "",
            cwd=row["directory"],
            forked_from_session=row["parent_id"],
            ai_title=row["title"],
            first_user_text=turns[0].text if turns else None,
            message_count=len(turns),
        )
        if row["time_updated"]:
            meta.mtime = row["time_updated"] / 1000  # ms epoch -> seconds
        return meta

    def _is_internal_child(self, row: sqlite3.Row) -> bool:
        """Internal task sub-sessions (not user forks); subclasses override the signal."""
        return bool(row["parent_id"]) and bool(_SUBAGENT_TITLE_RE.search(row["title"] or ""))

    def scan_project(self, project_dir: Path) -> list[SessionMeta]:
        con = self._connect()
        if con is None:
            return []
        try:
            rows = con.execute(
                "SELECT id, parent_id, directory, title, time_updated FROM session WHERE directory=?",
                (str(project_dir),)).fetchall()
            sessions = []
            for row in rows:
                if self._is_internal_child(row):
                    continue
                sessions.append(self._build_meta(con, row))
            return sessions
        except sqlite3.Error:
            return []
        finally:
            con.close()

    def user_turns(self, session: SessionMeta) -> list[UserTurn]:
        con = self._connect()
        if con is None:
            return []
        try:
            return self._turns(con, session.session_id)
        finally:
            con.close()

    # ---------- spawn ----------

    def binary(self) -> str:
        home_bin = Path.home() / ".opencode" / "bin" / "opencode"
        return (
            os.environ.get("SESSIONTREE_OPENCODE_BIN")
            or shutil.which("opencode")
            or (str(home_bin) if home_bin.is_file() else None)
            or "opencode"
        )

    def missing_binary_hint(self) -> str:
        return "SESSIONTREE_OPENCODE_BIN"

    def resume_command(self, session: SessionMeta, fork: bool = False) -> list[str]:
        cmd = [self.binary(), "--session", session.session_id]
        if fork:
            cmd.append("--fork")
        return cmd

    def ask_command(self, prompt: str) -> list[str]:
        return [self.binary(), "run", prompt]
