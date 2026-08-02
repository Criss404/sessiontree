"""Harness-neutral data model and adapter interface."""
from __future__ import annotations

import subprocess
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from ..i18n import tr

ACTIVE_WINDOW_SECONDS = 120
LABEL_MAX_LEN = 60


@dataclass
class SessionMeta:
    session_id: str
    path: Path
    project_slug: str
    cwd: str | None = None
    forked_from_session: str | None = None
    forked_from_message: str | None = None
    ai_title: str | None = None
    custom_title: str | None = None
    first_user_text: str | None = None
    message_count: int = 0
    last_timestamp: datetime | None = None
    mtime: float = 0.0  # adapter-populated freshness (file mtime, DB row time, …)
    children: list["SessionMeta"] = field(default_factory=list)
    orphan: bool = False

    @property
    def is_active(self) -> bool:
        return (time.time() - self.mtime) < ACTIVE_WINDOW_SECONDS

    @property
    def last_active(self) -> float:
        if self.last_timestamp is not None:
            return self.last_timestamp.timestamp()
        return self.mtime


@dataclass
class UserTurn:
    index: int  # 1-based turn number, same counting rules as message_count
    text: str
    timestamp: datetime | None


def format_age(epoch: float) -> str:
    delta = max(0, time.time() - epoch)
    if delta < 60:
        return tr("age.now")
    if delta < 3600:
        return tr("age.min", n=int(delta // 60))
    if delta < 86400:
        return tr("age.hour", n=int(delta // 3600))
    if delta < 86400 * 30:
        return tr("age.day", n=int(delta // 86400))
    return datetime.fromtimestamp(epoch, tz=timezone.utc).astimezone().strftime("%Y-%m-%d")


class HarnessAdapter(ABC):
    """One adapter per harness; the interface mirrors the TUI/CLI call surface.

    Harness-neutral behavior (spawn, display name, availability) lives here as
    concrete defaults; subclasses override only what genuinely differs. The
    per-harness spawn hook is ``resume_command``; the default is the
    ``--resume [--fork-session]`` convention shared by the JSONL-family CLIs.
    """

    name: str
    display_name: str
    require_cwd: bool = False  # refuse to spawn when the recorded cwd is unreachable
    supports_fork: bool = True  # False = no external fork command; the f key explains instead
    fork_hint: str = ""  # in-session command that forks (e.g. "/branch"); shown when supports_fork is False
    supports_rename: bool = False  # True = the harness real name can be written from outside
    rename_quit_command: str = "/quit"  # in-session command the rename driver sends once the new name lands

    # ---------- data access (harness-specific) ----------

    @abstractmethod
    def projects_root(self) -> Path: ...

    @abstractmethod
    def list_projects(self) -> list[Path]: ...

    @abstractmethod
    def scan_project(self, project_dir: Path) -> list[SessionMeta]: ...

    @abstractmethod
    def resolve_project(self, args_project: str | None) -> Path | None:
        """Locate the project for the current directory (or an explicit id)."""
        ...

    @abstractmethod
    def user_turns(self, session: SessionMeta) -> list[UserTurn]: ...

    @abstractmethod
    def binary(self) -> str: ...

    # ---------- harness-neutral defaults ----------

    def preview_user_texts(self, session: SessionMeta, head: int = 3, tail: int = 3, width: int = 120) -> list[str]:
        """Head/tail slice of the user turns, whitespace-collapsed and truncated.
        Derives from user_turns; adapters override only if they can preview more cheaply."""
        texts = [" ".join(t.text.split()) for t in self.user_turns(session)]
        texts = [t[:width] + ("…" if len(t) > width else "") for t in texts]
        if len(texts) <= head + tail:
            return texts
        return texts[:head] + [tr("preview.total", n=len(texts))] + texts[-tail:]

    def project_display_name(self, project_dir: Path, sessions: list[SessionMeta]) -> str:
        for s in sessions:
            if s.cwd:
                return Path(s.cwd).name or s.cwd
        return project_dir.name

    def is_available(self) -> bool:
        """Present on this machine? Owns its own error handling so a locked or
        unreadable data store skips the harness instead of crashing detection."""
        try:
            return bool(self.list_projects())
        except Exception:
            return False

    def missing_binary_hint(self) -> str:
        return ""

    def resume_command(self, session: SessionMeta, fork: bool = False) -> list[str]:
        cmd = [self.binary(), "--resume", session.session_id]
        if fork:
            cmd.append("--fork-session")
        return cmd

    # ---------- external rename (v2.6) ----------

    def rename_command(self, session: SessionMeta, new_name: str) -> list[str] | None:
        """Synchronous external rename command; None = this harness needs the
        tmux driver (spawn + in-session write + quit) instead."""
        return None

    def rename_spawn_command(self, session: SessionMeta, new_name: str) -> list[str]:
        """Driver route: resume the session with the harness's own name flag,
        so the harness itself writes the title record (never hand-written)."""
        return self.resume_command(session) + ["-n", new_name]

    def rename_applied(self, session: SessionMeta, new_name: str) -> bool:
        """Success check against harness storage (the single source of truth)."""
        for s in self.scan_project(session.path.parent):
            if s.session_id == session.session_id:
                return new_name in (s.custom_title, s.ai_title)
        return False

    def spawn_cwd(self, session: SessionMeta) -> str | None:
        return session.cwd if session.cwd and Path(session.cwd).is_dir() else None

    def run_session(self, session: SessionMeta, fork: bool = False) -> int:
        """Blocking spawn; must be called while the TUI is suspended."""
        if self.require_cwd and self.spawn_cwd(session) is None:
            print(tr("spawn.cwd_unreachable", cwd=session.cwd or "?"))
            input(tr("spawn.press_enter"))
            return 1
        try:
            proc = subprocess.run(self.resume_command(session, fork), cwd=self.spawn_cwd(session))
            return proc.returncode
        except FileNotFoundError:
            print(tr("spawn.not_found", bin=self.binary(), hint=self.missing_binary_hint()))
            input(tr("spawn.press_enter"))
            return 127
