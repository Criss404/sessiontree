"""Textual TUI application."""
from __future__ import annotations

import re
import threading
import time
from pathlib import Path

from rich.cells import cell_len
from rich.text import Text
from textual.app import App, ComposeResult, SuspendNotSupported
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.screen import ModalScreen, Screen
from textual.widgets import Footer, Header, Input, Label, ListItem, ListView, Static, Tree
from textual.widgets.tree import TreeNode

from .adapters import base as adapter_base
from .adapters import get_adapter
from .adapters.base import SessionMeta, UserTurn, format_age
from .art import ArtField, load_art_image
from .config import SKIN_ORDER, load_config, skin_theme, tcss_path
from .effects import PetalField
from .i18n import LANGS, get_lang, lang_name, tr
from . import rename as rename_mod
from . import summary
from .search import PromptIndex, SearchHit, _snippet
from .state import State
from .tree import build_forest, filter_forest, label_for, visible_forest


class PetalTree(Tree):
    petal_field: PetalField | None = None
    art_field: ArtField | None = None
    art_ref_height: int | None = None  # clip mode: keep the pre-shrink grid, let the pane cover the rest

    async def _on_click(self, event) -> None:
        # Textual dispatches _on_click for every MRO class: prevent_default()
        # is what actually stops Tree's click-to-select. Click only highlights
        # (enter opens); arrow clicks still toggle.
        event.prevent_default()
        async with self.lock:
            meta = event.style.meta
            if "line" in meta:
                if meta.get("toggle", False):
                    node = self.get_node_at_line(meta["line"])
                    if node is not None:
                        self._toggle_node(node)
                else:
                    self.cursor_line = meta["line"]

    def render_line(self, y: int):
        # layer contract: base tree -> art -> petals; text is always on top
        strip = super().render_line(y)
        if self.art_field is not None:
            height = max(self.art_ref_height or 0, self.size.height)
            self.art_field.fit(self.size.width, height)
            strip = self.art_field.overlay(strip, y, self.rich_style)
        if self.petal_field is not None:
            strip = self.petal_field.overlay(strip, y, self.rich_style)
        return strip


def build_dialog_pane_class() -> type[ListView]:
    """Rebuilt per language so the footer labels follow the UI language."""

    class DialogPane(ListView):
        """Per-turn browser for the highlighted session's user prompts."""

        BINDINGS = [
            Binding("enter", "select_cursor", tr("key.enter")),
            Binding("n", "match_next", tr("key.match_next")),
            Binding("N", "match_prev", "", show=False),
            Binding("f", "fork", "", show=False),
        ]

        def action_fork(self) -> None:
            self.app.action_fork_session()

        def action_match_next(self) -> None:
            self.app.dialog_next_match(1)

        def action_match_prev(self) -> None:
            self.app.dialog_next_match(-1)

        def key_home(self) -> None:
            if self._nodes:
                self.index = 0

        def key_end(self) -> None:
            if self._nodes:
                self.index = len(self._nodes) - 1

        def key_pageup(self) -> None:
            if self._nodes and self.index is not None:
                self.index = max(0, self.index - 5)

        def key_pagedown(self) -> None:
            if self._nodes and self.index is not None:
                self.index = min(len(self._nodes) - 1, self.index + 5)

    return DialogPane


DialogPane = build_dialog_pane_class()


class ConfirmScreen(ModalScreen[bool]):
    """Soft-block confirmation for entering a possibly-live session."""

    BINDINGS = [Binding("y,enter", "confirm", "yes"), Binding("n,escape", "cancel", "no")]

    def __init__(self, message: str):
        super().__init__()
        self.message = message

    def compose(self) -> ComposeResult:
        yield Vertical(
            Label(self.message, id="confirm-msg"),
            Label(Text(tr("confirm.keys")), id="confirm-keys"),
            id="confirm-box",
        )

    def action_confirm(self) -> None:
        self.dismiss(True)

    def action_cancel(self) -> None:
        self.dismiss(False)


class HelpScreen(ModalScreen[None]):
    """Full key reference; the footer only shows the everyday keys."""

    BINDINGS = [Binding("escape,question_mark,q", "close", "close")]

    def compose(self) -> ComposeResult:
        yield Vertical(
            Label(tr("help.title")),
            Static(Text(tr("help.body")), id="help-body"),
            id="help-box",
        )

    def action_close(self) -> None:
        self.dismiss(None)


class RenameScreen(ModalScreen["tuple[str, str] | None"]):
    """Dismisses (mode, value): mode "alias" | "real". real_label=None hides the
    write-mode row entirely (alias-only prompts, e.g. fork naming); otherwise the
    real mode is offered when real_reason is None, or shown dimmed with the reason."""

    def __init__(self, current: str, real_label: str | None = None,
                 real_reason: str | None = None, title: str | None = None):
        super().__init__()
        self.current = current
        self.real_label = real_label
        self.real_reason = real_reason
        self.title_text = title or tr("rename.title")
        self.mode = "alias"  # always resets to alias (no memory, by decision)

    def compose(self) -> ComposeResult:
        inp = Input(value=self.current, placeholder=tr("rename.placeholder"))
        yield Vertical(
            Label(self.title_text),
            inp,
            Label("", id="rename-mode"),
            id="rename-box",
        )

    def on_mount(self) -> None:
        self._refresh_mode()

    def _refresh_mode(self) -> None:
        label = self.query_one("#rename-mode", Label)
        if self.real_label is None:
            label.update("")
            return
        if self.real_reason is not None:
            label.update(Text(
                f"{tr('rename.mode')}: {tr('rename.mode.alias')} — {self.real_label}: {self.real_reason}",
                style="dim",
            ))
            return
        chosen = tr("rename.mode.alias") if self.mode == "alias" else self.real_label
        text = Text(f"{tr('rename.mode')}: ◀ {chosen} ▶  ")
        text.append(tr("rename.mode.hint"), style="dim")
        if self.mode == "real":
            text.stylize("bold yellow", 0, len(f"{tr('rename.mode')}: ◀ {chosen} ▶"))
        label.update(text)

    def _toggle_mode(self) -> None:
        if self.real_label is not None and self.real_reason is None:
            self.mode = "real" if self.mode == "alias" else "alias"
            self._refresh_mode()

    def key_up(self) -> None:
        self._toggle_mode()

    def key_down(self) -> None:
        self._toggle_mode()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        value = event.value.strip()
        if self.mode == "real" and not value:
            return  # a real name cannot be empty
        self.dismiss((self.mode, value))

    def key_escape(self, event) -> None:
        event.stop()  # dismiss pops the screen synchronously; without stop the key falls through to app bindings
        self.dismiss(None)


class ProjectScreen(ModalScreen["tuple | None"]):
    """Tab-paged project picker: one harness per page to avoid a long scroll."""

    BINDINGS = [Binding("shift+tab", "prev_harness", "", show=False)]

    # scan results survive across picker instances within a session: keyed by a
    # (name, mtime, size) snapshot of the project's files, so re-opening p is
    # instant and an active project (files changing) falls back to a fresh scan
    _scan_meta: dict[str, tuple[tuple[tuple[str, float, int], ...], list]] = {}

    def __init__(self, groups: list, current: tuple | None):
        super().__init__()
        self.groups = groups  # list[(adapter, list[Path])]
        self.current = current  # (adapter, Path) | None
        self._scan_cache: dict = {}  # (harness, path) -> sessions, filled by a background pre-scan
        self.active = 0
        if current is not None:  # open on the current project's harness
            for i, (adapter, _) in enumerate(groups):
                if adapter is current[0]:
                    self.active = i
                    break

    @staticmethod
    def _project_snapshot(project_dir: Path):
        try:
            files = sorted(project_dir.glob("*.jsonl"))
        except OSError:
            return ()
        return tuple((f.name, f.stat().st_mtime, f.stat().st_size) for f in files)

    def _scan(self, adapter, path):
        """Sessions for a project, or None while the pre-scan is still running."""
        cached = self._scan_cache.get((adapter.name, str(path)))
        if cached is not None:
            return cached
        # a previous picker already scanned this project and nothing changed
        meta = self._scan_meta.get((adapter.name, str(path)))
        if meta is not None and meta[0] == self._project_snapshot(path):
            self._scan_cache[(adapter.name, str(path))] = meta[1]
            return meta[1]
        return None

    def _pre_scan(self) -> None:
        """Scan every project off the UI thread; first Tab per harness used to
        block for seconds on large stores (e.g. 1.4s for 9 Qoder projects)."""

        def worker() -> None:
            for adapter, projects in self.groups:
                for p in projects:
                    key = (adapter.name, str(p))
                    if self._scan(adapter, p) is not None:
                        continue
                    try:
                        sessions = adapter.scan_project(p)
                    except Exception:
                        sessions = []
                    self._scan_cache[key] = sessions
                    self._scan_meta[key] = (self._project_snapshot(p), sessions)
            self.app.call_from_thread(self._rebuild)

        threading.Thread(target=worker, daemon=True).start()

    def compose(self) -> ComposeResult:
        yield Vertical(Static(id="proj-head"), ListView(id="proj-list"), id="project-box")

    def on_mount(self) -> None:
        self._pre_scan()
        self._rebuild()

    def _rebuild(self, reset: bool = False) -> None:
        head = Text(tr("project.title"))
        if len(self.groups) > 1:
            head.append("\n" + tr("project.switch") + "\n", style="dim")
            for i, (adapter, projects) in enumerate(self.groups):
                head.append(f" {adapter.display_name} ({len(projects)}) ",
                            style="reverse bold" if i == self.active else "dim")
                if i < len(self.groups) - 1:
                    head.append(" ")
        self.query_one("#proj-head", Static).update(head)

        adapter, projects = self.groups[self.active]
        lv = self.query_one("#proj-list", ListView)
        prev_index = lv.index
        remove_await = lv.clear()
        items = []
        for p in projects:
            sessions = self._scan(adapter, p)
            name = adapter.project_display_name(p, sessions or [])
            is_cur = self.current is not None and adapter is self.current[0] and p == self.current[1]
            mark = "→ " if is_cur else "  "  # marks the project you're currently in
            count = "…" if sessions is None else f"{len(sessions)} sessions"
            items.append(ListItem(Label(Text(f"{mark}{name}  ({count})")), name=f"{adapter.name}\x1f{p}"))
        await_mount = lv.extend(items)
        lv.focus()
        # open on the FIRST item (the → mark still shows your current project),
        # unless the user already moved in this list (a background re-scan then
        # must not yank the highlight back). clear() removes and extend()
        # mounts asynchronously: setting the index while both are in flight
        # adds the highlight class to a node that is about to be removed —
        # wait for BOTH to land, and never clobber a highlight the user moved.
        first = 0 if items else None
        target = (first if reset else
                  prev_index if prev_index is not None and prev_index < len(items) else first)

        def _set_index(_=None) -> None:
            if lv.index is None or lv.index == prev_index:
                # null-then-set: a same-value reactive assignment never fires
                # watch_index, so the highlight class would not be re-applied
                # to freshly mounted items
                lv.index = None
                lv.index = target

        async def _apply_index() -> None:
            await remove_await
            await await_mount
            _set_index()

        self.run_worker(_apply_index())
        self.call_after_refresh(_set_index)

    def cycle_harness(self, direction: int) -> None:
        if len(self.groups) > 1:
            self.active = (self.active + direction) % len(self.groups)
            self._rebuild(reset=True)

    def action_prev_harness(self) -> None:
        self.cycle_harness(-1)

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        nm = event.item.name
        if not nm:
            return
        harness_name, path = nm.split("\x1f", 1)
        self.dismiss((get_adapter(harness_name), Path(path)))

    def key_escape(self, event) -> None:
        event.stop()
        self.dismiss(None)


# --- home screen: minimal welcome page (startup landing) ---

def truncate_middle(text: str, width: int) -> str:
    """Elide the middle of a string at cell width, keeping head and tail."""
    if cell_len(text) <= width:
        return text
    keep = width - 1  # room for the ellipsis
    head = keep * 3 // 4
    tail = keep - head
    return text[:head] + "…" + text[-tail:]


_LOGO_LINES = [
'███████╗███████╗███████╗███████╗██╗ ██████╗ ███╗   ██╗████████╗██████╗ ███████╗███████╗',
'██╔════╝██╔════╝██╔════╝██╔════╝██║██╔═══██╗████╗  ██║╚══██╔══╝██╔══██╗██╔════╝██╔════╝',
'███████╗█████╗  ███████╗███████╗██║██║   ██║██╔██╗ ██║   ██║   ██████╔╝█████╗  █████╗',
'╚════██║██╔══╝  ╚════██║╚════██║██║██║   ██║██║╚██╗██║   ██║   ██╔══██╗██╔══╝  ██╔══╝',
'███████║███████╗███████║███████║██║╚██████╔╝██║ ╚████║   ██║   ██║  ██║███████╗███████╗',
'╚══════╝╚══════╝╚══════╝╚══════╝╚═╝ ╚═════╝ ╚═╝  ╚═══╝   ╚═╝   ╚═╝  ╚═╝╚══════╝╚══════╝'
]


class HomeScreen(Screen["tuple | None"]):
    """Minimal startup welcome page: logo, recent projects, quick keys.

    Selecting a project dismisses with (adapter, path); the App then
    switches and reloads like the `p` picker.
    """

    BINDINGS = [
        Binding("up", "move(-1)", "", show=False),
        Binding("down", "move(1)", "", show=False),
        Binding("enter", "select", tr("key.enter")),
        Binding("g", "open_search", tr("key.search"), show=False),
        Binding("s", "open_settings", tr("key.settings"), show=False),
        Binding("question_mark", "help", tr("key.help"), show=False),
        Binding("q", "quit", "", show=False),
        Binding("escape", "quit", "", show=False),
    ]

    def __init__(self, groups: list, current: tuple | None):
        super().__init__()
        self.groups = groups  # list[(adapter, list[Path])]
        self.current = current  # (adapter, Path) | None
        self._scan_cache: dict = {}  # (harness, path) -> sessions
        self._projects: list[tuple] = []  # [(adapter, path, name, count, ts)] all, ts desc
        self._index = 0
        self._hsel = 0  # 0 = all harnesses, 1..n = groups[i-1]
        self._item_rows: list[int] = []
        self._scan_done = False

    def _visible_projects(self) -> list[tuple]:
        if self._hsel == 0:
            return self._projects[:5]
        adapter = self.groups[self._hsel - 1][0]
        return [r for r in self._projects if r[0] is adapter]

    # ---------- scanning (shares ProjectScreen's class-level snapshot cache) ----------

    def _scan(self, adapter, path):
        cached = self._scan_cache.get((adapter.name, str(path)))
        if cached is not None:
            return cached
        meta = ProjectScreen._scan_meta.get((adapter.name, str(path)))
        if meta is not None and meta[0] == ProjectScreen._project_snapshot(path):
            self._scan_cache[(adapter.name, str(path))] = meta[1]
            return meta[1]
        return None

    def _pre_scan(self) -> None:
        def worker() -> None:
            for adapter, projects in self.groups:
                for p in projects:
                    if self._scan(adapter, p) is not None:
                        continue
                    try:
                        sessions = adapter.scan_project(p)
                    except Exception:
                        sessions = []
                    self._scan_cache[(adapter.name, str(p))] = sessions
                    ProjectScreen._scan_meta[(adapter.name, str(p))] = (
                        ProjectScreen._project_snapshot(p), sessions)
            self._scan_done = True
            self.app.call_from_thread(self._finish_scan)

        threading.Thread(target=worker, daemon=True).start()

    def _finish_scan(self) -> None:
        recents = []
        for adapter, projects in self.groups:
            for p in projects:
                sessions = self._scan(adapter, p) or []
                ts = max((s.last_active for s in sessions), default=0.0)
                name = adapter.project_display_name(p, sessions)
                recents.append((adapter, p, name, len(sessions), ts))
        recents.sort(key=lambda t: t[4], reverse=True)
        self._projects = recents
        self._draw()

    # ---------- rendering ----------

    def compose(self) -> ComposeResult:
        with Vertical(id="home-box"):
            yield Static("", id="home-logo")
            yield Static("", id="home-sub")
            yield Static("", id="home-sel")
            yield Static("", id="home-head")
            yield _NoScrollWheel(Static("", id="home-body-text"), id="home-body")
            yield Static("", id="home-keys")

    def on_mount(self) -> None:
        if self.size.width >= 95:
            self.query_one("#home-logo", Static).update(self._logo_text())
        else:
            # narrow terminals: the 87-col ANSI shadow logo does not fit
            self.query_one("#home-logo", Static).update(
                Text("sessiontree", style="bold"))
        self._draw()
        self._pre_scan()

    def _logo_text(self) -> Text:
        """ANSI-shadow wordmark with a cyan brand gradient (distinct from Hermes gold)."""
        from textual.color import Color
        stops = [Color.parse(c) for c in ("#9BE8FF", "#00C8E8", "#007A94")]
        out = Text()
        for i, line in enumerate(_LOGO_LINES):
            if i:
                out.append("\n")
            out.append(Text(line, style=f"bold {stops[min(i // 2, 2)].hex}"))
        return out

    def _version(self) -> str:
        try:
            import tomllib
            root = Path(__file__).parent.parent / "pyproject.toml"
            return tomllib.loads(root.read_text())["project"]["version"]
        except Exception:
            pass
        try:
            from importlib import metadata
            return metadata.version("sessiontree")
        except Exception:
            return ""

    # brand palette: the home page keeps its own cyan identity, independent of skins
    _CYAN = "#00C8E8"
    _CYAN_LIGHT = "#9BE8FF"
    _CYAN_DARK = "#007A94"

    def _draw(self) -> None:
        self.query_one("#home-keys", Static).update(
            Text(tr("home.keys"), style="dim"))
        sub = Text(f"v{self._version()}", style=f"bold {self._CYAN}")
        sub.append("  ·  " + tr("home.sub"), style="dim")
        self.query_one("#home-sub", Static).update(sub)
        self.query_one("#home-sel", Static).update(
            self._render_selector() if self._projects else Text(""))
        head = Text("─" * 76, style="dim")
        head.append("\n")
        head.append(Text(tr("home.recent"), style=f"bold {self._CYAN}"))
        self.query_one("#home-head", Static).update(head)
        inner = self.query_one("#home-body-text", Static)
        text = Text()
        if not self._projects:
            text.append(Text(tr("home.loading"), style="dim"))
            inner.update(text)
            return
        projects = self._visible_projects()
        for i, (adapter, path, name, count, ts) in enumerate(projects):
            is_cur = self.current is not None and adapter is self.current[0] and path == self.current[1]
            line = Text()
            if is_cur:
                line.append("● ", style=self._CYAN)
            else:
                line.append("  ")
            line.append(self._pad_cell(truncate_middle(name, 30), 30))
            line.append(self._pad_cell(adapter.display_name, 18), style="dim")
            line.append(self._pad_cell(tr("status.sessions", n=count), 10), style=self._CYAN)
            line.append(format_age(ts), style="dim")
            line.append(" " * max(0, 76 - cell_len(str(line))))
            if i == self._index:
                line.stylize("reverse")
            text.append(line)
            text.append("\n")
        self._item_rows = list(range(len(projects)))
        inner.update(text)
        # content height is only re-laid out after update(); scroll then
        self.call_after_refresh(self._scroll_to_item)

    def _scroll_to_item(self) -> None:
        """Cursor walks the 8-line viewport; the list scrolls only once the
        cursor hits the bottom edge. A short animation keeps it smooth while
        staying responsive to fast key repeats (long animations restart on
        every keypress and the scroll falls behind the cursor)."""
        if not self._item_rows:
            return
        body = self.query_one("#home-body", _NoScrollWheel)
        body.scroll_to(y=max(0, self._index - 7), animate=True, duration=0.12)

    @staticmethod
    def _pad_cell(s: str, width: int) -> str:
        return s + " " * max(0, width - cell_len(s))

    def _render_selector(self) -> Text:
        labels = [tr("home.all")] + [a.display_name for a, _ in self.groups]
        sel = Text()
        for i, label in enumerate(labels):
            if i == self._hsel:
                sel.append(Text(f"▸ [{label}]", style=f"bold {self._CYAN}"))
            else:
                sel.append(Text(f"  [{label}]", style="dim"))
            sel.append("  ")
        return sel

    def cycle_harness(self, direction: int = 1) -> None:
        n = len(self.groups) + 1  # + "all"
        self._hsel = (self._hsel + direction) % n
        self._index = 0
        self._draw()
        # harness switch snaps back to the top instead of animating
        self.query_one("#home-body", _NoScrollWheel).scroll_to(y=0, animate=False)

    # ---------- actions ----------

    def action_move(self, direction: int) -> None:
        n = len(self._visible_projects())
        if n == 0:
            return
        self._index = (self._index + direction) % n
        self._draw()

    def action_select(self) -> None:
        projects = self._visible_projects()
        if not projects:
            return
        adapter, path = projects[self._index][0], projects[self._index][1]
        self.dismiss((adapter, path))

    def action_open_search(self) -> None:
        self.app.action_open_search()

    def action_open_settings(self) -> None:
        self.app.action_open_settings()

    def action_help(self) -> None:
        self.app.action_help()

    def action_quit(self) -> None:
        self.app.exit()


class _SearchInput(Input):
    """Input whose ↑/↓ move the result cursor (and preview), not the text caret."""

    def __init__(self, screen: "SearchScreen", **kw):
        super().__init__(**kw)
        self._scr = screen

    def key_up(self) -> None:
        self._scr._move_cursor(-1)

    def key_down(self) -> None:
        self._scr._move_cursor(1)


class _FocusableScroll(VerticalScroll):
    can_focus = True


class _NoScrollWheel(VerticalScroll):
    """Home-page project list: never focusable (Textual auto-focuses the first
    focusable widget on mount — if this list grabbed focus, ↑↓/Enter would
    scroll the list instead of moving the selection cursor), and the wheel is
    ignored so the view can never desync from the selection index."""

    can_focus = False

    def _on_mouse_scroll_down(self, event) -> None:
        event.stop()

    def _on_mouse_scroll_up(self, event) -> None:
        event.stop()


class SearchScreen(ModalScreen["SessionMeta | None"]):
    """Cross-session full-text search over user prompts (REQUIREMENTS §30)."""

    def __init__(self, index: PromptIndex, state: State, project_dir: Path | None = None):
        super().__init__()
        self.index = index
        self.state = state
        self.project_dir = project_dir
        self._hits: list[SearchHit] = []

    def compose(self) -> ComposeResult:
        yield Vertical(
            Label(tr("search.title")),
            _SearchInput(self, placeholder=tr("search.placeholder"), id="search-input"),
            Static("", id="search-status"),
            ListView(id="search-results"),
            _FocusableScroll(Static("", id="search-preview-body"), id="search-preview"),
            id="search-box",
        )

    def on_mount(self) -> None:
        self.query_one("#search-input", Input).focus()
        if self.index.built:
            self._refresh()
            return
        self.query_one("#search-status", Static).update(tr("search.indexing"))

        def worker() -> None:
            self.index.build(self.state, self.project_dir)
            self.call_from_thread(self._refresh)

        threading.Thread(target=worker, daemon=True).start()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "search-input":
            self._refresh()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "search-input" and self._hits:
            self.dismiss(self._hits[self._cursor()].session)

    def _cursor(self) -> int:
        lv = self.query_one("#search-results", ListView)
        return lv.index if lv.index is not None else 0

    def _move_cursor(self, delta: int) -> None:
        lv = self.query_one("#search-results", ListView)
        n = len(self._hits)
        if n == 0:
            return
        lv.index = max(0, min(n - 1, self._cursor() + delta))
        self._update_preview()

    def _update_preview(self) -> None:
        pv = self.query_one("#search-preview-body", Static)
        if not self._hits:
            pv.update("")
            return
        h = self._hits[self._cursor()]
        text = Text()
        text.append(f"{h.project_name} · {h.label}\n", style="dim")
        body = Text(h.text)
        q = self.query_one("#search-input", Input).value.strip()
        if q:
            body.highlight_words([q], style="reverse", case_sensitive=False)
        text.append(body)
        self.query_one("#search-preview-body", Static).update(text)
        self.query_one("#search-preview").scroll_home(animate=False)

    def _refresh(self) -> None:
        q = self.query_one("#search-input", Input).value
        lv = self.query_one("#search-results", ListView)
        status = self.query_one("#search-status", Static)
        lv.clear()
        self._hits = []
        if not q.strip():
            status.update("")
            return
        self._hits = self.index.search(q, self.state)
        if not self._hits:
            status.update(Text(tr("search.empty"), style="dim"))
            return
        for i, h in enumerate(self._hits):
            lv.append(ListItem(Static(self._render_hit(h, q.strip())), name=str(i)))
        if self._hits:
            lv.index = 0
        total = self.index.count(q, self.state)
        status.update(tr("search.more", n=total - len(self._hits)) if total > len(self._hits) else "")
        self._update_preview()

    def _render_hit(self, hit: SearchHit, q: str) -> Text:
        text = Text()
        head = hit.project_name + " · " + hit.label
        if hit.timestamp:
            head += " · " + format_age(hit.timestamp)
        text.append(head + "\n", style="dim")
        snip, _ = _snippet(hit.text, hit.start, len(q))
        body = Text(snip)
        if q:
            body.highlight_words([q], style="reverse", case_sensitive=False)
        text.append(body)
        return text

    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        self._update_preview()

    def _preview_focused(self) -> bool:
        return self.focused is self.query_one("#search-preview")

    def key_page_up(self, event) -> None:
        if self._preview_focused():
            self.query_one("#search-preview").scroll_page_up(animate=False)

    def key_page_down(self, event) -> None:
        if self._preview_focused():
            self.query_one("#search-preview").scroll_page_down(animate=False)

    def key_enter(self, event) -> None:
        if self._preview_focused() and self._hits:
            event.stop()  # without stop the Enter leaks to the tree and spawns its selection
            self.dismiss(self._hits[self._cursor()].session)

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.item.name is None:
            return
        idx = int(event.item.name)
        if 0 <= idx < len(self._hits):
            self.dismiss(self._hits[idx].session)

    def key_escape(self, event) -> None:
        event.stop()
        self.dismiss(None)


class SettingsScreen(ModalScreen[str | None]):
    """←/→ change values; skin/effects apply live, language applies via OK/Enter, Esc/Back closes."""

    def __init__(self):
        super().__init__()
        self.pending_lang = get_lang()

    def compose(self) -> ComposeResult:
        yield Vertical(
            Label(tr("settings.title")),
            ListView(
                ListItem(Label("", id="opt-skin"), name="skin"),
                ListItem(Label("", id="opt-lang"), name="lang"),
                ListItem(Label("", id="opt-effects"), name="effects"),
                ListItem(Label("", id="opt-art"), name="art"),
                ListItem(Label("", id="opt-palette"), name="palette"),
                ListItem(Label("", id="opt-summary"), name="summary"),
                ListItem(Label(Text(tr("settings.ok")), id="opt-ok"), name="ok"),
                ListItem(Label(Text(tr("settings.back")), id="opt-back"), name="back"),
                ListItem(Label(Text(tr("settings.help")), id="opt-help"), name="help"),
            ),
            id="settings-box",
        )

    def on_mount(self) -> None:
        self._refresh()

    def _refresh(self) -> None:
        self.query_one("#opt-skin", Label).update(f"{tr('settings.skin')}: ◀ {self.app.config.skin} ▶")
        mark = " *" if self.pending_lang != get_lang() else ""
        self.query_one("#opt-lang", Label).update(f"{tr('settings.lang')}: ◀ {lang_name(self.pending_lang)}{mark} ▶")
        mode = self.app.effects_mode()
        self.query_one("#opt-effects", Label).update(f"{tr('settings.effects')}: ◀ {tr('settings.effects.' + mode)} ▶")
        art_label = self.query_one("#opt-art", Label)
        if not self.app.art_configured():
            art_label.update(Text(f"{tr('settings.art')}: {tr('settings.art.none')}", style="dim"))
        else:
            state = tr("settings.art.on") if self.app.art_enabled() else tr("settings.art.off")
            art_label.update(f"{tr('settings.art')}: ◀ {state} ▶")
        pal = "on" if self.app.use_command_palette else "off"
        self.query_one("#opt-palette", Label).update(f"{tr('settings.palette')}: ◀ {tr('settings.palette.' + pal)} ▶")
        smode = "on" if self.app.summary_globally_on() else "off"
        self.query_one("#opt-summary", Label).update(f"{tr('settings.summary')}: ◀ {tr('settings.summary.' + smode)} ▶")

    def _row(self) -> str | None:
        item = self.query_one(ListView).highlighted_child
        return item.name if item else None

    def _step(self, direction: int) -> None:
        row = self._row()
        if row == "skin":
            self.app.cycle_skin(direction)
        elif row == "lang":
            self.pending_lang = LANGS[(LANGS.index(self.pending_lang) + direction) % len(LANGS)]
        elif row == "effects":
            self.app.cycle_effects(direction)
        elif row == "art":
            self.app.cycle_art(direction)
        elif row == "palette":
            self.app.cycle_palette(direction)
        elif row == "summary":
            self.app.cycle_summary(direction)
        self._refresh()

    def key_right(self) -> None:
        self._step(1)

    def key_left(self) -> None:
        self._step(-1)

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        name = event.item.name
        if name == "back":
            self.dismiss(None)
        elif name == "help":
            self.app.push_screen(HelpScreen())
        elif name in ("ok", "lang"):
            self.dismiss(self.pending_lang if self.pending_lang != get_lang() else None)
        elif name in ("skin", "effects", "art", "palette", "summary"):
            self._step(1)

    def key_escape(self, event) -> None:
        event.stop()
        self.dismiss(None)


_TEMPLATE_RE = re.compile(r"\{(label|marks|count|age)\}")


def _parse_template(fmt: str) -> list[tuple[str, str | None]]:
    """Split '{label}{marks} ({count}条)' into (literal, field) pairs."""
    parts: list[tuple[str, str | None]] = []
    pos = 0
    for m in _TEMPLATE_RE.finditer(fmt):
        parts.append((fmt[pos : m.start()], m.group(1)))
        pos = m.end()
    parts.append((fmt[pos:], None))
    return parts


def _truncate_path_cells(path: str, limit: int = 44) -> str:
    """Full path elided in the middle at cell width: the root side and the
    project name both stay, and the status line never wraps or gets clipped."""
    if cell_len(path) <= limit:
        return path
    head = 20  # cells on the root side
    tail = limit - head - 1  # cells on the name side; one for the ellipsis

    def take(seq: str, budget: int) -> tuple[list[str], int]:
        chars: list[str] = []
        used = 0
        for ch in seq:
            w = cell_len(ch)
            if used + w > budget:
                break
            chars.append(ch)
            used += w
        return chars, used

    hchars, _ = take(path, head)
    tchars, _ = take(reversed(path), tail)
    return "".join(hchars) + "…" + "".join(reversed(tchars))


# a failed generation is retried only after this cooldown, so quick cursor
# sweeps over a broken session don't pay for an infinite retry loop
_SUMMARY_RETRY_COOLDOWN = 60.0


class SessionTreeAppBase(App):
    TITLE = "sessiontree"
    CSS = """
    #tree-area { height: 1fr; }
    #tree-area > #tree { width: 1fr; height: 100%; }
    #preview { height: 9; border-top: solid $accent; padding: 0 1; overflow-y: auto; }
    #dialog { display: none; border-top: solid $accent; padding: 0 1; }
    #dialog ListItem { padding: 0 1; margin-bottom: 1; }
    #filter { dock: bottom; display: none; margin-bottom: 1; }
    #status { height: 1; padding: 0 1; background: $surface; color: $text-muted; }
    * { scrollbar-color: $accent; scrollbar-background: $surface; scrollbar-color-hover: $accent; scrollbar-color-active: $accent; }
    #confirm-box, #rename-box, #project-box, #settings-box, #help-box, #search-box {
        width: 70%; max-height: 80%; border: round $accent; background: $surface; padding: 1 2;
    }
    #help-box { width: auto; min-width: 60; }
    #proj-head { margin-bottom: 1; }
    #search-box { height: 88%; max-height: 88%; }
    #search-input { margin-bottom: 1; }
    #search-status { margin-bottom: 0; height: 1; }
    #search-results { height: 1fr; border: blank; }
    #search-results:focus { border: solid $accent; }
    #search-results ListItem { padding: 0 1; }
    #search-preview { height: 5; border-top: solid $accent; margin-top: 1; padding: 0 1; }
    #search-preview:focus { border: solid $accent; background: $boost; }
    #search-preview-body { width: 100%; }
    #home-box { align: center middle; width: 100%; height: 100%; }
    #home-logo { width: auto; margin-top: 1; }
    #home-sub { width: auto; margin-top: 1; }
    #home-sel { width: auto; margin-top: 3; }
    #home-head { width: 76; margin-top: 1; }
    #home-body { width: 76; height: 8; margin-top: 1; scrollbar-visibility: hidden; }
    #home-keys { width: auto; margin-top: 3; }
    ConfirmScreen, RenameScreen, ProjectScreen, SettingsScreen, HelpScreen, SearchScreen, HomeScreen { align: center middle; }
    Tree { padding: 0 1; }
    """

    def __init__(self, project_dir: Path | None, state: State, petal_rng=None, adapter=None, adapters=None,
                 open_home: bool = False):
        self.config = load_config(skin=state.skin())
        css_path = tcss_path()
        super().__init__(
            css_path=str(css_path) if css_path.is_file() else None,
            ansi_color=bool(self.config.ui("transparent")),
        )
        # the cyan skin's theme is custom (brand-aligned with the home page),
        # not one of Textual's built-ins, so register it before selecting
        from textual.theme import Theme
        self.register_theme(Theme(
            name="sessiontree-cyan",
            primary="#00C8E8",
            secondary="#007A94",
            accent="#00C8E8",
            foreground="#E6F7FB",
            background="#0D1B21",
            surface="#13262E",
            panel="#162B34",
            error="#E5534B",
            success="#3DDC97",
            warning="#E5C07B",
        ))
        self.adapter = adapter or get_adapter("qoder")
        self._adapters = adapters or [self.adapter]
        self._search_index = PromptIndex(self.adapter)
        self.use_command_palette = state.palette() == "on"
        adapter_base.ACTIVE_WINDOW_SECONDS = int(self.config.ui("active_window"))
        self.theme = skin_theme(self.config.skin)
        self.project_dir = project_dir
        self.state = state
        self.restart = False
        self.reopen_settings = False
        self.open_settings_on_mount = False
        self.open_home = open_home
        self.show_archived = False
        self.filter_text = ""
        self._sessions: list[SessionMeta] = []
        self._node_index: dict[str, TreeNode] = {}
        self._project_history: list[tuple] = []
        self._last_archived: str | None = None
        self._collapsed: set[str] = set()
        self._petal_rng = petal_rng
        self._petal_timer = None
        self._art_timer = None
        self._dialog_turns: list[UserTurn] = []
        self._dialog_query = ""
        self._filter_dialog_mode = False
        self._summary_timer = None
        self._summary_for: str | None = None
        self._summary_proc = None
        self._summary_failed: dict[str, float] = {}  # session -> failure ts; retried after cooldown

    def compose(self) -> ComposeResult:
        yield Header()
        with Vertical(id="tree-area"):
            yield PetalTree("sessions", id="tree")
        yield Static("", id="preview")
        yield DialogPane(id="dialog")
        yield Static("", id="status")
        yield Input(placeholder=tr("filter.placeholder"), id="filter")
        yield Footer()

    def on_mount(self) -> None:
        if self.config.error:
            self.notify(self.config.error, severity="warning", timeout=8, markup=False)
        if self.open_home:
            # push immediately (not via call_after_refresh): the first
            # rendered frame must be the home page, never the tree skeleton
            self._warm_search()
            self._open_home()
            if self.open_settings_on_mount:
                self.call_after_refresh(self.action_open_settings)
            return
        if self.project_dir is None:
            projects = self.adapter.list_projects()
            if projects:
                self.project_dir = projects[0]
        self.reload()
        self._setup_effects()
        self._setup_art()
        self._warm_search()
        if self.open_settings_on_mount:
            self.call_after_refresh(self.action_open_settings)

    def _open_home(self) -> None:
        """Startup landing page (prototype): pick a project, then the tree loads."""
        groups = [(a, [p for p in a.list_projects() if not adapter_base.is_scratch_project(p)])
                  for a in self._adapters]
        groups = [(a, ps) for a, ps in groups if ps]
        if not groups:
            return

        def done(sel: tuple | None) -> None:
            if sel is None:
                return
            adapter, path = sel
            if not (adapter is self.adapter and path == self.project_dir):
                if self.project_dir is not None:
                    self._project_history.append((self.adapter, self.project_dir))
                self.adapter = adapter
                self.project_dir = path
            # the tree is built here, not in on_mount, when the home page runs
            self.filter_text = ""
            self.reload()
            self._setup_effects()
            self._setup_art()

        self.push_screen(HomeScreen(groups, (self.adapter, self.project_dir)), done)


    def _warm_search(self) -> None:
        if self._search_index.built:
            return

        def worker() -> None:
            try:
                self._search_index.build(self.state, self.project_dir)
            except Exception:
                pass  # search is a nicety; indexing must never break the TUI

        threading.Thread(target=worker, daemon=True).start()

    # ---------- art ----------

    def art_configured(self) -> bool:
        return bool(str(self.config.art("image")).strip())

    def art_enabled(self) -> bool:
        return self.art_configured() and self.state.art() != "off"

    def _setup_art(self) -> None:
        tree = self.query_one("#tree", PetalTree)
        if self._art_timer is not None:
            self._art_timer.stop()
            self._art_timer = None
        if not self.art_enabled():
            if tree.art_field is not None:
                tree.art_field = None
                tree.refresh()
            return
        frames = load_art_image(str(self.config.art("image")), crop=str(self.config.art("crop")))
        if frames is None:
            tree.art_field = None
            self.notify(tr("notify.art_error", path=self.config.art("image")), severity="warning", timeout=8, markup=False)
            return
        tree.art_field = ArtField(
            frames,
            max_width=float(self.config.art("max_width")),
            dim=float(self.config.art("dim")),
            margin=int(self.config.art("margin")),
            anchor=str(self.config.art("anchor")),
            alpha_min=int(self.config.art("alpha_min")),
        )
        if tree.art_field.animated:
            fps = min(30.0, max(1.0, float(self.config.art("fps"))))
            self._art_timer = self.set_interval(1 / fps, self._tick_art)
        tree.refresh()

    def _tick_art(self) -> None:
        if len(self.screen_stack) > 1:  # paused while any modal is open
            return
        try:
            tree = self.query_one("#tree", PetalTree)
        except NoMatches:  # timer can outlive widgets during shutdown
            return
        if tree.art_field is not None and tree.art_field.grids:
            tree.art_field.advance()
            tree.refresh()

    def cycle_art(self, direction: int = 1) -> None:
        if not self.art_configured():
            return
        self.state.set_art("on" if self.state.art() == "off" else "off")
        self._setup_art()

    def cycle_palette(self, direction: int = 1) -> None:
        mode = "off" if self.state.palette() == "on" else "on"
        self.state.set_palette(mode)
        self.use_command_palette = mode == "on"
        self.notify(tr("notify.palette", state=tr("settings.palette." + mode)), markup=False)

    def cycle_summary(self, direction: int = 1) -> None:
        mode = "off" if self.summary_globally_on() else "on"
        self.state.set_summary(mode)
        self._refresh_preview_for_selection()
        self._update_status()
        self.notify(tr("notify.summary", state=tr("settings.summary." + mode)), markup=False)

    # ---------- dialog pane ----------

    def _dialog_open(self) -> bool:
        return self.query_one("#dialog", ListView).display

    def _dialog_focused(self) -> bool:
        return getattr(self.focused, "id", None) == "dialog"

    def action_toggle_dialog(self) -> None:
        if len(self.screen_stack) > 1:
            if isinstance(self.screen, ProjectScreen):
                self.screen.cycle_harness(1)  # priority Tab would otherwise be swallowed
            elif isinstance(self.screen, HomeScreen):
                self.screen.cycle_harness(1)
            return
        if isinstance(self.focused, Input):
            return
        if self._dialog_open():
            self._close_dialog()
        else:
            self._open_dialog()

    def _open_dialog(self) -> None:
        meta = self._selected()
        if meta is None:
            return
        tree = self.query_one("#tree", PetalTree)
        dialog = self.query_one("#dialog", ListView)
        if str(self.config.art("shrink")) == "clip":
            tree.art_ref_height = tree.size.height
        share = min(0.9, max(0.2, float(self.config.ui("dialog_height"))))
        dialog.styles.height = f"{int(share * 100)}%"
        self.query_one("#preview", Static).display = False
        dialog.display = True
        self._dialog_query = ""
        self._load_dialog(meta)
        dialog.focus()
        self.refresh_bindings()

    def _close_dialog(self) -> None:
        tree = self.query_one("#tree", PetalTree)
        dialog = self.query_one("#dialog", ListView)
        dialog.display = False
        self.query_one("#preview", Static).display = True
        tree.art_ref_height = None
        tree.focus()
        self.refresh_bindings()

    TREE_ONLY_ACTIONS = {"rename", "archive", "unarchive", "toggle_archived", "pick_project", "fork_session", "open_settings", "open_search"}

    def check_action(self, action: str, parameters) -> bool | None:
        if len(self.screen_stack) > 1:
            # modal screens own the keys: without this, Esc closing a modal also
            # fires clear_filter (popping project history), f could spawn, etc.
            if isinstance(self.screen, SearchScreen):
                return action in ("focus_next", "focus_previous", "app.focus_next", "app.focus_previous")
            return action == "toggle_dialog"  # ProjectScreen's Tab cycling rides this
        # context-aware footer: hide tree-only keys while the dialog pane is open
        if action in self.TREE_ONLY_ACTIONS and self._dialog_open():
            return False
        return True

    def _load_dialog(self, meta: SessionMeta) -> None:
        dialog = self.query_one("#dialog", ListView)
        self._dialog_turns = self.adapter.user_turns(meta)
        dialog.clear()
        if not self._dialog_turns:
            dialog.extend([ListItem(Static(Text(tr("dialog.empty"), style="dim")), disabled=True)])
            return
        dialog.extend([ListItem(Static(self._render_turn(t))) for t in self._dialog_turns])
        last = len(self._dialog_turns) - 1
        self.call_after_refresh(lambda: setattr(dialog, "index", last))  # start at the latest turn

    def _render_turn(self, turn: UserTurn) -> Text:
        age = format_age(turn.timestamp.timestamp()) if turn.timestamp else ""
        text = Text()
        text.append(f"#{turn.index}" + (f" · {age}" if age else "") + "\n", style="dim")
        body = Text(turn.text)
        if self._dialog_query:
            body.highlight_words([self._dialog_query], style="reverse", case_sensitive=False)
        text.append(body)
        return text

    def _refresh_dialog_items(self) -> None:
        dialog = self.query_one("#dialog", ListView)
        for item, turn in zip(dialog.children, self._dialog_turns):
            item.query_one(Static).update(self._render_turn(turn))

    def _dialog_matches(self) -> list[int]:
        q = self._dialog_query.lower()
        return [i for i, t in enumerate(self._dialog_turns) if q and q in t.text.lower()]

    def dialog_next_match(self, direction: int = 1) -> None:
        matches = self._dialog_matches()
        if not matches:
            return
        dialog = self.query_one("#dialog", ListView)
        cur = dialog.index if dialog.index is not None else -1
        if direction > 0:
            nxt = next((i for i in matches if i > cur), matches[0])
        else:
            nxt = next((i for i in reversed(matches) if i < cur), matches[-1])
        dialog.index = nxt

    def _apply_dialog_search(self, query: str) -> None:
        self._dialog_query = query.strip()
        self._refresh_dialog_items()
        matches = self._dialog_matches()
        if self._dialog_query and not matches:
            self.notify(tr("notify.dialog_no_match", q=self._dialog_query), markup=False)
            return
        if matches:
            self.query_one("#dialog", ListView).index = matches[0]

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.list_view.id == "dialog":
            self._spawn(fork=False)

    # ---------- effects ----------

    EFFECT_MODES = ("auto", "on", "off")

    def _setup_effects(self) -> None:
        tree = self.query_one("#tree", PetalTree)
        if self._petal_timer is not None:
            self._petal_timer.stop()
            self._petal_timer = None
        if not self.config.effects_enabled(override=self.state.effects()):
            if tree.petal_field is not None:
                tree.petal_field = None
                tree.refresh()
            return
        chars = self.config.effect("chars")
        chars = list(chars) if isinstance(chars, str) else [str(c) for c in chars]
        fps = min(30.0, max(1.0, float(self.config.effect("fps"))))
        tree.petal_field = PetalField(
            chars=chars,
            color=str(self.config.effect("color")),
            density=float(self.config.effect("density")),
            fps=fps,
            fall_speed=float(self.config.effect("fall_speed")),
            drift=float(self.config.effect("drift")),
            rng=self._petal_rng,
        )
        self._petal_timer = self.set_interval(1 / fps, self._tick_petals)
        if tree.size.width > 0 and tree.size.height > 0:
            # Seed immediately so toggling in settings shows petals behind the modal.
            tree.petal_field.resize(tree.size.width, tree.size.height)
            tree.petal_field.tick()
            tree.refresh()

    def effects_mode(self) -> str:
        mode = self.state.effects() or str(self.config.effect("enabled")).lower()
        return mode if mode in self.EFFECT_MODES else "auto"

    def cycle_effects(self, direction: int = 1) -> None:
        modes = self.EFFECT_MODES
        nxt = modes[(modes.index(self.effects_mode()) + direction) % len(modes)]
        self.state.set_effects(nxt)
        self._setup_effects()

    def _tick_petals(self) -> None:
        if len(self.screen_stack) > 1:  # paused while any modal is open
            return
        try:
            tree = self.query_one("#tree", PetalTree)
        except NoMatches:  # timer can outlive widgets during shutdown
            return
        field = tree.petal_field
        if field is None or tree.size.width <= 0 or tree.size.height <= 0:
            return
        field.resize(tree.size.width, tree.size.height)
        field.tick()
        tree.refresh()

    # ---------- data ----------

    def reload(self) -> None:
        tree = self.query_one("#tree", Tree)
        prev = self._selected()
        prev_id = prev.session_id if prev else None
        for sid, node in self._node_index.items():
            if node.children:
                if node.is_expanded:
                    self._collapsed.discard(sid)
                else:
                    self._collapsed.add(sid)
        self._node_index = {}
        tree.clear()
        tree.show_root = False
        tree.auto_expand = False
        if self.project_dir is None:
            self.sub_title = tr("no_project", name=self.adapter.display_name)
            self._update_status()
            return
        self._sessions = self.adapter.scan_project(self.project_dir)
        name = self.adapter.project_display_name(self.project_dir, self._sessions)
        skin_tag = f" · {self.config.skin}" if self.config.skin != "default" else ""
        filter_tag = f"  {tr('filter.tag')}:{self.filter_text}" if self.filter_text else ""
        self.sub_title = f"{name} [{self.adapter.display_name}]{skin_tag}{filter_tag}"
        roots = build_forest(self._sessions, self.state)
        roots = visible_forest(roots, self.state, self.show_archived)
        if self.filter_text:
            roots = filter_forest(roots, self.state, self.filter_text)
        for meta in roots:
            self._add_node(tree.root, meta)
        tree.root.expand_all()
        for sid in self._collapsed:
            node = self._node_index.get(sid)
            if node is not None and node.children:
                node.collapse()
        if prev_id and prev_id in self._node_index:
            target = self._node_index[prev_id]
            self.call_after_refresh(lambda: tree.move_cursor(target))
        elif tree.root.children:
            # a fresh load leaves Tree._cursor_node None, so _selected() would
            # return None on first use. Only fill the gap if nothing moved the
            # cursor meanwhile (a deferred move would clobber an immediate
            # user/test cursor placement after mount).
            self.call_after_refresh(
                lambda: tree.move_cursor(tree.root.children[0]) if tree.cursor_node is None else None)
        if not self._dialog_open():
            tree.focus()
        self._update_status()

    def _update_status(self) -> None:
        """Bottom status line: harness · project · session counts · filter state."""
        status = self.query_one("#status", Static)
        if self.project_dir is None:
            status.update("")
            return
        archived = sum(1 for s in self._sessions if self.state.archived(s.session_id))
        parts = [
            f"{self.adapter.display_name} · {self.adapter.project_display_name(self.project_dir, self._sessions)}",
            tr("status.sessions", n=len(self._sessions)),
        ]
        if archived:
            parts.append(tr("status.archived", n=archived))
        if self.filter_text:
            parts.append(tr("status.filter", f=self.filter_text))
        if self.show_archived:
            parts.append(tr("status.archived_view"))
        parts.append(tr("status.summary", s=tr("settings.summary.on" if self.summary_globally_on() else "settings.summary.off")))
        parts.append(_truncate_path_cells(str(self.project_dir)))
        parts.append(tr("status.project", n=len(self._project_history) + 1))
        status.update(" · ".join(parts))

    def _node_label(self, meta: SessionMeta) -> Text:
        cfg = self.config
        archived = self.state.archived(meta.session_id)
        marks = Text()
        if meta.is_active:
            marks.append(" " + cfg.icon("active"), style=cfg.color("active"))
        if meta.orphan:
            marks.append(" " + cfg.icon("orphan"), style=cfg.color("orphan"))
        label = Text(label_for(meta, self.state, int(cfg.ui("label_max"))))
        if archived:
            label.stylize(cfg.color("archived"))
            marks.append(" " + tr("tag.archived"), style=cfg.color("archived"))
        fields = {
            "label": label,
            "marks": marks,
            "count": Text(str(meta.message_count), style=cfg.color("meta")),
            "age": Text(format_age(meta.last_active), style=cfg.color("meta")),
        }
        text = Text()
        if archived:
            text.append(cfg.icon("archived") + " ", style=f"bold {cfg.color('archived')}")
        after_label = False
        for literal, field_name in _parse_template(cfg.node_format()):
            if literal:
                text.append(literal, style=cfg.color("meta") if after_label else None)
            if field_name in fields:
                text.append(fields[field_name])
                if field_name == "label":
                    after_label = True
        return text

    def _add_node(self, parent: TreeNode, meta: SessionMeta) -> None:
        node = parent.add(self._node_label(meta), data=meta)
        self._node_index[meta.session_id] = node
        for child in meta.children:
            self._add_node(node, child)

    def _selected(self) -> SessionMeta | None:
        node = self.query_one("#tree", Tree).cursor_node
        return node.data if node and node.data else None

    # ---------- preview ----------

    def on_tree_node_highlighted(self, event: Tree.NodeHighlighted) -> None:
        meta = event.node.data
        if not isinstance(meta, SessionMeta):
            self.query_one("#preview", Static).update("")
            return
        if self._summary_timer is not None:
            self._summary_timer.stop()
            self._summary_timer = None
        if not self._summary_allowed(meta):
            # toggled off (per-session or global) or empty session: no
            # generation, no placeholder — just a clear hint of why
            if not self.summary_globally_on():
                self._render_preview_off(meta, tr("summary.off_global"))
            elif not self.state.summary_on(meta.session_id):
                self._render_preview_off(meta, tr("summary.off_node"))
            else:
                self._render_preview(meta, None)
            return
        cached = self._cached_summary(meta)
        if cached is not None:
            self._render_preview(meta, cached)
            return
        # one-line summary missing: show the placeholder and lazily generate
        # after a short debounce (rapid cursor movement cancels the timer)
        failed_ts = self._summary_failed.get(meta.session_id)
        if failed_ts is not None and time.time() - failed_ts < _SUMMARY_RETRY_COOLDOWN:
            self._render_preview(meta, "")  # "生成失败" hint; no auto-retry inside the cooldown
            return
        self._render_preview(meta, "")
        self._summary_timer = self.set_timer(0.4, lambda: self._start_summary(meta))

    def summary_globally_on(self) -> bool:
        state = self.state.summary()
        if state == "off":
            return False
        if state == "on":
            return True
        return bool(self.config.agent("enabled"))

    def _summary_allowed(self, meta: SessionMeta) -> bool:
        """Generation gate: global on AND this session enabled (x) AND has content."""
        if not self.summary_globally_on():
            return False
        if not self.state.summary_on(meta.session_id):
            return False
        if meta.message_count == 0:
            return False
        return True

    def _refresh_preview_for_selection(self) -> None:
        meta = self._selected()
        if isinstance(meta, SessionMeta):
            self._render_preview_current(meta)
            # x just enabled this session: kick the same debounced generation
            # the highlight path uses, without waiting for a cursor move
            if self._summary_allowed(meta) and self._cached_summary(meta) is None:
                if self._summary_timer is not None:
                    self._summary_timer.stop()
                    self._summary_timer = None
                self._summary_timer = self.set_timer(0.4, lambda: self._start_summary(meta))

    def _render_preview_current(self, meta: SessionMeta) -> None:
        if self._summary_allowed(meta):
            cached = self._cached_summary(meta)
            if cached is not None:
                self._render_preview(meta, cached)
            else:
                self._render_preview(meta, "")
        elif not self.summary_globally_on():
            self._render_preview_off(meta, tr("summary.off_global"))
        elif not self.state.summary_on(meta.session_id):
            self._render_preview_off(meta, tr("summary.off_node"))
        else:
            self._render_preview(meta, None)

    def _render_preview_off(self, meta: SessionMeta, hint: str) -> None:
        preview = self.query_one("#preview", Static)
        n = int(self.config.ui("preview_lines"))
        lines = self.adapter.preview_user_texts(meta, head=n, tail=n)
        text = Text()
        text.append(meta.session_id + "\n", style="dim")
        text.append("✎ " + hint + "\n", style="dim")
        text.append("\n")
        if lines:
            for t in lines:
                text.append("user ", style="bold cyan")
                text.append(t + "\n")
        else:
            text.append(tr("no_user_msgs"), style="dim")
        preview.update(text)

    def _cached_summary(self, meta: SessionMeta) -> str | None:
        p = getattr(meta, "path", None)
        if p is None or not Path(p).is_file():
            return None
        return summary.load_summary(meta.session_id, [Path(p)])

    def _render_preview(self, meta: SessionMeta, one_line: str | None) -> None:
        # one_line: None = no summary info at all; "" = generating
        preview = self.query_one("#preview", Static)
        n = int(self.config.ui("preview_lines"))
        lines = self.adapter.preview_user_texts(meta, head=n, tail=n)
        text = Text()
        text.append(meta.session_id + "\n", style="dim")
        failed = meta.session_id in self._summary_failed
        if one_line is not None:
            if one_line:
                text.append("✎ ", style="bold cyan")
                text.append(summary.display_text(one_line).splitlines()[0][:60], style="bold cyan")
            elif failed:
                text.append("✎ " + tr("summary.failed") + "\n", style="dim")
            else:
                text.append("✎ " + tr("summary.generating") + "\n", style="dim")
        text.append("\n")
        if lines:
            for t in lines:
                text.append("user ", style="bold cyan")
                text.append(t + "\n")
        else:
            text.append(tr("no_user_msgs"), style="dim")
        preview.update(text)

    def _start_summary(self, meta: SessionMeta) -> None:
        import os as _os

        if _os.environ.get("SESSIONTREE_SUMMARIES", "1") != "1":
            return  # test/headless injection point: disable lazy generation
        self._summary_timer = None
        p = getattr(meta, "path", None)
        if p is None or not Path(p).is_file():
            return
        if self._selected() is None or self._selected().session_id != meta.session_id:
            return  # the cursor moved away during the debounce
        if self._summary_for != meta.session_id:
            # one generation at a time: kill any in-flight call for another node
            self._cancel_summary_proc()
        self._summary_for = meta.session_id
        self._summary_failed.pop(meta.session_id, None)
        by_id = {s.session_id: s for s in self._sessions}
        template = str(self.config.agent("prompt_template")) or tr("agent.template")
        timeout = int(self.config.agent("timeout"))
        threading.Thread(target=self._summary_worker,
                         args=(meta, by_id, template, timeout), daemon=True).start()

    def _summary_worker(self, meta: SessionMeta, by_id: dict, template: str, timeout: int) -> None:
        from .adapters.base import scratch_dir

        turns = summary.own_turns(self.adapter, meta, by_id)
        if not turns:
            # a freshly forked session may have zero own turns (the file is
            # all copied mainline): skip the call instead of paying for a
            # "no content" answer
            self.call_from_thread(self._finish_summary, meta, -1, "")
            return
        prompt = summary.build_prompt(template, turns)
        scratch = scratch_dir()
        rc, out = self.adapter.ask(prompt, scratch, timeout=timeout,
                                  on_start=lambda proc: setattr(self, "_summary_proc", proc))
        self.call_from_thread(self._finish_summary, meta, rc, out)

    def _finish_summary(self, meta: SessionMeta, rc: int, out: str) -> None:
        self._summary_proc = None
        if rc == -1:
            # empty conversation: nothing to summarize, no cache, no failure
            self._summary_for = None
            if self._selected() is not None and self._selected().session_id == meta.session_id:
                self._render_preview(meta, None)
            return
        if rc < 0:
            # killed by _cancel_summary_proc while the user moved on: that's a
            # cancellation, not a failure — stay silent, the new highlight owns
            # the preview; retry will happen naturally when re-highlighted
            self._summary_for = None
            return
        if rc == 0 and out:
            p = getattr(meta, "path", None)
            if p is not None and Path(p).is_file():
                summary.save_summary(meta.session_id, [Path(p)], out)
            self._summary_failed.pop(meta.session_id, None)
        else:
            self._summary_failed[meta.session_id] = time.time()
        if self._selected() is not None and self._selected().session_id == meta.session_id:
            cached = self._cached_summary(meta)
            self._render_preview(meta, cached if cached is not None else "")
        self._summary_for = None

    def _cancel_summary_proc(self) -> None:
        proc = self._summary_proc
        self._summary_proc = None
        if proc is not None and proc.poll() is None:
            try:
                import os
                import signal

                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except (ProcessLookupError, OSError):
                pass

    # ---------- actions ----------

    def on_tree_node_selected(self, event: Tree.NodeSelected) -> None:
        if isinstance(event.node.data, SessionMeta):
            self._spawn(fork=False)

    def action_enter_session(self) -> None:
        self._spawn(fork=False)

    def action_fork_session(self) -> None:
        if not self.adapter.supports_fork:
            if self.adapter.fork_hint:
                msg = tr("notify.no_fork_hint", name=self.adapter.display_name, hint=self.adapter.fork_hint)
            else:
                msg = tr("notify.no_fork", name=self.adapter.display_name)
            self.notify(msg, severity="warning", markup=False)
            return
        self._spawn(fork=True)

    def _spawn(self, fork: bool) -> None:
        meta = self._selected()
        if meta is None:
            return
        if fork:
            # soft-name the branch BEFORE entering it (empty/Esc = fork unnamed)
            def named(result: tuple[str, str] | None) -> None:
                name = result[1].strip() if result else ""
                self._do_spawn(meta, True, pending_name=name or None)

            self.push_screen(RenameScreen("", title=tr("fork.name.title")), named)
            return
        if meta.is_active:
            self.push_screen(ConfirmScreen(tr("confirm.active")), lambda ok: self._do_spawn(meta, fork) if ok else None)
        else:
            self._do_spawn(meta, fork)

    def _do_spawn(self, meta: SessionMeta, fork: bool, pending_name: str | None = None) -> None:
        before_ids: set[str] | None = None
        if fork and self.project_dir is not None:
            before_ids = {s.session_id for s in self.adapter.scan_project(self.project_dir)}
        for timer in (self._petal_timer, self._art_timer):
            if timer is not None:
                timer.pause()
        try:
            with self.suspend():
                self.adapter.run_session(meta, fork=fork)
        except SuspendNotSupported:
            self.adapter.run_session(meta, fork=fork)
        for timer in (self._petal_timer, self._art_timer):
            if timer is not None:
                timer.resume()
        child = self._record_fork_lineage(meta, before_ids) if before_ids is not None else None
        if child is not None and pending_name:
            self.state.set_alias(child.session_id, pending_name)
        if self._dialog_open():
            # back from the session: stale turns + reload's tree.focus() would desync the pane
            self._close_dialog()
        self.reload()

    def _record_fork_lineage(self, parent: SessionMeta, before_ids: set[str]) -> SessionMeta | None:
        """Sidecar edge for harnesses whose --fork stores no native lineage:
        exactly one new session after the spawn is the fork child; anything
        else (zero or several) is ambiguous, so record nothing. Returns the
        child (for the pending fork name) when unambiguous."""
        new = [s for s in self.adapter.scan_project(self.project_dir) if s.session_id not in before_ids]
        if len(new) != 1:
            return None
        if new[0].forked_from_session is None:
            self.state.set_lineage(new[0].session_id, parent.session_id)
        return new[0]

    def action_rename(self) -> None:
        if self._dialog_focused():
            return
        meta = self._selected()
        if meta is None:
            return
        current = self.state.alias(meta.session_id) or ""
        real_label = tr("rename.mode.real", name=self.adapter.display_name)

        def done(result: tuple[str, str] | None) -> None:
            if result is None:
                return
            mode, value = result
            if mode == "alias":
                self.state.set_alias(meta.session_id, value or None)
                self.reload()
            else:
                self._confirm_real_rename(meta, value)

        self.push_screen(RenameScreen(current, real_label, self._real_rename_reason(meta)), done)

    def _real_rename_reason(self, meta: SessionMeta) -> str | None:
        """None = real rename available; otherwise the reason to show, dimmed."""
        adapter = self.adapter
        if not adapter.supports_rename:
            return tr("rename.mode.unsupported", name=adapter.display_name)
        if meta.is_active:
            return tr("rename.mode.active")
        if adapter.rename_command(meta, "") is None:  # driver route
            if adapter.require_cwd and adapter.spawn_cwd(meta) is None:
                return tr("rename.mode.no_cwd")
            if not rename_mod.tmux_available():
                return tr("rename.mode.no_tmux")
        return None

    def _confirm_real_rename(self, meta: SessionMeta, value: str) -> None:
        msg = tr("rename.real.confirm", name=self.adapter.display_name, value=value)

        def go(ok: bool) -> None:
            if ok:
                self._run_real_rename(meta, value)

        self.push_screen(ConfirmScreen(msg), go)

    def _run_real_rename(self, meta: SessionMeta, value: str) -> None:
        adapter = self.adapter
        self.notify(tr("notify.rename_busy"), markup=False)

        def work() -> None:
            result = rename_mod.rename_session(adapter, meta, value)
            self.call_from_thread(self._finish_real_rename, adapter, meta, value, result)

        self.run_worker(work, thread=True)

    def _finish_real_rename(self, adapter, meta: SessionMeta, value: str, result: str) -> None:
        if result == "ok":
            self.state.set_alias(meta.session_id, None)  # the alias would mask the new real name
            self.reload()
            self.notify(tr("notify.rename_ok", value=value), markup=False)
        else:
            self.notify(tr(f"rename.err.{result}", name=adapter.display_name),
                        severity="error", timeout=8, markup=False)

    def action_archive(self) -> None:
        if self._dialog_focused():
            return
        meta = self._selected()
        if meta is None:
            return
        if self.state.archived(meta.session_id):
            self.notify(tr("notify.already_archived"))
            return
        self.state.toggle_archived(meta.session_id)
        self._last_archived = meta.session_id
        self.notify(tr("notify.archived", label=label_for(meta, self.state)), markup=False)
        self.reload()

    def action_unarchive(self) -> None:
        if self._dialog_focused():
            return
        meta = self._selected()
        if meta is not None and self.state.archived(meta.session_id):
            self.state.toggle_archived(meta.session_id)
            self.notify(tr("notify.unarchived", label=label_for(meta, self.state)), markup=False)
        elif self._last_archived and self.state.archived(self._last_archived):
            self.state.toggle_archived(self._last_archived)
            self._last_archived = None
            self.notify(tr("notify.undo_archive"))
        else:
            self.notify(tr("notify.not_archived"))
            return
        self.reload()

    def action_toggle_archived(self) -> None:
        if self._dialog_focused():
            return
        self.show_archived = not self.show_archived
        self.notify(tr("notify.show_archived") if self.show_archived else tr("notify.hide_archived"))
        self.reload()

    def action_start_filter(self) -> None:
        filt = self.query_one("#filter", Input)
        self._filter_dialog_mode = self._dialog_focused()
        filt.placeholder = tr("dialog.search.placeholder") if self._filter_dialog_mode else tr("filter.placeholder")
        filt.display = True
        filt.focus()

    def action_clear_filter(self) -> None:
        if self._dialog_focused():
            if self._dialog_query:
                self._apply_dialog_search("")
            else:
                self._close_dialog()  # Esc mirrors Tab: back to the tree
            return
        filt = self.query_one("#filter", Input)
        if self.filter_text or filt.display:
            self.filter_text = ""
            filt.value = ""
            filt.display = False
            self.reload()
        elif self._project_history:
            self.adapter, self.project_dir = self._project_history.pop()
            self.reload()
            self.notify(tr("notify.back_project", name=self.sub_title), markup=False)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "filter":
            event.input.display = False
            if self._filter_dialog_mode:
                self._filter_dialog_mode = False
                event.input.value = ""
                self.query_one("#dialog", ListView).focus()
                self._apply_dialog_search(event.value)
            else:
                self.filter_text = event.value.strip()
                self.reload()

    def action_pick_project(self) -> None:
        if self._dialog_focused():
            return
        # agent-panel scratch projects stay hidden from the picker (§34.1 Q4)
        groups = [(a, [p for p in a.list_projects() if not adapter_base.is_scratch_project(p)])
                  for a in self._adapters]
        groups = [(a, ps) for a, ps in groups if ps]
        if not groups:
            return

        def done(sel: tuple | None) -> None:
            if sel is None:
                return
            adapter, path = sel
            if adapter is self.adapter and path == self.project_dir:
                return
            if self.project_dir is not None:
                self._project_history.append((self.adapter, self.project_dir))
            self.adapter = adapter
            self.project_dir = path
            self.filter_text = ""
            self.reload()

        self.push_screen(ProjectScreen(groups, (self.adapter, self.project_dir)), done)

    def action_open_search(self) -> None:
        if self._dialog_focused():
            return

        def chosen(meta: SessionMeta | None) -> None:
            if meta is None:
                return
            if meta.is_active:
                self.push_screen(ConfirmScreen(tr("confirm.active")),
                                 lambda ok: self._do_spawn(meta, False) if ok else None)
            else:
                self._do_spawn(meta, False)

        self.push_screen(SearchScreen(self._search_index, self.state, self.project_dir), chosen)

    def action_expand_node(self) -> None:
        if self._dialog_focused():
            return
        node = self.query_one("#tree", Tree).cursor_node
        if node is not None and node.children and not node.is_expanded:
            node.expand()

    def action_collapse_node(self) -> None:
        if self._dialog_focused():
            return
        tree = self.query_one("#tree", Tree)
        node = tree.cursor_node
        if node is not None and node is not tree.root and node.is_expanded and node.children:
            node.collapse()

    def action_reload_config(self) -> None:
        self.config = load_config(skin=self.state.skin())
        adapter_base.ACTIVE_WINDOW_SECONDS = int(self.config.ui("active_window"))
        if tcss_path().is_file():
            try:
                self.css_path = [tcss_path()]
                self.refresh_css()
            except Exception as exc:
                self.notify(tr("notify.tcss_error", err=exc), severity="error", timeout=8, markup=False)
        self.reload()
        self._setup_effects()
        self._setup_art()
        if self.config.error:
            self.notify(self.config.error, severity="warning", timeout=8, markup=False)
        else:
            self.notify(tr("notify.config_reloaded"))

    # ---------- settings ----------

    def action_open_settings(self) -> None:
        def done(new_lang: str | None) -> None:
            if new_lang:
                self.state.set_lang(new_lang)
                self.restart = True
                self.reopen_settings = True
                self.notify(tr("notify.lang_restart"))
                self.exit()

        self.push_screen(SettingsScreen(), done)

    def action_toggle_node_summary(self) -> None:
        """x: toggle the SELECTED session's own summary switch (default off)."""
        meta = self._selected()
        if meta is None:
            return
        on = not self.state.summary_on(meta.session_id)
        self.state.set_summary_on(meta.session_id, on)
        self._refresh_preview_for_selection()
        if on and not self.summary_globally_on():
            self.notify(tr("notify.summary_node", state=tr("settings.summary.on"))
                        + " · " + tr("summary.off_global"), markup=False)
        elif not self.summary_globally_on():
            self.notify(tr("notify.summary_node", state=tr("settings.summary.off"))
                        + " · " + tr("summary.off_global"), markup=False)
        else:
            self.notify(tr("notify.summary_node", state=tr("settings.summary." + ("on" if on else "off"))),
                        markup=False)

    def action_help(self) -> None:
        self.push_screen(HelpScreen())

    def cycle_skin(self, direction: int = 1) -> None:
        current = self.config.skin
        idx = SKIN_ORDER.index(current) if current in SKIN_ORDER else 0
        nxt = SKIN_ORDER[(idx + direction) % len(SKIN_ORDER)]
        self.state.set_skin(nxt)
        self.config = load_config(skin=nxt)
        adapter_base.ACTIVE_WINDOW_SECONDS = int(self.config.ui("active_window"))
        self.theme = skin_theme(nxt)
        self.reload()
        self._setup_effects()
        self._setup_art()
        self.notify(tr("notify.skin", name=nxt))


def build_app_class() -> type[SessionTreeAppBase]:
    """Bindings descriptions are fixed at class creation; rebuild per language."""
    global DialogPane
    DialogPane = build_dialog_pane_class()

    class SessionTreeApp(SessionTreeAppBase):
        BINDINGS = [
            Binding("tab", "toggle_dialog", tr("key.dialog"), priority=True),
            Binding("f", "fork_session", tr("key.fork")),
            Binding("r", "rename", tr("key.rename")),
            Binding("h", "archive", tr("key.archive"), show=False),
            Binding("u", "unarchive", tr("key.unarchive"), show=False),
            Binding("v", "toggle_archived", tr("key.view_archived"), show=False),
            Binding("slash", "start_filter", tr("key.filter")),
            Binding("p", "pick_project", tr("key.project")),
            Binding("s", "open_settings", tr("key.settings")),
            Binding("g", "open_search", tr("key.search"), show=False),
            Binding("x", "toggle_node_summary", tr("key.node_summary"), show=True),
            Binding("question_mark", "help", tr("key.help")),
            Binding("escape", "clear_filter", "", show=False),
            Binding("right", "expand_node", "", show=False),
            Binding("left", "collapse_node", "", show=False),
            Binding("ctrl+r", "reload_config", "", show=False),
            Binding("q", "quit", tr("key.quit")),
        ]

    return SessionTreeApp


SessionTreeApp = build_app_class()
