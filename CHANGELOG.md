# Changelog

All notable changes to sessiontree. Versions follow `pyproject.toml`; the `contrib/` toolkit is versioned independently.

## [3.6.2] — 2026-08-15

- **Hermes works on older schemas** — the adapter's `scan_project` queried a `display_name` column that older Hermes builds (e.g. a Termux install) do not have; the error was swallowed and users saw an empty tree with no hint. The column is now probed via `PRAGMA table_info` — new schemas behave exactly as before (display names still map), old schemas degrade gracefully — and a scan failure prints a visible `warning: hermes adapter scan failed: …` to stderr instead of hiding behind an empty tree.

## [3.6.1] — 2026-08-15

- **Home page is the very first frame** — the tree skeleton used to render for a split second before the home page covered it (tree building was deferred but the push itself waited a frame). The home screen is now pushed during mount, so the first rendered frame is the landing page; the tree is built only after a project is picked.
- **New `cyan` skin** — a brand-aligned skin (custom `sessiontree-cyan` theme: deep teal background, cyan `#00c8e8` accent) that matches the home page's color identity; pick it in the settings menu (after `sailor`).

## [3.6.0] — 2026-08-15

- **Home screen on startup** — launching `sessiontree` now opens a landing page first: an ANSI-shadow wordmark in the brand cyan (three-stop gradient), the version and tagline, a harness selector (`Tab` cycles all/individual harnesses) and the recent projects across harnesses (project, harness, session count, last activity) in a fixed-height list — switching harness never changes the layout, and the cursor walks the list with smooth scroll-on-edge for long lists. The `p` picker, `g` search and every other key keep working from the tree.
- **DeepSeek Harness (dsh) support** — a new adapter reads DeepSeek's official agent harness (`~/.dsh`): zstd-compressed JSONL sessions (multi-frame streaming decode), workspaces from `workspace.json`, native `parentSession` lineage so forks restore directly into the tree, `session/title` headings, subagent filtering and crash-tolerant parsing (orphaned turns). The picker shows `[DeepSeek]` in canonical order after Qoder. Spawn (`dsh --profile tui --resume`) is wired generically and awaits the CLI form stabilizing; `SESSIONTREE_DEEPSEEK_HOME` / `SESSIONTREE_DEEPSEEK_BIN` override paths. New `zstandard` dependency.

## [3.5.0] — 2026-08-11

- **First public release on GitHub** — the version jumps from 3.4.0 to mark the public milestone; no functional changes since 3.4.0. CI (tests on Linux/macOS × Python 3.11-3.13 plus a wheel build & smoke) runs on every push.

## [3.4.0] — 2026-08-07

- **Summaries are opt-in per session** — the two-level switches now match the intended workflow: the settings-menu global switch defaults **on** (a master switch, so `x` always has meaning) and **every session defaults off** — nothing generates while you browse, ever. Press `x` on a session to enable its one-line summary (generation starts right away, cached afterwards); the preview shows a clear "summary off (x enables)" hint for disabled sessions. This is why fast browsing no longer fights generation: moving across sessions triggers nothing unless you explicitly enabled them. State field `no_summary` is replaced by `summary_on` (old entries are cleaned up on write).
- **Summary output is cleaned before display** — opencode's output leads with ANSI escapes and a `> build · …` progress line, and claude's `-p` emits a `Warning: no stdin data received` line; the first line was picked raw, so the summary looked empty ("✎" with nothing after it). The display pass now strips ANSI escapes and skips progress/warning lines; qoder's plain output is unaffected.
- **Project picker highlight is reliable** — the list used to open on the current project (so the highlight appeared "from the second item" when yours was second) and a background re-scan could wipe the highlight entirely (single-item pages like pi/mimocode showed nothing, though Enter still worked). The picker now opens on the first item (the `→` mark still flags your current project), and the highlight survives re-scans — the index is re-applied only after the list's remove/mount settle, and a same-value assignment is forced through by null-then-set so the highlight class actually lands on the freshly mounted items. Your moved cursor is never yanked back.

## [3.3.1] — 2026-08-06

- **Browsing and project switching are fast again** — moving the cursor over a large session re-parsed the whole file on every highlight (185 ms on a 22 MB file), and opening the project picker re-scanned every project (~1.2 s) each time. The preview scan now pre-filters by line string and only parses candidate records, cached per file by (mtime, size) — 0.004 ms on cache hit, ~40 ms cold on the biggest files; the picker's pre-scan results are cached by a file snapshot, so re-opening `p` shows session counts instantly and an active project (files changing) falls back to a fresh scan. No visible behavior change.
- **Summary generation survives fast browsing** — with the cursor no longer sluggish, sweeping across sessions cancelled in-flight generations, and every cancellation was recorded as a failure (a killed CLI returns a negative code), so sessions came back blank or stuck in a fail/retry loop. Cancellations are now silent (re-highlighting regenerates naturally), a failed session shows the failure hint instead of blank space, and retries are rate-limited to once per 60 s per session.

## [3.3.0] — 2026-08-06

- **Status line shows the full project path and a switch counter** — after several `p` switches the line only showed the last directory name, so it was impossible to tell where you were. The status line now appends the current project's full absolute path (elided in the middle at cell width when too long, keeping the root side and the project name) and a counter (`项目 N` / `project #N`): the N-th project opened in this session. Switching with `p` increments it; the `Esc` back-step (when no filter is active) decrements it.

## [3.2.0] — 2026-08-06

- **Two-layer summary toggle** — press `x` on a selected session to switch its own summary off (preview shows a clear hint, no call is made); the settings menu gained a global "Session summaries" row (state > config) and `[agent] enabled` defaults to false — nothing generates until you switch summaries on (settings menu or the footer `x` key). The status line now shows the toggle state, and empty sessions (fresh forks with only copied mainline) are skipped instead of paying for a "no content" answer.
- **Status line visibility fix** — the status line's `height: 1` + `border-top` collapsed its text out of the render (the box-sizing trap); the border was removed so harness · project · counts · summaries:on/off is actually visible in real terminals.
## [3.1.0] — 2026-08-04

- **One-line session summaries in the preview pane** — the summary panel (buttons, append flow, persistent target) is gone; instead, as you move the cursor the preview shows a one-sentence summary of what the session ultimately did, lazily generated by the selected harness's own CLI from the injected conversation (copied fork prefix cut, per-session cache with mtime invalidation, 0.4s debounce, one generation at a time, failure hint). The `a`/`g`/`s`/`t` keys, the append-to-file flow and the file picker were removed.
## [3.0.0] — 2026-08-04

- **Summary panel replaces the Q&A panel** — pressing `a` now opens a read-only summary view: each node of the mainline chain plus the selected branch gets its own summary, generated by the selected harness's own CLI from the *injected* session content (non-interactive mode never reads files, sidestepping the permission wall that blocked v2.10's questions). Fork files carry a verbatim copy of the parent transcript, so the copied prefix is cut by record-identity intersection with the parent file — an unrelated branch can never pollute the mainline segments. Summaries are cached per node and invalidated by file mtime changes; `[Generate]` builds missing segments one by one (Esc cancels; completed segments stay cached) and `[Append]` appends the whole view — marked *AI draft, needs review* — to any existing file picked with the built-in browser, with a duplicate-block guard. The interactive Q&A, drafts, recent targets and `Ctrl+S` are gone.

## [2.10.0] — 2026-08-02
