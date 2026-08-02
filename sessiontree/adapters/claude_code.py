"""Claude Code adapter.

Data lives in ~/.claude/projects (POSIX hosts) or, under WSL, on the Windows
side. Sessions are JSONL of the same family as Qoder; the only divergences are
the junk-record list (verified against real data), Windows/UNC cwd mapping, and
the spawn binary. Cross-boundary (WSL) handling is a conditional branch, not a
baked-in assumption: native POSIX hosts hit none of it.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
from pathlib import Path

from .jsonl_family import JsonlFamilyAdapter

CLAUDE_PROJECTS = Path.home() / ".claude" / "projects"
_DRIVE_RE = re.compile(r"^([A-Za-z]):[\\/]?(.*)$")
_WSL_UNC_HOSTS = ("wsl.localhost", "wsl$")


def cc_normalize_cwd(raw: str, *, distro: str | None, on_windows: bool) -> str | None:
    """Recorded cwd -> path usable on THIS machine, or None if unreachable.

    POSIX paths pass through (native Linux/macOS, or already-mapped). Windows
    forms are mapped only when running under WSL; on native Windows the Windows
    path is already usable and returned as-is.
    """
    raw = raw.strip()
    if not raw:
        return None
    if raw.startswith("/"):
        return raw
    if on_windows:
        return raw  # native Windows: the recorded path is directly usable
    if raw.startswith("\\\\"):  # UNC, e.g. \\wsl.localhost\<distro>\home\<user>
        parts = [p for p in raw.lstrip("\\").split("\\") if p != ""]
        if len(parts) >= 2 and parts[0].lower() in _WSL_UNC_HOSTS:
            if distro and parts[1] == distro:
                return "/" + "/".join(parts[2:])
            return None  # a different distro's filesystem is not reachable here
        return None
    m = _DRIVE_RE.match(raw)
    if m and distro:  # drive form maps to /mnt/<letter> only under WSL
        rest = m.group(2).replace("\\", "/")
        mapped = f"/mnt/{m.group(1).lower()}/{rest}"
        return mapped.rstrip("/") or f"/mnt/{m.group(1).lower()}"
    return None


def cc_slug_for_cwd(cwd: str, *, distro: str | None, on_windows: bool) -> str:
    """Inverse of the cwd mapping: reconstruct the path CC would have recorded,
    then apply CC's slug rule (every non-alphanumeric char -> '-')."""
    if not on_windows and distro and cwd.startswith("/"):
        m = re.match(r"^/mnt/([a-zA-Z])(/.*)?$", cwd)
        if m:
            rest = (m.group(2) or "").replace("/", "\\")
            cwd = f"{m.group(1).upper()}:{rest}" if rest else f"{m.group(1).upper()}:\\"
        else:
            cwd = f"\\\\wsl.localhost\\{distro}" + cwd.replace("/", "\\")
    return re.sub(r"[^A-Za-z0-9]", "-", cwd)


class ClaudeCodeAdapter(JsonlFamilyAdapter):
    name = "claude"
    display_name = "Claude Code"

    # verified against 699 real CC user records (2026-07-30); NOT copied from Qoder.
    # CC has no goal-reminder and no interrupt-wrapper (WRAP_PREFIX stays empty).
    SYNTHETIC_PREFIXES = (
        "<command-", "<local-command", "<task-notification",
        "[Request interrupted by user",
    )
    # a recorded cwd may point to a directory that isn't reachable on this
    # machine (e.g. a foreign WSL distro); refuse rather than spawn in the wrong place
    require_cwd = True
    supports_rename = True  # --resume <id> -n "<name>" (see REQUIREMENTS §27.1)
    rename_quit_command = "/exit"

    def _distro(self) -> str | None:
        return os.environ.get("WSL_DISTRO_NAME") or None

    def projects_root(self) -> Path:
        override = os.environ.get("SESSIONTREE_CLAUDE_PROJECTS")
        if override:
            return Path(override)
        if CLAUDE_PROJECTS.is_dir():
            return CLAUDE_PROJECTS
        if self._distro():  # WSL fallback: CC is installed on the Windows side
            for m in sorted(glob.glob("/mnt/c/Users/*/.claude/projects")):
                if Path(m).is_dir():
                    return Path(m)
        return CLAUDE_PROJECTS

    def binary(self) -> str:
        return (
            os.environ.get("SESSIONTREE_CLAUDE_BIN")
            or shutil.which("claude")
            or shutil.which("claude.exe")
            or "claude"
        )

    def missing_binary_hint(self) -> str:
        return "SESSIONTREE_CLAUDE_BIN"

    def normalize_cwd(self, raw: str) -> str | None:
        return cc_normalize_cwd(raw, distro=self._distro(), on_windows=(os.name == "nt"))

    def slug_for_cwd(self, cwd: Path) -> str:
        return cc_slug_for_cwd(str(cwd), distro=self._distro(), on_windows=(os.name == "nt"))
