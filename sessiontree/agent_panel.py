"""Summary panel (v3.0, REQUIREMENTS §34.4): read-only per-node summaries.

Pressing `a` shows the ancestor chain's summaries (mainline) plus the selected
branch's own segment; [生成总结] generates the missing/stale segments
sequentially (each from its own files, copied fork prefix cut), [追加文件]
appends the whole view to a file the user picks.

Rendering contract (unchanged from v2.10): Textual's compositor is "front
wins" with no cross-widget transparency, so the panel's visuals — dim veil,
title, segments — are painted by the *tree itself* in its render_line, and
this widget only hosts the two buttons at the bottom-right and the view state.
In ANSI/transparent terminals any darkening collapses to black, so the tree
darkens the window only in truecolor mode.
"""
from __future__ import annotations

import signal
import threading

from rich.color import Color, ColorTriplet, ColorType
from rich.segment import Segment
from rich.style import Style
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.css.query import NoMatches
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import Button, Label

from . import summary
from .adapters.base import scratch_dir
from .i18n import tr

# Truecolor frosted veil painted by the tree over the panel window (see v2.10:
# same-hue darkening blends art/petals seamlessly; ANSI skips it entirely).
_DARKEN_FACTOR = 0.7
# rows reserved at the bottom of the tree area for the button widget
# (target line + two bordered buttons)
BUTTON_ROWS = 4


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
    corrupts the cell-length bookkeeping of CJK-bearing strips)."""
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


class SummarySegment:
    """One node's summary segment: a mainline ancestor or the selected branch."""

    def __init__(self, session_id: str, label: str, files: list):
        self.session_id = session_id
        self.label = label
        self.files = files
        self.text: str | None = summary.load_summary(session_id, files)
        self.note: str | None = None
        self.state = "cached" if self.text is not None else "missing"


class AgentPanel(Widget):
    """View state + the two buttons; visuals are tree-drawn."""

    can_focus = True

    def __init__(self, **kw):
        super().__init__(**kw)
        self.segments: list[SummarySegment] = []
        self.scroll = 0
        self.generating = False
        self._cancelled = False
        self._gen_i, self._gen_n = 0, 0
        self._proc = None
        self._scratch = scratch_dir()
        self._adapter = None
        self._by_id: dict = {}
        self._template = ""

    def compose(self) -> ComposeResult:
        yield Vertical(
            Label("", id="agent-target"),
            Horizontal(
                Button(tr("summary.generate"), id="agent-gen"),
                Button(tr("summary.append"), id="agent-append"),
                id="agent-buttons",
            ),
            id="agent-bar",
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "agent-gen":
            self.app.action_generate_summary()
        elif event.button.id == "agent-append":
            self.app.action_append_summary()

    def render_line(self, y: int) -> Strip:
        # fully transparent: the tree draws everything above the buttons
        return Strip.blank(self.size.width)

    # ---------- keys (panel open = read-only view; tree stays frozen) ----------

    def key_up(self) -> None:
        self.scroll_up()

    def key_down(self) -> None:
        self.scroll_down()

    def key_page_up(self) -> None:
        self.scroll_page(-1)

    def key_page_down(self) -> None:
        self.scroll_page(1)

    def key_escape(self, event) -> None:
        event.stop()  # without stop the key would also fall through to app bindings
        self.app.action_clear_filter()  # closes the panel (cancelling any generation)

    def key_g(self, event) -> None:
        """Shortcut mirror of [生成总结]. stop() is mandatory: without it the
        key keeps bubbling and the app's g → search binding fires too."""
        event.stop()
        self.app.action_generate_summary()

    def key_s(self, event) -> None:
        """Shortcut mirror of [追加文件]. stop() is mandatory: without it the
        key keeps bubbling and the app's s → settings binding fires too."""
        event.stop()
        self.app.action_append_summary()

    def key_t(self, event) -> None:
        """Change the append target (no append)."""
        event.stop()
        self.app.action_change_target()

    # ---------- open / close ----------

    def open_for(self, segments: list[SummarySegment], adapter, by_id: dict, template: str) -> None:
        self.segments = segments
        self._adapter = adapter
        self._by_id = by_id
        self._template = template
        self.scroll = 0
        self.generating = False
        self._cancelled = False
        self._gen_i, self._gen_n = 0, 0
        self._proc = None
        self.display = True
        self._refresh_buttons()
        gen = self.query_one("#agent-gen", Button)
        if not gen.disabled:
            gen.focus()
        else:
            app_btn = self.query_one("#agent-append", Button)
            app_btn.focus() if not app_btn.disabled else self.focus()

    def close_panel(self) -> None:
        self._cancel_proc()
        self.generating = False
        self.display = False

    def is_open(self) -> bool:
        return self.display

    def set_target_line(self, text: str) -> None:
        """The always-visible append target under the buttons."""
        self.query_one("#agent-target", Label).update(text)

    def has_complete(self) -> bool:
        return bool(self.segments) and all(s.text for s in self.segments)

    def full_text(self) -> str:
        """The whole view (mainline + branch segments) for appending."""
        out = [f"## {s.label}\n{s.text}" for s in self.segments if s.text]
        return "\n\n".join(out)

    # ---------- generation (sequential, cancelable) ----------

    def missing(self) -> list[SummarySegment]:
        return [s for s in self.segments if s.state != "cached"]

    def generate(self) -> None:
        if self.generating or not self.missing():
            return
        self.generating = True
        self._cancelled = False
        self._refresh_buttons()
        adapter = self._adapter
        by_id = self._by_id
        template = self._template
        timeout = int(self.app.config.agent("timeout"))
        threading.Thread(target=self._worker, args=(adapter, by_id, template, timeout),
                         daemon=True).start()

    def cancel(self) -> None:
        self._cancelled = True
        self._cancel_proc()

    def _cancel_proc(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None and proc.poll() is None:
            try:
                import os

                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except (ProcessLookupError, OSError):
                pass

    def _worker(self, adapter, by_id: dict, template: str, timeout: int) -> None:
        from .summary import own_turns

        todo = [s for s in self.segments if s.state != "cached"]
        total = len(todo)
        for i, seg in enumerate(todo, 1):
            self.app.call_from_thread(self._start_segment, seg, i, total)
            turns, note = own_turns(adapter, by_id[seg.session_id], by_id)
            parent = self._parent_text(seg)
            prompt = summary.build_prompt(template, seg.label, turns, parent)
            rc, out = adapter.ask(prompt, self._scratch, timeout=timeout,
                                  on_start=lambda proc: setattr(self, "_proc", proc))
            self.app.call_from_thread(self._finish_segment, seg, note, rc, out)
            if self._cancelled:
                break
        self.app.call_from_thread(self._done)

    def _parent_text(self, seg: SummarySegment) -> str | None:
        """The direct parent's cached summary as background for a fork segment."""
        meta = self._by_id.get(seg.session_id)
        if meta is None:
            return None
        pid = meta.forked_from_session or None
        if not pid:
            return None
        parent = self._by_id.get(pid)
        if parent is None:
            return None
        for s in self.segments:
            if s.session_id == pid and s.text:
                return s.text
        return None

    def _start_segment(self, seg: SummarySegment, i: int, n: int) -> None:
        seg.state = "generating"
        seg.text = None
        self._gen_i, self._gen_n = i, n
        self._touch_tree()

    def _finish_segment(self, seg: SummarySegment, note: str | None, rc: int, out: str) -> None:
        seg.note = note
        if self._cancelled and not (rc == 0 and out):
            seg.state = "missing"
            seg.text = None
        elif rc == 0 and out:
            seg.text = out
            seg.state = "cached"
            summary.save_summary(seg.session_id, seg.files, out)
        else:
            seg.text = out or tr("summary.failed", rc=rc)
            seg.state = "failed"
        self._scroll_to_bottom()
        self._touch_tree()

    def _done(self) -> None:
        self.generating = False
        self._refresh_buttons()
        self._touch_tree()

    def _touch_tree(self) -> None:
        try:
            self.app.query_one("#tree").refresh()
        except NoMatches:
            pass

    def _refresh_buttons(self) -> None:
        gen = self.query_one("#agent-gen", Button)
        gen.disabled = self.generating or not self.missing()
        gen.label = tr("summary.generating") if self.generating else tr("summary.generate")
        append = self.query_one("#agent-append", Button)
        append.disabled = not self.has_complete()
        # Textual drops focus when the focused widget becomes disabled
        # (mid-generation the Generate button does), leaving keys with no
        # receiver — restore focus to the first usable widget.
        focused = self.app.focused
        if focused is None or getattr(focused, "disabled", False):
            if not gen.disabled:
                gen.focus()
            elif not append.disabled:
                append.focus()
            else:
                self.focus()

    # ---------- scroll ----------

    def scroll_up(self, n: int = 1) -> None:
        self.scroll = max(0, self.scroll - n)
        self._touch_tree()

    def scroll_down(self, n: int = 1) -> None:
        self.scroll += n
        self._touch_tree()  # the render clamps to the real bottom (width-aware)

    def scroll_page(self, direction: int) -> None:
        self.scroll_up(self._viewport_rows()) if direction < 0 else self.scroll_down(self._viewport_rows())

    def _scroll_to_bottom(self) -> None:
        self.scroll = max(0, self.total_lines() - self._viewport_rows())

    def _viewport_rows(self) -> int:
        try:
            tree = self.app.query_one("#tree")
            return max(1, tree.size.height - BUTTON_ROWS)
        except NoMatches:
            return 10

    # ---------- tree-drawn content ----------

    def _build_lines(self) -> list[tuple[int, str, Style]]:
        """Every wrapped row with its absolute row number (before scrolling)."""
        from rich.cells import cell_len

        width = max(1, self.size.width - 2) if self.size.width else 60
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

        for seg in self.segments:
            wrap(f"## {seg.label}", Style(bold=True))
            if seg.state == "missing":
                wrap(tr("summary.placeholder"), Style(dim=True))
            elif seg.state == "generating":
                wrap(tr("summary.generating_n", i=self._gen_i, n=self._gen_n, label=seg.label),
                     Style(dim=True))
            elif seg.text:
                wrap(summary.display_text(seg.text), Style())
                if seg.note == "orphan":
                    wrap(tr("summary.orphan_note"), Style(dim=True))
            y += 1
        return lines

    def total_lines(self) -> int:
        return len(self._build_lines())

    def body_lines(self) -> list[tuple[int, str, Style]]:
        """Viewport-relative rows for the tree to paint: row 0 is the first
        visible line. The scroll is clamped to the real bottom here so scroll
        arithmetic never depends on render timing."""
        lines = self._build_lines()
        viewport = self._viewport_rows()
        self.scroll = min(self.scroll, max(0, len(lines) - viewport))
        return [(y - self.scroll, text, style) for (y, text, style) in lines[self.scroll:]]
