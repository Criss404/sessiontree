"""Summary view for the agent panel (v3.0, REQUIREMENTS §34.4).

Each tree node gets its own summary generated from ITS OWN session files only:
the copied fork prefix is cut by identity intersection with the parent file
(uuid rule, §34.4 Q3), so an unrelated branch never pollutes the mainline
segments and vice versa. Summaries are cached per node in
``data_dir()/summaries/<session_id>.json``, invalidated by an mtime snapshot
of every file the node covers. The branch segment's prompt carries the
parent's cached summary as background (§34.4 Q2).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .adapters.base import ConversationTurn, SessionMeta
from .state import data_dir

# Token budget for one segment's conversation input (hard-coded algorithm
# constant, same policy as fps clamps: not a user-facing style knob).
SUMMARY_TOKEN_BUDGET = 6000
# Rough CJK chars per token for the budget cut.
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
    """Cached text when every file matches the snapshot, else None."""
    path = cache_path(session_id)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if data.get("snapshot") != snapshot_of(files):
        return None
    text = data.get("text")
    return text if isinstance(text, str) else None


def save_summary(session_id: str, files: list[Path], text: str) -> None:
    cache_dir().mkdir(parents=True, exist_ok=True)
    data = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "snapshot": snapshot_of(files),
        "text": text,
    }
    path = cache_path(session_id)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def node_files(meta: SessionMeta, descendants: list[SessionMeta]) -> list[Path]:
    """Session files a node covers: its own session plus (for a branch node)
    every descendant's — the subtree snapshot key and the prompt input."""
    files: list[Path] = []
    seen: set[str] = set()
    for m in [meta] + descendants:
        p = getattr(m, "path", None)
        if p is None or not Path(p).is_file():
            continue
        if str(p) not in seen:
            seen.add(str(p))
            files.append(Path(p))
    return files


def own_turns(adapter, meta: SessionMeta,
              by_id: dict[str, SessionMeta]) -> tuple[list[ConversationTurn], str | None]:
    """The node's own conversation (copied fork prefix cut), plus an orphan
    note when the parent file is missing so the prefix could not be cut."""
    exclude: set[str] | None = None
    note: str | None = None
    if meta.forked_from_session:
        parent = by_id.get(meta.forked_from_session)
        if parent is not None and getattr(parent, "path", None) and Path(parent.path).is_file():
            exclude = adapter.conversation_ids(Path(parent.path))
        else:
            note = "orphan"
    return adapter.conversation_turns(meta, exclude_ids=exclude), note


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
    from .i18n import tr

    head = text[: int(limit * 0.3)]
    tail = text[-int(limit * 0.7):]
    return head + "\n" + tr("summary.budget_note") + "\n" + tail


_HEADING_RE = re.compile(r"^#{1,6}\s*")
_LIST_RE = re.compile(r"^[-*+]\s+")


def display_text(text: str) -> str:
    """Light markdown strip for the panel view only: heading markers, list
    bullets, **bold** and backticks are removed so the raw text reads cleanly
    in the tree-drawn pane. The cache and appended files keep the raw text."""
    out: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        s = _HEADING_RE.sub("", s)
        s = _LIST_RE.sub("", s)
        s = s.replace("**", "").replace("`", "")
        out.append(s)
    return "\n".join(out)


def build_prompt(template: str, label: str, turns: list[ConversationTurn],
                 parent_summary: str | None) -> str:
    from .i18n import tr

    body = _budget_cut(_format_turns(turns))
    lines = [template, "", tr("summary.segment_intro", label=label), body]
    if parent_summary:
        lines += ["", tr("summary.parent_background"), parent_summary]
    return "\n".join(lines)
