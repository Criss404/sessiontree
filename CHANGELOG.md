# Changelog

All notable changes to sessiontree. Versions follow `pyproject.toml`; the `contrib/` toolkit is versioned independently.

## [2.10.0] — 2026-08-02

- **Agent analysis panel** — select a session or branch and press `a`: a right-hand conversational panel powered by the selected harness's own CLI answers questions about the branch (what it did, key decisions, open items). Multi-turn history is stitched into each prompt; questions run in a scratch workspace so the generated sessions never pollute your tree; Esc cancels. `Ctrl+S` saves the last answer as a draft or appends it — marked *AI draft, needs review* — to any file you pick with a built-in browser; recent targets are remembered per project. File-backed harnesses (Qoder, Claude Code, CodeBuddy, pi, Codex) are supported; SQLite-backed stores (OpenCode, Mimocode, Hermes) show a hint instead. New `[agent]` config section (prompt template, timeout, drafts dir) and `[ui] agent_width`.

## [2.9.0] — 2026-08-02

- **Codex adapter** — new harness: OpenAI Codex CLI, read from its rollout JSONL under `~/.codex/sessions` (user prompts come from `event_msg` records; `codex resume` / `codex fork` subcommands; projects grouped by the cwd recorded in each session header). Codex stores no native parent link, so forks rely on the sidecar lineage layer. Supported harnesses are now Claude Code, Codex, OpenCode, pi, Qoder, Mimocode, Hermes, and CodeBuddy.
- **Canonical harness order** — the registry, the `p` picker, CLI choices, the config template, and every doc now list harnesses in market-share-first order (Claude Code, Codex, OpenCode, pi, Qoder first five) instead of Qoder-first.
- **Faster project picker** — opening `p` no longer freezes while projects are scanned: the scans now run in a background thread, with counts appearing as they're ready (previously the first visit to a large harness page blocked the UI for over a second).
- **`s` and `/` always visible** — the settings and filter keys join the footer (Tab / f / r / / / p / s / ? / q); the rest stay in the `?` help dialog.
- **Status line** — a context line under the tree (harness · project · session count · archived count · active filter), refreshing on every reload, archive, or filter change.
- **Rounded dialog borders & themed scrollbars** — modals now use rounded borders (╭╮╰╯), and scrollbars follow the active skin's accent color instead of the framework default.

## [2.8.1] — 2026-08-01

- **Search dialog navigation** — `Tab` now cycles input → results → preview inside the `g` dialog; the preview pane scrolls long prompts (↑/↓, PgUp/PgDn when focused), every focus step is framed with a visible selection box, and `Enter` resumes the highlighted hit from the preview (the Enter no longer leaks to the tree underneath).
- **Search scoped to the current workspace** — `g` now searches the current project's sessions only (it previously covered every project of the harness); a cross-project search remains a possible future option.

## [2.8.0] — 2026-08-01

- **Cross-session full-text search** — press `g` to search every user prompt across all sessions of the current harness (all projects). Type-as-you-search results (case-insensitive substring, same matching rule as the turn browser) are listed newest first, each row showing project, session label, age, and a highlighted snippet; Enter jumps straight into the session (live-session guard applies). An in-memory index is built lazily with mtime-based incremental rescans and warmed up at startup, so the first search is instant; the index covers user prompts only, matching the turn-browser scope. Results cap at 200 with an "N more hits" hint.
- **Command palette gated** — the framework `Ctrl+P` command palette is off by default; enable it in the settings menu (`s` → Command palette), where the choice is remembered.

## [2.7.0] — 2026-07-31

UX batch:

- **`?` help dialog** — full key reference in a popup (close with `?` / `Esc` / `q`); the footer now shows only the everyday keys (Tab / f / r / p / ? / q), the rest moved into the dialog
- **Esc closes the turn browser** — with an active filter it clears the search term first, with none it collapses the pane (mirrors Tab)
- **Project picker spacing** — rows get breathing room
- **Pre-fork naming** — pressing `f` asks for a branch name up front (optional alias; Enter / Esc skips) before spawning; the name is attached to the exact new session after you leave the branch, and dropped silently if no unique new session appears
- contrib: **branch-charter v0.1** hook toolkit for branch discipline (see `contrib/branch-charter/README.md`)

## [2.6.0] — 2026-07-31

- **Real-name rename** — the rename dialog gains an optional "write the real name" mode on supported harnesses: Qoder, Claude Code, and pi via a hidden tmux-driven `-n` resume (tmux required; option greyed out with a reason otherwise), Hermes via its native `sessions rename`. The harness writes the name itself — storage is never hand-edited; success is verified against harness storage before your alias is cleared; on timeout or failure nothing changes

## [2.5.0] — 2026-07-30/31

- **pi adapter** (bespoke JSONL store, native fork lineage via `header.parentSession`, spawn via `--session` / `--fork`)
- Review fixes: bad-data guards across adapters, pi lineage fallback, session dedup, config numeric type-error fallback (bad values revert per-key instead of crashing), `--project` errors out on unknown slugs, CLI messages i18n'd

## [2.4.0] — 2026-07-30

- **CodeBuddy adapter** (Qoder / Claude-Code-family JSONL, read-only); forks made inside sessiontree get sidecar lineage, external forks lay flat

## [2.3.0] — 2026-07-30

- **Hermes adapter** (SQLite `state.db`, read-only); native in-session `/branch` lineage; `f` shows a hint instead of spawning because Hermes has no external fork flag

## [2.2.0] — 2026-07-30

- **Sidecar fork lineage** — for lineage-less harnesses (OpenCode family, whose `--fork` copies history but stores no parent link), sessiontree records the lineage itself for forks it spawns and nests them in the tree

## [2.1.0] — 2026-07-30

- **Mimocode adapter** (OpenCode-family SQLite)

## [2.0.0] — 2026-07-30

- **Adapter layer + Claude Code support** — unified multi-harness entry point
- **OpenCode adapter** (SQLite, read-only)
- **Tab-paged project picker** — one harness per page instead of one long list
- Project scan caching while the picker is open

## [1.x] — 2026-07-27/28

Initial releases (up to 1.7.1), Qoder-only:

- **1.2.1** — fork lineage tree TUI for CLI agent sessions
- Arrow-key expand/collapse without cursor jumps; language switch applies immediately
- Manual collapse state preserved across tree reloads; cursor-reset and archived-node prominence fixes
- Settings polish: Enter-to-apply language, skin themes for sub-windows, dual archived marks
- **1.3–1.5** — visual skin system: falling-petal background effects, character art (quadrant-block rendering), sakura / penguin / sailor skins, sailor ships with bundled example art
- **1.7 / 1.7.1** — turn browser: Tab expands the bottom pane to browse your prompts; filtering and pane-state fixes
