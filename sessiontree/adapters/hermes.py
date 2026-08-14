"""Hermes adapter: sessions live in ~/.hermes/state.db (SQLite), read-only.

Hermes keeps sessions and messages in one SQLite DB. Fork lineage is native:
the in-session /branch command creates a child with parent_session_id set and
the history copied. There is no external fork flag on the CLI, so
supports_fork is False (the f key explains instead of spawning). A "project"
is a distinct sessions.cwd value; timestamps are epoch seconds (float).
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from .base import HarnessAdapter, SessionMeta, UserTurn

HERMES_DB = Path.home() / ".hermes" / "state.db"


class HermesAdapter(HarnessAdapter):
    name = "hermes"
    display_name = "Hermes"
    supports_fork = False
    fork_hint = "/branch"
    supports_rename = True  # native external command: hermes sessions rename <id> <title>

    def rename_command(self, session: SessionMeta, new_name: str) -> list[str] | None:
        return [self.binary(), "sessions", "rename", session.session_id, new_name]

    def ask_command(self, prompt: str) -> list[str]:
        return [self.binary(), "chat", "-q", prompt]

    def rename_applied(self, session: SessionMeta, new_name: str) -> bool:
        if not session.cwd:
            return False
        for s in self.scan_project(Path(session.cwd)):
            if s.session_id == session.session_id:
                return new_name in (s.custom_title, s.ai_title)
        return False

    def _db_path(self) -> Path:
        override = os.environ.get("SESSIONTREE_HERMES_DB")
        return Path(override) if override else HERMES_DB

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
            return con.execute("SELECT 1 FROM sessions LIMIT 1").fetchone() is not None
        except sqlite3.Error:
            return False
        finally:
            con.close()

    # ---------- projects ----------

    def _distinct_cwds(self, con: sqlite3.Connection) -> list[str]:
        try:
            return [r[0] for r in con.execute(
                "SELECT DISTINCT cwd FROM sessions WHERE cwd IS NOT NULL ORDER BY cwd")]
        except sqlite3.Error:
            return []

    def list_projects(self) -> list[Path]:
        con = self._connect()
        if con is None:
            return []
        try:
            return [Path(d) for d in self._distinct_cwds(con)]
        finally:
            con.close()

    def resolve_project(self, args_project: str | None) -> Path | None:
        con = self._connect()
        if con is None:
            return None
        try:
            dirs = self._distinct_cwds(con)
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

    def _turns(self, con: sqlite3.Connection, session_id: str) -> list[UserTurn]:
        try:
            rows = con.execute(
                "SELECT content, timestamp FROM messages WHERE session_id=? AND role='user' ORDER BY timestamp",
                (session_id,)).fetchall()
        except sqlite3.Error:
            return []
        turns: list[UserTurn] = []
        for r in rows:
            text = (r["content"] or "").strip()
            if not text:
                continue
            ts = datetime.fromtimestamp(r["timestamp"]) if r["timestamp"] else None
            turns.append(UserTurn(index=len(turns) + 1, text=text, timestamp=ts))
        return turns

    def scan_project(self, project_dir: Path) -> list[SessionMeta]:
        con = self._connect()
        if con is None:
            return []
        try:
            # Hermes builds differ: older schemas have no display_name column
            # (the SELECT would fail and the swallowed error yielded an empty
            # tree — reported from a Termux install); probe once and degrade.
            try:
                has_display_name = any(
                    r[1] == "display_name"
                    for r in con.execute("PRAGMA table_info(sessions)"))
            except sqlite3.Error:
                has_display_name = False
            cols = ("id, parent_session_id, cwd, title, display_name, started_at, ended_at"
                    if has_display_name else
                    "id, parent_session_id, cwd, title, started_at, ended_at")
            rows = con.execute(
                f"SELECT {cols} FROM sessions WHERE cwd=?", (str(project_dir),)).fetchall()
            sessions = []
            for row in rows:
                turns = self._turns(con, row["id"])
                meta = SessionMeta(
                    session_id=row["id"],
                    path=self._db_path(),  # informational; Hermes has no per-session file
                    project_slug=Path(row["cwd"]).name if row["cwd"] else "",
                    cwd=row["cwd"],
                    forked_from_session=row["parent_session_id"],
                    ai_title=row["title"],
                    custom_title=row["display_name"] if has_display_name else None,
                    first_user_text=turns[0].text if turns else None,
                    message_count=len(turns),
                )
                meta.mtime = row["ended_at"] or row["started_at"] or 0.0  # epoch seconds
                sessions.append(meta)
            return sessions
        except sqlite3.Error as exc:
            # never hide a scan failure behind an empty tree
            print(f"warning: hermes adapter scan failed: {exc}", file=sys.stderr)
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
        return (
            os.environ.get("SESSIONTREE_HERMES_BIN")
            or shutil.which("hermes")
            or "hermes"
        )

    def missing_binary_hint(self) -> str:
        return "SESSIONTREE_HERMES_BIN"
