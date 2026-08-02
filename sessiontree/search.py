"""In-memory full-text index over user prompts (REQUIREMENTS §30).

Scope: the current harness, all its projects. Text indexed = user prompts
only (same口径 as the turn browser). Rebuilds incrementally on file mtime
changes; never writes harness storage. Pure stdlib.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

from .adapters.base import HarnessAdapter, SessionMeta
from .state import State
from .tree import label_for

SNIPPET_WIDTH = 40
RESULT_LIMIT = 200


@dataclass
class SearchHit:
    session: SessionMeta
    project_name: str
    label: str
    timestamp: float
    text: str
    start: int  # match start in the original text


def _snippet(text: str, start: int, qlen: int, width: int = SNIPPET_WIDTH) -> tuple[str, int]:
    """Slice around the match; returns (snippet, offset of the match in it)."""
    half = width // 2
    lo = max(0, start - half)
    hi = min(len(text), start + qlen + half)
    pre = "…" if lo > 0 else ""
    post = "…" if hi < len(text) else ""
    return pre + text[lo:hi] + post, start - lo + len(pre)


def _file_snapshot(project: Path) -> dict[str, tuple[int, int]] | None:
    """file -> (mtime_ns, size) for JSONL projects; None for other layouts."""
    if project.is_file():
        st = project.stat()
        return {str(project): (st.st_mtime_ns, st.st_size)}
    files = sorted(project.glob("*.jsonl"))
    if not files:
        return None
    return {str(f): (f.stat().st_mtime_ns, f.stat().st_size) for f in files}


class PromptIndex:
    """Lazily built per harness; thread-safe build, lock-free reads after built."""

    def __init__(self, adapter: HarnessAdapter):
        self.adapter = adapter
        self._lock = threading.Lock()
        self._projects: dict[str, dict] = {}
        self.built = False

    def build(self, state: State, project_dir: Path | None = None) -> None:
        from .adapters.base import is_scratch_project

        targets = [project_dir] if project_dir is not None else \
            [p for p in self.adapter.list_projects() if not is_scratch_project(p)]
        with self._lock:
            seen: set[str] = set()
            for project in targets:
                key = str(project)
                seen.add(key)
                entry = self._projects.get(key)
                snap = _file_snapshot(project)
                if entry is not None and snap is not None and entry["snap"] == snap:
                    continue  # nothing changed in this project
                sessions = self.adapter.scan_project(project)
                if entry is not None and snap is None and entry["snap"] is None:
                    old_ids = set(entry["meta"])
                    new_ids = {s.session_id for s in sessions}
                    if old_ids == new_ids:
                        continue
                turns = {s.session_id: self.adapter.user_turns(s) for s in sessions}
                meta = {s.session_id: s for s in sessions}
                self._projects[key] = {
                    "snap": snap,
                    "turns": turns,
                    "meta": meta,
                    "display": self.adapter.project_display_name(project, sessions),
                }
            for key in list(self._projects):
                if key not in seen:
                    del self._projects[key]
            self.built = True

    def search(self, query: str, state: State, limit: int = RESULT_LIMIT) -> list[SearchHit]:
        q = query.lower().strip()
        if not q or not self.built:
            return []
        hits: list[SearchHit] = []
        for entry in self._projects.values():
            meta = entry["meta"]
            for sid, turns in entry["turns"].items():
                m = meta.get(sid)
                for t in turns:
                    low = t.text.lower()
                    idx = low.find(q)
                    if idx < 0:
                        continue
                    ts = t.timestamp.timestamp() if t.timestamp else (m.last_active if m else 0.0)
                    label = label_for(m, state) if m else sid[:8]
                    hits.append(SearchHit(session=m, project_name=entry["display"], label=label,
                                          timestamp=ts, text=t.text, start=idx))
        hits.sort(key=lambda h: h.timestamp, reverse=True)
        return hits[:limit]

    def count(self, query: str, state: State) -> int:
        """Full hit count (uncapped) — for the 'N more' hint."""
        q = query.lower().strip()
        if not q or not self.built:
            return 0
        n = 0
        for entry in self._projects.values():
            for sid, turns in entry["turns"].items():
                for t in turns:
                    if q in t.text.lower():
                        n += 1
        return n
