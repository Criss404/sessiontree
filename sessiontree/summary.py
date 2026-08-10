"""One-line session summaries for the preview pane (v3.1, REQUIREMENTS §34.5).

Each session gets a one-sentence summary of what it ultimately did, generated
from ITS OWN conversation only: the copied fork prefix is cut by identity
intersection with the parent file (uuid rule, §34.4 Q3), so an unrelated
branch never pollutes the summary. Results are cached per session in
``data_dir()/summaries/<session_id>.json``, invalidated by an mtime snapshot
of the session file; the cache format is versioned so older panel-era
long summaries are ignored.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .adapters.base import ConversationTurn, SessionMeta
from .state import data_dir

CACHE_FORMAT = "one-line-1"

# Token budget for the conversation input (hard-coded algorithm constant,
# same policy as fps clamps: not a user-facing style knob).
SUMMARY_TOKEN_BUDGET = 6000
_CHARS_PER_TOKEN = 2


def cache_dir() -> Path:
    return data_dir() / "summaries"


def cache_path(session_id: str) -> Path:
    return cache_dir() / f"{session_id}.json"


def snapshot_of(files: list[Path]) -> dict[str, float]:
    snap: dict[str, float] = {}
    for p in files:
        try:
            snap[str(p)] = p.stat().st_mtime
        except OSError:
            snap[str(p)] = 0.0
    return snap


def load_summary(session_id: str, files: list[Path]) -> str | None:
    """Cached one-line text when the format matches and every file matches
    the snapshot, else None (old panel-era long summaries are skipped)."""
    path = cache_path(session_id)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if data.get("format") != CACHE_FORMAT or data.get("snapshot") != snapshot_of(files):
        return None
    text = data.get("text")
    return text if isinstance(text, str) else None


def save_summary(session_id: str, files: list[Path], text: str) -> None:
    cache_dir().mkdir(parents=True, exist_ok=True)
    data = {
        "format": CACHE_FORMAT,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "snapshot": snapshot_of(files),
        "text": text,
    }
    path = cache_path(session_id)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def own_turns(adapter, meta: SessionMeta,
              by_id: dict[str, SessionMeta]) -> list[ConversationTurn]:
    """The session's own conversation (copied fork prefix cut); the parent
    file missing means no cut, but a one-liner tolerates that gracefully."""
    exclude: set[str] | None = None
    if meta.forked_from_session:
        parent = by_id.get(meta.forked_from_session)
        if parent is not None and getattr(parent, "path", None) and Path(parent.path).is_file():
            exclude = adapter.conversation_ids(Path(parent.path))
    return adapter.conversation_turns(meta, exclude_ids=exclude)


def _format_turns(turns: list[ConversationTurn]) -> str:
    lines: list[str] = []
    for t in turns:
        head = "user" if t.role == "user" else "assistant"
        lines.append(f"[{head}] {t.text.strip()}")
    return "\n".join(lines)


def _budget_cut(text: str) -> str:
    """Keep the head (motivation) and the tail (outcome), drop the middle
    when the budget overflows; the tail matters most for 'what did it do'."""
    limit = SUMMARY_TOKEN_BUDGET * _CHARS_PER_TOKEN
    if len(text) <= limit:
        return text
    return text[: int(limit * 0.3)] + "\n[…]\n" + text[-int(limit * 0.7):]


_HEADING_RE = re.compile(r"^#{1,6}\s*")
_LIST_RE = re.compile(r"^[-*+]\s+")
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
_PROGRESS_RE = re.compile(r"^>\s*")  # CLI progress lines, e.g. opencode's "> build · …"
_WARNING_RE = re.compile(r"^Warning:")  # claude -p's "no stdin data received" noise


def display_text(text: str) -> str:
    """Light markdown strip for the preview pane: ANSI escapes, progress and
    warning lines, heading markers, list bullets, **bold** and backticks are
    removed so the raw text reads cleanly. The cache keeps the raw text."""
    out: list[str] = []
    for line in text.splitlines():
        s = _ANSI_RE.sub("", line).strip()
        if not s or _PROGRESS_RE.match(s) or _WARNING_RE.match(s):
            continue
        s = _HEADING_RE.sub("", s)
        s = _LIST_RE.sub("", s)
        s = s.replace("**", "").replace("`", "")
        out.append(s)
    return "\n".join(out)


def build_prompt(template: str, turns: list[ConversationTurn]) -> str:
    return template + "\n\n" + _budget_cut(_format_turns(turns))
