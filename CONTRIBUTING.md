# Contributing

[English](CONTRIBUTING.md) | [中文](CONTRIBUTING.zh-CN.md)

Thanks for wanting to help. sessiontree is a small, dependency-light project — the TUI is Textual, everything else is the Python standard library.

## Dev setup

```bash
git clone https://github.com/Criss404/sessiontree
cd sessiontree
python3 -m venv .venv
.venv/bin/pip install -e .
```

Requires Python 3.11+.

## Running the tests

The suites are plain assert-scripts (no pytest dependency), run from the repo root:

```bash
.venv/bin/python tests/test_config.py      # config loading/merging/fallback, skins, CLI flags
.venv/bin/python tests/test_e2e.py         # 19 groups of end-to-end key-press scenarios (Textual pilot)
.venv/bin/python contrib/branch-charter/test_branch_charter.py   # 8 groups, self-contained
```

Lint with `pyflakes`:

```bash
.venv/bin/pyflakes sessiontree/ tests/ contrib/
```

Notes on the test environment:

- `test_config.py` redirects `SESSIONTREE_DATA_DIR` to a temp dir for the config checks, but a few TUI assertions resolve a **real local Qoder project** (`~/.qoder/projects/...`), so the full script only passes on a machine that has Qoder session data. The pure-config assertions pass anywhere.
- `test_e2e.py` mostly builds synthetic harness stores in temp dirs; the group you add should do the same so it runs on any machine.
- A change that adds a new e2e group is only complete when the whole file is green — the groups share helper state.

## Code layout

- `sessiontree/app.py` — the TUI (tree screen, dialogs, bindings)
- `sessiontree/cli.py` — command-line entry point
- `sessiontree/config.py` — `config.toml` loading, defaults, skins, generated templates
- `sessiontree/state.py` — aliases, archive flags, remembered settings
- `sessiontree/tree.py` — lineage building and node labeling
- `sessiontree/rename.py` — tmux-driven real-name rename
- `sessiontree/effects.py`, `sessiontree/art.py` — petals and character art
- `sessiontree/i18n.py` — zh/en strings; keep both languages in sync when adding UI text
- `sessiontree/adapters/` — one module per harness; `base.py` defines `HarnessAdapter`, `jsonl_family.py` is shared by the JSONL stores (Claude Code, pi, Qoder, CodeBuddy)

## Adding a harness adapter

1. Start from `sessiontree/adapters/base.py`. If the store is JSONL in the Claude Code/Qoder shape, subclass `JsonlFamilyAdapter` and override the record hooks (`_role_of` / `_uid_of` / `_text_of` / `_ts_of`); otherwise write the parsing yourself (see `pi.py` for a bespoke example, `opencode.py` for SQLite).
2. Get the lineage right: `forkedFrom` (or the store's native parent field) decides the tree; if the harness records no lineage, register `supports_fork=False` semantics and let the sidecar take over.
3. Implement `resolve_project`, `slug_for_cwd`, `binary`, and the spawn path (`--resume` / `--fork` flags). If the harness has a rename command, wire `rename` into the real-name path in `app.py` + `rename.py`.
4. Register in `sessiontree/adapters/__init__.py` (`ADAPTERS`).
5. Add a synthetic-store test group to `tests/test_e2e.py` covering scan, tree build, spawn, and (if supported) rename.
6. Run all three suites plus pyflakes, and test in a real project with real sessions of that harness.

## Conventions

- Standard library everywhere except `textual` and `pillow` — a new runtime dependency needs a good reason
- No WHAT comments; only non-obvious WHY comments
- Bad external data must never crash the app: adapters tolerate malformed records, config falls back to defaults with a warning
- One logical change per commit, commit messages in the style of the history (short summary, optional version tag)
- Tests must pass and pyflakes must be clean before a PR is ready

## License

By contributing you agree that your contributions are licensed under the project's [MIT license](LICENSE).
