"""Save targets for the agent panel: drafts dir, or append to a file the user
picks with a DirectoryTree browser (REQUIREMENTS §34.1 Q8).

Saving never happens automatically: the user picks the target every time, and
appends carry an explicit "AI draft, needs review" marker. Recent targets are
remembered per project in state.json.
"""
from __future__ import annotations

from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import DirectoryTree, Label, ListItem, ListView, Static

from .i18n import tr


class FilePickerScreen(ModalScreen["Path | None"]):
    """DirectoryTree file browser: Enter on a file picks it, u goes up, Esc cancels."""

    BINDINGS = [Binding("u", "parent_dir", "up", show=False)]

    def __init__(self, root: Path):
        super().__init__()
        self.root = root

    def compose(self) -> ComposeResult:
        yield Vertical(
            Static("", id="fp-head"),
            DirectoryTree(self.root, id="fp-tree"),
            id="fp-box",
        )

    def on_mount(self) -> None:
        self._refresh_head()
        self.query_one("#fp-tree", DirectoryTree).focus()

    def _refresh_head(self) -> None:
        tree = self.query_one("#fp-tree", DirectoryTree)
        self.query_one("#fp-head", Static).update(f"{tr('agent.pick_title')}: {tree.path}")

    def action_parent_dir(self) -> None:
        tree = self.query_one("#fp-tree", DirectoryTree)
        parent = tree.path.parent
        if parent != tree.path:
            tree.path = parent
            self._refresh_head()

    def on_directory_tree_file_selected(self, event: DirectoryTree.FileSelected) -> None:
        event.stop()
        self.dismiss(Path(event.path))

    def key_escape(self, event) -> None:
        event.stop()
        self.dismiss(None)


class SaveTargetScreen(ModalScreen["str | Path | None"]):
    """Choose where the agent's last answer goes: drafts dir, a picked file, or
    one of the project's recently used targets."""

    def __init__(self, project_key: str):
        super().__init__()
        self.project_key = project_key

    def compose(self) -> ComposeResult:
        items = [ListItem(Label(tr("agent.save_draft")), name="draft"),
                 ListItem(Label(tr("agent.save_browse")), name="browse")]
        for p in self.app.state.agent_targets(self.project_key):
            items.append(ListItem(Label(f"↳ {Path(p).name}  ({Path(p).parent})"), name=str(Path(p))))
        yield Vertical(
            Label(tr("agent.save_title")),
            ListView(*items, id="save-list"),
            id="fp-box",
        )

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.item.name:
            self.dismiss(event.item.name)

    def key_escape(self, event) -> None:
        event.stop()
        self.dismiss(None)


def append_block(label: str, harness: str, answer: str) -> str:
    from datetime import datetime

    head = tr("agent.append_block", ts=datetime.now().strftime("%Y-%m-%d %H:%M"),
              label=label, harness=harness)
    return f"\n\n{head}\n{answer}\n"
