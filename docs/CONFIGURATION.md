# sessiontree configuration reference

Everything you can configure, enumerated from the code. Generate commented starter files with:

```bash
sessiontree --init-config    # writes config.toml + theme.tcss, never overwrites
```

## Files & precedence

| File | Location | Purpose |
|---|---|---|
| `config.toml` | `<data dir>/config.toml` | all user settings below |
| `theme.tcss` | `<data dir>/theme.tcss` | Textual CSS overrides, loaded automatically when present |
| `state.json` | `<data dir>/state.json` | runtime state: aliases, archive flags, last chosen skin/language |

`<data dir>` defaults to `~/.config/sessiontree`, override with `SESSIONTREE_DATA_DIR`.

**Precedence:** built-in defaults < skin preset < explicit keys in your `config.toml`. An invalid file (or invalid numeric values) never crashes the app — bad parts fall back to defaults and a warning is shown. Press `Ctrl+R` inside the TUI to hot-reload both files.

## `config.toml` keys

### `[icons]`

| Key | Default | Meaning |
|---|---|---|
| `active` | `"●"` | marker on sessions written within the active window |
| `orphan` | `"⚡断链"` | marker when the parent session file is missing |
| `archived` | `"📦"` | archived marker (shown when archived items are visible) |

### `[colors]`

| Key | Default | Meaning |
|---|---|---|
| `active` | `"red"` | active-session marker color |
| `orphan` | `"yellow"` | orphan marker color |
| `archived` | `"dim"` | archived marker color |
| `meta` | `"dim"` | message count / age metadata |

Values accept Textual/rich color names or hex, e.g. `"red"`, `"#ff79c6"`, `"bold magenta"`.

### `[ui]`

| Key | Default | Meaning |
|---|---|---|
| `skin` | `"default"` | skin: `default` / `sakura` / `penguin` / `sailor` / `cyan` (see Skins) |
| `preview_lines` | `3` | preview-pane lines shown at top/bottom of the message list |
| `label_max` | `60` | node label truncation length |
| `active_window` | `120` | active-session detection window (seconds since last write) |
| `transparent` | `false` | `true` = ANSI transparent mode, your terminal background image shows through (set the image in the terminal emulator, e.g. Windows Terminal `backgroundImage`) |
| `dialog_height` | `0.6` | turn browser height as a fraction of the screen (0.2–0.9) |

### `[format]`

| Key | Default | Meaning |
|---|---|---|
| `node` | `""` (i18n default) | node line template; fields `{label} {marks} {count} {age}` — reorder/drop freely; must contain `{label}` or it falls back |

### `[effects]`

Falling-petal background effect, rendered only into blank cells — text is never covered.

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `"auto"` | `auto` = follow the skin (sakura/penguin/sailor/cyan on, default off); `"on"` / `"off"` force |
| `fps` | `15` | refresh rate; only affects smoothness (lower on slow terminals/SSH) |
| `fall_speed` | `4` | fall speed (rows/second), independent of fps |
| `density` | `0.008` | petal count ≈ tree cells × density |
| `chars` | `["·", "✻"]` | petal characters; earlier entries appear more often |
| `color` | `"grey62"` | petal color |
| `drift` | `1.2` | sideways moves per second; `0` = straight down |

### `[art]`

Character art (any transparent PNG/GIF/APNG) rendered as quadrant-block art fused into the tree background. Animated files play automatically; text and petals always stay on top.

| Key | Default | Meaning |
|---|---|---|
| `image` | `""` | image path; empty = off |
| `max_width` | `0.6` | max share of the tree width |
| `dim` | `1.0` | brightness; lower = watermark feel (e.g. `0.5`) |
| `crop` | `"full"` | `"full"` = full body; `"head"` = auto crop to head & shoulders |
| `fps` | `10` | playback rate for animated images (max 30) |
| `anchor` | `"bottom-right"` | `"bottom-right"` or `"bottom-left"` |
| `margin` | `1` | cells kept free at the anchored edge |
| `alpha_min` | `40` | pixel visibility threshold (1–255); raise for harder edges |
| `shrink` | `"scale"` | when the turn browser shrinks the tree: `"scale"` or `"clip"` |

Per-skin binding — the skin's own art wins over the global block for that skin:

```toml
[art.sakura]
image = "~/Pictures/miku.png"
```

### `[harness]`

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `[]` | whitelist of harness ids; empty/absent = auto-detect all adapted harnesses with data on this machine |

Adapted harness ids, in canonical (market-share-first) order: `claude`, `codex`, `opencode`, `pi`, `qoder`, `deepseek`, `mimocode`, `hermes`, `codebuddy`. The positional argument (`sessiontree <harness>`) overrides the whitelist for that run.

### `[agent]`

One-line session summaries in the preview pane: select a session and press `x` to enable its summary — the session's own harness CLI summarizes the injected conversation in one sentence (the copied mainline prefix in fork files is cut automatically); results are cached per session and invalidated by file changes. Sessions are off by default, so browsing never triggers generation; `enabled` is the global master switch (default on, the settings menu overrides it). File-backed harnesses (Claude Code, Codex, pi, Qoder, CodeBuddy) support summaries; SQLite-backed stores (OpenCode, Mimocode, Hermes) skip them. Set `SESSIONTREE_SUMMARIES=0` to disable lazy generation (headless/test use).

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | global summary master switch (on by default; per-session `x` still gates generation) |
| `prompt_template` | `""` | custom one-line summary prompt; empty = the built-in template (follows the UI language) |
| `timeout` | `120` | seconds before a running summary is cancelled |

## Skins

A skin bundles a Textual theme + icons + colors + effect material. Explicit keys in `config.toml` always beat the skin.

| Skin | Theme | Effects | Notes |
|---|---|---|---|
| `default` | `textual-dark` | off (`auto`) | neutral |
| `sakura` | `rose-pine` | on: `、·❀✿` pink | cherry-blossom |
| `penguin` | `nord` | on: `·❄❆✻` snow | |
| `sailor` | `tokyo-night` | on: `·✦✧˚` stardust | ships with bundled example art (AI-generated original character, MIT) |

Switching skins inside the TUI (`s` menu) remembers the choice in `state.json`, which takes precedence over `[ui] skin`.

## Environment variables

| Variable | Overrides | Default |
|---|---|---|
| `SESSIONTREE_DATA_DIR` | sessiontree's own state/config directory | `~/.config/sessiontree` |
| `SESSIONTREE_CLAUDE_BIN` | Claude Code binary (spawn / rename) | `claude` or `claude.exe` on PATH |
| `SESSIONTREE_CLAUDE_PROJECTS` | Claude Code projects root | `~/.claude/projects` (WSL: also `/mnt/c/Users/*/.claude/projects`) |
| `SESSIONTREE_CODEX_BIN` | Codex binary | `codex` on PATH |
| `SESSIONTREE_CODEX_SESSIONS` | Codex sessions root | `~/.codex/sessions` |
| `SESSIONTREE_OPENCODE_BIN` | OpenCode binary | `opencode` on PATH |
| `SESSIONTREE_OPENCODE_DB` | OpenCode database | `~/.local/share/opencode/opencode.db` |
| `SESSIONTREE_PI_BIN` | pi binary | `pi` on PATH |
| `SESSIONTREE_PI_SESSIONS` | pi sessions directory | `~/.pi/agent/sessions` |
| `SESSIONTREE_QODER_BIN` | Qoder binary (spawn / rename) | `qodercli` on PATH |
| `SESSIONTREE_QODER_PROJECTS` | Qoder projects root | `~/.qoder/projects` |
| `SESSIONTREE_DEEPSEEK_HOME` | dsh home (sessions + workspace index) | `~/.dsh` |
| `SESSIONTREE_DEEPSEEK_BIN` | dsh binary (spawn) | `dsh` on PATH |
| `SESSIONTREE_MIMOCODE_BIN` | Mimocode binary | `mimocode` on PATH |
| `SESSIONTREE_MIMOCODE_DB` | Mimocode database | `~/.local/share/mimocode/mimocode.db` |
| `SESSIONTREE_HERMES_BIN` | Hermes binary | `hermes` on PATH |
| `SESSIONTREE_HERMES_DB` | Hermes database | `~/.hermes/state.db` |
| `SESSIONTREE_CODEBUDDY_BIN` | CodeBuddy binary | `codebuddy` on PATH |
| `SESSIONTREE_CODEBUDDY_PROJECTS` | CodeBuddy projects root | `~/.codebuddy/projects` |

## Command-line flags

```
sessiontree [harness] [options]
```

| Flag | Meaning |
|---|---|
| `harness` (positional) | limit to one harness: `claude`, `codex`, `opencode`, `pi`, `qoder`, `deepseek`, `mimocode`, `hermes`, `codebuddy` |
| `--project SLUG` | open a specific project slug within the selected harness (default: current directory); unknown slugs error out |
| `--print` | print a text tree and exit (non-interactive) |
| `--all` | include archived sessions |
| `--init-config` | generate commented `config.toml` + `theme.tcss` templates and exit |

## Key bindings

### Tree screen

| Key | Action |
|---|---|
| `↑` / `↓` | move cursor (mouse moves only highlight — no accidental entry) |
| `←` / `→` | collapse / expand branch |
| `Enter` | resume highlighted session (soft warning before double-entering a live session) |
| `f` | fork a new branch from the highlighted session (asks for an optional name first) |
| `r` | rename: alias by default; `↑`/`↓` in the dialog toggles the real-name write mode where supported |
| `h` / `u` | archive / unarchive session |
| `v` | toggle archived sessions visible |
| `/` | filter nodes by label |
| `p` | project picker (Tab / Shift+Tab page between harnesses) |
| `s` | settings menu (skins, language, effects, art) |
| `g` | full-text search across the current project's sessions (type-as-you-search; Enter resumes a hit) |
| `?` | full key reference dialog |
| `Tab` | open the turn browser (bottom pane) |
| `Ctrl+R` | hot-reload `config.toml` + `theme.tcss` |
| `Ctrl+P` | Textual command palette — off by default; enable in the settings menu (`s` → Command palette) |
| `Esc` | clear the filter |
| `q` | quit |

### Turn browser (bottom pane)

| Key | Action |
|---|---|
| `↑` / `↓` | move between turns |
| `PgUp` / `PgDn` / `Home` / `End` | jump |
| `/` | search your prompts; `n` / `N` cycle matches |
| `Enter` | resume the session |
| `Tab` / `Esc` | collapse (Esc clears the search term first, if any) |

### Dialogs

| Dialog | Keys |
|---|---|
| Help (`?`) | `?` / `Esc` / `q` close |
| Rename / fork naming | `Enter` submit · `↑`/`↓` toggle alias↔real mode (rename only) · `Esc` cancel |
| Settings | `←`/`→` cycle values · `Enter` apply language / `[ OK ]` · `Esc` / `[ Back ]` close |
| Search (`g`) | type to filter · `↑`/`↓` move result cursor · `Tab` cycle input → results → preview · preview: `↑`/`↓`/`PgUp`/`PgDn` scroll · `Enter` resume highlighted · `Esc` close |
| Confirm | `y` / `Enter` yes · `n` / `Esc` no |

## `state.json`

Remembered between runs (all safely regenerable by redoing the action, except aliases you typed):

- session aliases
- archive flags
- last chosen skin and UI language

## Notes

- **Session data is never modified** by default. The single exception is the explicit real-name write mode in the rename dialog, which drives the harness's own rename mechanism and verifies success against harness storage before clearing your alias.
- Under WSL, Claude Code data on the Windows side is read automatically; a session whose directory can't be reached locally is listed but refuses to spawn rather than launch in the wrong place.
