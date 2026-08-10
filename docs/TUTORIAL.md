# Getting started with sessiontree

CLI agent harnesses store forked conversations as flat session lists — `/resume` shows an undifferentiated picker. sessiontree rebuilds the fork lineage from native session data and gives you a navigable tree.

## Install

```bash
pip install git+https://github.com/Criss404/sessiontree
```

Requires Python 3.11+. See [README](../README.md#install) for the development install, and the [configuration reference](CONFIGURATION.md) once you want to tweak anything.

## First run

```bash
cd your-project
sessiontree
```

Installed harnesses are auto-detected (a harness counts when its session data exists); the tree opens on the current project for the most recently active harness. You'll see something like:

```
 sessiontree — my-project [Claude Code]
 ├─ RAG knowledge base          (32 msgs, 2h ago)
 │   ├─ Embedding concepts        (8 msgs, 1h ago)
 │   │   └─ LangGraph vs LangChain ● (5 msgs, just now)
 │   └─ Chroma selection          (3 msgs, yesterday)
 └─ WeChat mini-app debugging    (17 msgs, 3d ago)
```

- Each node's label prefers **your alias → native session title → AI title → first user message**, in that order
- `●` marks a session written to within the active window; `⚡断链` marks an orphan (parent file missing); `📦` marks archived
- The header shows the active harness; the footer shows the everyday keys — press `?` for the full reference

## Core moves

| Want to… | Do this |
|---|---|
| Open a session | highlight it, `Enter` (a soft warning appears before double-entering a live session) |
| Start a branch | `f` — name it (optional, stored as an alias) or just `Enter` to skip |
| Rename a node | `r` — alias by default; `↑`/`↓` toggles "write the real name" on Claude Code / pi / Qoder / Hermes |
| Switch project or harness | `p` — Tab-paged picker, one harness per page |
| Filter the tree | `/` and type (Esc clears) |
| Archive | `h` archive, `u` unarchive, `v` toggle archived visibility |
| Change look & language | `s` — skins, zh/en, effects, art |
| Find a past discussion | `g` — type to search every prompt in the current project's sessions; Enter opens the session |
| See everything at a glance | `sessiontree --print` (text tree, no TUI) |

### Real-name rename

For Claude Code, pi, and Qoder the rename dialog can resume the session with the harness's own `-n` flag inside a hidden tmux session; Hermes is renamed via its native `sessions rename`. The harness writes the name itself, success is verified against its storage before your alias is cleared, and on failure nothing changes. Live sessions and unsupported harnesses (OpenCode, Mimocode, CodeBuddy) show the option greyed out with the reason.

## The turn browser

`Tab` expands the bottom pane into a scrollable list of every prompt you sent in the highlighted session (full text — AI replies are deliberately excluded; user prompts are the most stable field across harnesses).

- `↑`/`↓` move by turn, `PgUp`/`PgDn`/`Home`/`End` jump
- `/` searches your prompts, `n`/`N` cycle matches
- `Enter` resumes the session (it opens at the end — harness CLIs offer no way to open positioned at a turn)
- `Tab` collapses; `Esc` also collapses (clearing a search term first if one is active)

While the browser shrinks the tree, character art scales down proportionally (or set `[art] shrink = "clip"` to keep it full-size).

## Theming in 60 seconds

```bash
sessiontree --init-config    # generates commented config.toml + theme.tcss
```

1. **Skin** — press `s` in the TUI and cycle `default` → `sakura` 🌸 → `penguin` 🐧 → `sailor` ⚓. Each bundles a full theme so dialogs restyle too.
2. **Petal effects** — on automatically for sakura/penguin/sailor. Force on/off or tune speed/density in `[effects]`; lower `fps` if a slow terminal or SSH feels laggy.
3. **Character art** — point `[art] image` at a transparent PNG (or animated GIF/APNG) and it renders as quadrant-block art in the tree background. `sailor` ships with a bundled example so you can see it out of the box. Making your own: remove the background first (e.g. `rembg i -m isnet-anime input.jpg output.png`); animated art must have a built-in alpha channel.
4. **`theme.tcss`** — Textual CSS, loaded automatically when present. Press `Ctrl+R` to hot-reload while tweaking.
5. **Transparent mode** — set a background image in your terminal emulator and enable `[ui] transparent = true`; the tree renders over your wallpaper.

Bad config never crashes the app — it falls back to defaults and shows a warning.

## Tips

- **Multi-harness** — `sessiontree opencode` limits to one harness for a run; `[harness] enabled = ["claude", "codex"]` in `config.toml` restricts auto-detection permanently. The tree labels the active source in the header.
- **Non-standard locations** — every harness path is overridable with a `SESSIONTREE_*` variable (see [environment variables](CONFIGURATION.md#environment-variables)).
- **WSL** — Claude Code data stored on the Windows side is read automatically; a session whose directory can't be reached locally is still listed but refuses to spawn rather than launch in the wrong place. `claude.exe` under WSL works with real-name rename.
- **Archiving** — `h` tucks a session away; `--all` shows archived ones even when hidden.

## FAQ

**Are my sessions modified?** No — storage is read-only by default. The single exception is the explicit real-name rename mode, which drives the harness's own rename mechanism and is verified before anything is cleared.

**The tree shows nothing for a harness.** Either the harness has no session data for this project, or auto-detection didn't pick it up — try `sessiontree <harness> --print` to see what that harness alone reports, and check the path overrides in [environment variables](CONFIGURATION.md#environment-variables).

**Why do OpenCode-family forks appear as siblings, not nested?** OpenCode and Mimocode record no parent link when forking. For forks sessiontree spawns itself (`f`), it records the lineage in its own sidecar and nests them; forks made outside still appear, just flat.

**The `f` key shows a hint on Hermes instead of forking.** Hermes records lineage via its in-session `/branch` but has no external fork flag, so sessiontree can't drive it — use `/branch` inside the session.

**Effects feel heavy over SSH.** Lower `[effects] fps` (smoothness only) or set `enabled = "off"`.

**Character art isn't showing.** Check `[art] image` points at a file with an alpha channel (PNG with transparency, or APNG/GIF built from transparent frames — opaque GIFs from Giphy/Tenor won't work).

**I get a warning about a live session.** The session is currently running in another terminal; entering it again is allowed but rarely what you want. The active marker `●` shows which ones are warm.

**Does it work on macOS?** Untested — Linux and WSL are the supported platforms.

## Where to go next

- [Configuration reference](CONFIGURATION.md) — every key, variable, flag, and binding
- [Changelog](../CHANGELOG.md) — what changed in each version
- [Contributing](../CONTRIBUTING.md) — set up a dev environment and add a harness adapter
