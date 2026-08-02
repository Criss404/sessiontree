"""Build the fork lineage forest and resolve node labels."""
from __future__ import annotations

from .adapters import base as _base
from .adapters.base import SessionMeta
from .state import State


def build_forest(sessions: list[SessionMeta], state: State | None = None) -> list[SessionMeta]:
    by_id = {s.session_id: s for s in sessions}
    roots: list[SessionMeta] = []
    for s in sessions:
        s.children = []
        s.orphan = False
    for s in sessions:
        pid = s.forked_from_session
        if not pid and state is not None:
            pid = state.lineage(s.session_id)  # sidecar edge for lineage-less harnesses
        parent = by_id.get(pid) if pid else None
        if parent is not None and parent is not s:
            parent.children.append(s)
        else:
            if s.forked_from_session:
                # only a broken *native* edge is a real break; a stale sidecar edge just roots
                s.orphan = True
            roots.append(s)
    for s in sessions:
        s.children.sort(key=lambda c: c.last_active, reverse=True)
    roots.sort(key=lambda r: r.last_active, reverse=True)
    return roots


def label_for(session: SessionMeta, state: State, max_len: int | None = None) -> str:
    limit = max_len or _base.LABEL_MAX_LEN
    alias = state.alias(session.session_id)
    raw = alias or session.custom_title or session.ai_title or session.first_user_text or session.session_id[:8]
    raw = " ".join(raw.split())
    if len(raw) > limit:
        raw = raw[: limit - 1] + "…"
    return raw


def visible_forest(roots: list[SessionMeta], state: State, show_archived: bool) -> list[SessionMeta]:
    """Prune archived nodes (with their subtrees) unless show_archived."""
    if show_archived:
        return roots

    def prune(nodes: list[SessionMeta]) -> list[SessionMeta]:
        kept = []
        for n in nodes:
            if state.archived(n.session_id):
                continue
            n = _shallow_copy_with_children(n, prune(n.children))
            kept.append(n)
        return kept

    return prune(roots)


def filter_forest(roots: list[SessionMeta], state: State, needle: str) -> list[SessionMeta]:
    """Keep nodes whose label matches, plus their ancestor paths."""
    needle_low = needle.lower()

    def walk(node: SessionMeta) -> SessionMeta | None:
        kept_children = [c for c in (walk(ch) for ch in node.children) if c is not None]
        if needle_low in label_for(node, state).lower() or kept_children:
            return _shallow_copy_with_children(node, kept_children)
        return None

    return [r for r in (walk(root) for root in roots) if r is not None]


def _shallow_copy_with_children(node: SessionMeta, children: list[SessionMeta]) -> SessionMeta:
    import copy

    clone = copy.copy(node)
    clone.children = children
    return clone
