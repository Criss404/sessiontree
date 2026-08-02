"""External-rename driver: tmux-chauffeured resume with the harness's name flag.

The harness itself writes the title record (sessiontree never hand-writes
storage). Flow: start a detached tmux session running `<bin> --resume <id>
-n "<name>"`, poll harness storage until the new name lands (single source
of truth), send the in-session quit command, kill on grace timeout. On any
failure nothing was written, so there is nothing to roll back.
"""
from __future__ import annotations

import shlex
import shutil
import subprocess
import time
from typing import Callable

POLL_INTERVAL = 0.5
RENAME_TIMEOUT = 30.0  # REQUIREMENTS §27.2-Q4; bump to 60 only if real-data tests demand it
QUIT_GRACE = 10.0


def tmux_available() -> bool:
    return shutil.which("tmux") is not None


class TmuxRunner:
    """Thin tmux wrapper; tests inject a fake with the same surface."""

    def __init__(self, name: str):
        self.name = name

    def _tmux(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["tmux", *args], capture_output=True, text=True)

    def start(self, cmd: list[str], cwd: str | None) -> bool:
        self._tmux("kill-session", "-t", self.name)  # clear a stale leftover
        args = ["new-session", "-d", "-s", self.name, "-x", "200", "-y", "50"]
        if cwd:
            args += ["-c", cwd]
        return self._tmux(*args, shlex.join(cmd)).returncode == 0

    def send_line(self, text: str) -> None:
        self._tmux("send-keys", "-t", self.name, "-l", text)
        self._tmux("send-keys", "-t", self.name, "Enter")

    def alive(self) -> bool:
        return self._tmux("has-session", "-t", self.name).returncode == 0

    def kill(self) -> None:
        self._tmux("kill-session", "-t", self.name)


def drive_rename(
    spawn_cmd: list[str],
    cwd: str | None,
    applied: Callable[[], bool],
    quit_line: str,
    runner: TmuxRunner,
    timeout: float = RENAME_TIMEOUT,
    grace: float = QUIT_GRACE,
) -> str:
    """Returns "ok", "spawn" or "timeout" (error keys map to i18n messages)."""
    if not runner.start(spawn_cmd, cwd):
        return "spawn"
    deadline = time.monotonic() + timeout
    ok = False
    while time.monotonic() < deadline:
        if applied():
            ok = True
            break
        if not runner.alive():
            ok = applied()  # exited on its own: one last storage check decides
            break
        time.sleep(POLL_INTERVAL)
    if not ok:
        runner.kill()
        return "timeout"
    runner.send_line(quit_line)
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        if not runner.alive():
            return "ok"
        time.sleep(POLL_INTERVAL)
    runner.kill()  # name already landed; killing is just cleanup
    return "ok"


def rename_session(adapter, session, new_name: str, runner: TmuxRunner | None = None,
                   timeout: float = RENAME_TIMEOUT, grace: float = QUIT_GRACE) -> str:
    """One entry point for both routes; returns "ok" or an error key."""
    direct = adapter.rename_command(session, new_name)
    if direct is not None:
        try:
            proc = subprocess.run(direct, capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired):
            return "spawn"
        if proc.returncode != 0:
            return "spawn"
        return "ok" if adapter.rename_applied(session, new_name) else "timeout"
    runner = runner or TmuxRunner(f"sessiontree-rename-{session.session_id[:8]}")
    return drive_rename(
        adapter.rename_spawn_command(session, new_name),
        adapter.spawn_cwd(session),
        lambda: adapter.rename_applied(session, new_name),
        adapter.rename_quit_command,
        runner,
        timeout=timeout,
        grace=grace,
    )
