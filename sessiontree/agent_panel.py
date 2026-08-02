"""Agent panel: ask the harness's own CLI about the selected session or
branch, conversationally (REQUIREMENTS §34).

Rendering contract (REQUIREMENTS §34.1 Q7, revised after real-terminal
findings): Textual's compositor is "front wins" with no cross-widget
transparency or alpha blending (verified in _compositor.py and issue #3676),
so the panel's visuals — dim veil, art/petal window, title, Q/A text — are
painted by the *tree itself* in its own render_line (the same proven path that
draws the art you already see). This widget only holds the conversation state
and the single interactive piece: the bottom input box. That guarantees the
art stays visible in every terminal mode: in ANSI/transparent terminals any
darkening collapses to black, so the tree darkens the window only in
truecolor mode and leaves the art untouched in ANSI mode.

Every question spawns the harness CLI in single-shot mode inside a scratch
working directory (so the generated sessions never touch the user's real
projects); the conversation history is stitched into each prompt (§34.1 Q3),
and the target session/branch files are passed as paths for the agent to read
itself (§34.1 Q5).
"""
from __future__ import annotations

import os
import signal
import threading
from pathlib import Path

from rich.color import Color, ColorTriplet, ColorType
from rich.segment import Segment
from rich.style import Style
from textual.app import ComposeResult
from textual.css.query import NoMatches
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import Input

from .adapters.base import scratch_dir
from .i18n import tr

HISTORY_LIMIT = 10

# Truecolor frosted veil painted by the tree over the panel window: every
# cell in the window (blank, art or petal) is uniformly darkened — same hue
# as the tree, just one shade darker, so art and petals blend with the veil
# seamlessly (a separate veil color produced visible black-edged squares
# around petal cells and a hue shift that read as a render failure).
# ANSI/transparent terminals skip this entirely: any darkening collapses to
# black there, so the panel text just floats over the untouched art.
_DARKEN_FACTOR = 0.7


def _darken_color(color: Color) -> Color:
    if color.type == ColorType.TRUECOLOR and color.triplet is not None:
        t = color.triplet
        return Color.from_triplet(ColorTriplet(
            int(t.red * _DARKEN_FACTOR), int(t.green * _DARKEN_FACTOR), int(t.blue * _DARKEN_FACTOR)))
    return color


def _split_seg(seg: Segment, k: int) -> tuple[Segment | None, Segment | None]:
    """Split a segment at cell offset k -> (left, right); either may be None."""
    from rich.cells import cell_len

    if k <= 0:
        return None, seg
    if k >= seg.cell_length:
        return seg, None
    text = seg.text
    pos = 0
    i = 0
    while i < len(text) and pos < k:
        pos += cell_len(text[i])
        i += 1
    return Segment(text[:i], seg.style), Segment(text[i:], seg.style)


def _darken_seg(seg: Segment) -> Segment:
    style = seg.style
    if style is not None:
        if style.color is not None and style.color.type == ColorType.TRUECOLOR:
            style = style + Style(color=_darken_color(style.color))
        if style.bgcolor is not None and style.bgcolor.type == ColorType.TRUECOLOR:
            style = style + Style(bgcolor=_darken_color(style.bgcolor))
    return Segment(seg.text, style)


def _frost_window(strip: Strip, x0: int, x1: int) -> Strip:
    """Truecolor frosted veil: uniformly darken every cell in the window.

    Rebuilds the strip segment by segment (never Strip.divide: divide
    corrupts the cell-length bookkeeping of CJK-bearing strips and silently
    drops everything after the cut)."""
    out: list[Segment] = []
    pos = 0
    for seg in strip:
        seg_start, seg_end = pos, pos + seg.cell_length
        pos = seg_end
        if seg_end <= x0 or seg_start >= x1:
            out.append(seg)
            continue
        left, mid, right = seg, None, None
        if seg_start < x0:
            left, mid = _split_seg(seg, x0 - seg_start)
        else:
            left = None
            mid = seg
        if seg_end > x1:
            mid, right = _split_seg(mid, x1 - max(seg_start, x0))
        if left is not None:
            out.append(left)
        if mid is not None:
            out.append(_darken_seg(mid))
        if right is not None:
            out.append(right)
    return Strip(out, strip.cell_length)


def _paint_text(strip: Strip, x: int, text: str, style: Style) -> Strip:
    """Replace cells [x, x+width) with styled text (text must fit), rebuilding
    the strip segment by segment — never Strip.divide (see _frost_window)."""
    from rich.cells import cell_len

    width = cell_len(text)
    out: list[Segment] = []
    pos = 0
    painted = False
    for seg in strip:
        seg_start, seg_end = pos, pos + seg.cell_length
        pos = seg_end
        if not painted and seg_end > x:
            left, mid = None, seg
            if seg_start < x:
                left, mid = _split_seg(seg, x - seg_start)
            if mid is not None and x + width < seg_end and x + width > seg_start:
                _, mid = _split_seg(mid, x + width - max(seg_start, x))
            if left is not None and left.cell_length > 0:
                out.append(left)  # the part before the painted cells
            if not painted:
                out.append(Segment(text, style))
                painted = True
            if mid is not None and mid.cell_length > 0:
                out.append(mid)  # the remainder after the painted cells
            continue
        out.append(seg)
    if not painted:
        out.append(Segment(text, style))
    return Strip(out, strip.cell_length)


class _AgentInput(Input):
    def key_escape(self, event) -> None:
        event.stop()
        self.app.action_toggle_agent_panel()


class AgentPanel(Widget):
    """Conversational state + the bottom input box; visuals are tree-drawn."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.target: list[Path] = []  # session files the agent should read
        self.label: str = ""  # title shown in the header (branch label · harness)
        self._scratch = scratch_dir()
        self._proc = None
        self._history: list[tuple[str, str]] = []
        self._pending: str | None = None  # question being answered

    def compose(self) -> ComposeResult:
        yield _AgentInput(placeholder=tr("agent.placeholder"), id="agent-input")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "agent-input":
            self.send(event.value)

    def render_line(self, y: int) -> Strip:
        # fully transparent: the tree draws everything above the input box
        return Strip.blank(self.size.width)

    # ---------- open / close ----------

    def open_for(self, files: list[Path], title: str) -> None:
        self.target = files
        self.label = title
        self._scratch = scratch_dir()
        self._history = []
        self._pending = None
        self._proc = None
        self.display = True
        inp = self.query_one("#agent-input", Input)
        inp.value = ""
        inp.disabled = False
        inp.focus()

    def close_panel(self) -> None:
        self._cancel()
        self._proc = None
        self.display = False

    def is_open(self) -> bool:
        return self.display

    def last_answer(self) -> str | None:
        """The most recent assistant answer (what saving appends)."""
        if self._history:
            return self._history[-1][1]
        return None

    def _cancel(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except (ProcessLookupError, OSError):
                pass

    # ---------- conversation ----------

    def send(self, question: str) -> None:
        if self._pending is not None or not question.strip() or not self.target:
            return
        self._pending = question
        self._touch_tree()
        inp = self.query_one("#agent-input", Input)
        inp.disabled = True
        inp.value = ""
        adapter = self.app.adapter
        prompt = self._build_prompt(question)
        timeout = int(self.app.config.agent("timeout"))
        threading.Thread(target=self._ask_worker, args=(adapter, prompt, timeout),
                         daemon=True).start()

    def _ask_worker(self, adapter, prompt: str, timeout: int) -> None:
        rc, out = adapter.ask(prompt, self._scratch, timeout=timeout,
                              on_start=lambda proc: setattr(self, "_proc", proc))
        self.app.call_from_thread(self._on_answer, rc, out)

    def _on_answer(self, rc: int, out: str) -> None:
        q = self._pending or ""
        self._pending = None
        self._proc = None
        if rc == 0 and out:
            self._history.append((q, out))
        else:
            reason = out or tr("agent.failed", rc=rc)
            self._history.append((q, f"[{reason}]"))
        self._touch_tree()
        inp = self.query_one("#agent-input", Input)
        inp.disabled = False
        inp.focus()

    def _touch_tree(self) -> None:
        try:
            self.app.query_one("#tree").refresh()
        except NoMatches:
            pass

    def _build_prompt(self, question: str) -> str:
        template = str(self.app.config.agent("prompt_template")) or tr("agent.template")
        lines = [template, "", tr("agent.files_intro")]
        lines += [str(p) for p in self.target]
        if self._history:
            lines += ["", tr("agent.history_intro")]
            for q, a in self._history[-HISTORY_LIMIT:]:
                lines += [tr("agent.q_prefix") + q, tr("agent.a_prefix") + a]
        lines += ["", tr("agent.question_prefix") + question]
        return "\n".join(lines)

    # ---------- tree-drawn content ----------

    def body_lines(self, width: int) -> list[tuple[int, str, Style]]:
        """(y, text, style) rows the tree paints inside the panel window."""
        from rich.cells import cell_len

        lines: list[tuple[int, str, Style]] = []
        y = 0

        def wrap(text: str, style: Style) -> None:
            nonlocal y
            for raw in text.splitlines() or [""]:
                while cell_len(raw) > width and width > 0:
                    cut = width
                    while cut > 0 and cell_len(raw[:cut]) > width:
                        cut -= 1
                    lines.append((y, raw[:cut], style))
                    raw = raw[cut:]
                    y += 1
                lines.append((y, raw, style))
                y += 1

        wrap(self.label, Style(bold=True))
        y += 1  # gap under the title
        for q, a in self._history:
            wrap(tr("agent.q_prefix") + q, Style(bold=True))
            wrap(a, Style())
            y += 1
        if self._pending is not None:
            wrap(tr("agent.q_prefix") + self._pending, Style(bold=True))
            wrap(tr("agent.thinking"), Style(dim=True))
        return lines
