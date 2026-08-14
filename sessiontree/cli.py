"""Command line entry point."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .adapters import ADAPTERS, available_adapters, get_adapter
from .adapters.base import HarnessAdapter, format_age
from .i18n import tr
from .state import State
from .tree import build_forest, label_for, visible_forest


def print_tree(adapter: HarnessAdapter, project_dir: Path, state: State, show_archived: bool) -> None:
    sessions = adapter.scan_project(project_dir)
    roots = visible_forest(build_forest(sessions, state), state, show_archived)
    name = adapter.project_display_name(project_dir, sessions)
    print(f"{name} [{project_dir.name}] — {len(sessions)} sessions")

    def render(nodes, prefix=""):
        for i, n in enumerate(nodes):
            last = i == len(nodes) - 1
            branch = "└─ " if last else "├─ "
            marks = ""
            if n.is_active:
                marks += " ●"
            if n.orphan:
                marks += " " + tr("print.orphan")
            if state.archived(n.session_id):
                marks += " " + tr("tag.archived")
            line = tr("fmt.node").format(
                label=label_for(n, state), marks=marks,
                count=n.message_count, age=format_age(n.last_active),
            )
            print(f"{prefix}{branch}{line}  {n.session_id[:8]}")
            render(n.children, prefix + ("   " if last else "│  "))

    render(roots)


def choose_start(adapters: list[HarnessAdapter], args_project: str | None) -> tuple[HarnessAdapter, Path | None]:
    """Pick the (adapter, project) to open: the current directory's project on
    whichever harness was most recently active."""
    from .adapters.base import is_scratch_project

    best: tuple[float, HarnessAdapter, Path] | None = None
    for adapter in adapters:
        pd = adapter.resolve_project(None)
        if pd is None or is_scratch_project(pd):
            continue
        last = max((s.last_active for s in adapter.scan_project(pd)), default=0.0)
        if best is None or last > best[0]:
            best = (last, adapter, pd)
    primary = best[1] if best else adapters[0]
    if args_project:
        return primary, primary.resolve_project(args_project)
    if best:
        return best[1], best[2]
    return adapters[0], None


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    # Qoder/Claude Code project slugs start with '-' (/home/x -> -home-x); argparse
    # would read them as flags, so bind dash-leading values to --project explicitly.
    fixed: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--project" and i + 1 < len(argv) and argv[i + 1].startswith("-"):
            fixed.append(f"--project={argv[i + 1]}")
            i += 2
        else:
            fixed.append(argv[i])
            i += 1
    ap = argparse.ArgumentParser(prog="sessiontree", description="Fork lineage tree for CLI agent sessions")
    ap.add_argument("harness", nargs="?", default=None, choices=list(ADAPTERS),
                    help="limit to one harness; omit to auto-detect installed harnesses")
    ap.add_argument("--project", help="project slug within the selected harness (default: current directory)")
    ap.add_argument("--print", dest="print_only", action="store_true", help="print text tree and exit")
    ap.add_argument("--all", dest="show_archived", action="store_true", help="include archived sessions")
    ap.add_argument("--init-config", action="store_true", help="generate commented config.toml + theme.tcss templates")
    args = ap.parse_args(fixed)

    if args.init_config:
        from .config import init_config_files

        for msg in init_config_files():
            print(msg)
        return 0

    state = State()
    from .config import load_config
    from .i18n import set_lang

    set_lang(state.lang())
    if args.harness:  # explicit positional: single harness, ignores the whitelist
        adapters = [get_adapter(args.harness)]
    else:
        adapters = available_adapters(load_config(skin=state.skin()).harness_enabled())
        if not adapters:
            adapters = [get_adapter("qoder")]
    adapter, project_dir = choose_start(adapters, args.project)

    if args.project and project_dir is None:
        print(tr("cli.project_not_found", slug=args.project), file=sys.stderr)
        for d in adapter.list_projects():
            print(f"  {d.name}", file=sys.stderr)
        return 1

    if args.print_only:
        if project_dir is None:
            print(tr("cli.no_project"), file=sys.stderr)
            for d in adapter.list_projects():
                print(f"  {d.name}", file=sys.stderr)
            return 1
        print_tree(adapter, project_dir, state, args.show_archived)
        return 0

    from .app import build_app_class

    reopen = False
    while True:
        app = build_app_class()(project_dir=project_dir, state=state, adapter=adapter, adapters=adapters,
                                open_home=True)
        app.open_settings_on_mount = reopen
        app.run()
        if getattr(app, "restart", False):
            set_lang(state.lang())
            adapter = app.adapter
            project_dir = app.project_dir
            reopen = getattr(app, "reopen_settings", False)
            continue
        break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
