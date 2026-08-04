"""Append targets for the summary panel: the user picks an existing file with
a DirectoryTree browser (REQUIREMENTS §34.4 Q8; no auto-creation).

Appending never happens automatically: the picker opens on every append, and
appends carry an explicit "AI draft, needs review" marker.
"""
from __future__ import annotations

from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import DirectoryTree, Label, ListItem, ListView, Static

from .i18n import tr


class SaveTargetScreen(ModalScreen["str | None"]):
    """Quick append target: recent targets first (per project), browse last."""

    def __init__(self, project_key: str):
        super().__init__()
        self.project_key = project_key

    def compose(self) -> ComposeResult:
        items = [ListItem(Label(f"↳ {Path(p).name}  ({Path(p).parent})"), name=str(p))
                 for p in self.app.state.agent_targets(self.project_key)]
        items.append(ListItem(Label(tr("save_target.browse")), name="browse"))
        yield Vertical(
            Label(tr("save_target.title")),
            ListView(*items, id="st-list"),
            id="fp-box",
        )

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.item.name:
            self.dismiss(event.item.name)

    def key_escape(self, event) -> None:
        event.stop()
        self.dismiss(None)


class _DocTree(DirectoryTree):
    """DirectoryTree showing only folders and document files (.md/.txt),
    documents first — the picker is for append targets, not a file manager."""

    DOC_EXTS = (".md", ".markdown", ".txt")

    def _directory_content(self, location, worker):
        try:
            entries = list(location.iterdir())
        except OSError:
            return
        dirs, docs = [], []
        for entry in entries:
            if worker.is_cancelled:
                break
            if entry.is_dir():
                dirs.append(entry)
            elif entry.suffix.lower() in self.DOC_EXTS:
                docs.append(entry)
        key = lambda p: p.name.lower()
        for e in sorted(docs, key=key) + sorted(dirs, key=key):
            yield e


class FilePickerScreen(ModalScreen["Path | None"]):
    """Document browser for append targets: Enter on a file picks it, u goes
    up, Esc cancels. Opens inside docs/ when the project has one."""

    BINDINGS = [Binding("u", "parent_dir", "up", show=False)]

    def __init__(self, root: Path):
        super().__init__()
        docs = root / "docs"
        self.root = docs if docs.is_dir() else root

    def compose(self) -> ComposeResult:
        yield Vertical(
            Static("", id="fp-head"),
            _DocTree(self.root, id="fp-tree"),
            id="fp-box",
        )

    def on_mount(self) -> None:
        self._refresh_head()
        self.query_one("#fp-tree", _DocTree).focus()

    def _refresh_head(self) -> None:
        tree = self.query_one("#fp-tree", _DocTree)
        self.query_one("#fp-head", Static).update(f"{tr('agent.pick_title')}: {tree.path}")

    def action_parent_dir(self) -> None:
        tree = self.query_one("#fp-tree", _DocTree)
        parent = tree.path.parent
        if parent != tree.path:
            tree.path = parent
            self._refresh_head()

    def on_directory_tree_file_selected(self, event: _DocTree.FileSelected) -> None:
        event.stop()
        self.dismiss(Path(event.path))

    def key_escape(self, event) -> None:
        event.stop()
        self.dismiss(None)


def append_block(label: str, harness: str, answer: str) -> str:
    from datetime import datetime

    head = tr("agent.append_block", ts=datetime.now().strftime("%Y-%m-%d %H:%M"),
              label=label, harness=harness)
    return f"\n\n{head}\n{answer}\n"
