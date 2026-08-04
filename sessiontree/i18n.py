"""Minimal i18n layer. Language is remembered in state.json; default zh."""
from __future__ import annotations

LANGS = ["zh", "en"]

_STRINGS: dict[str, dict[str, str]] = {
    "zh": {
        "key.fork": "创建分支",
        "key.rename": "改名",
        "key.archive": "归档",
        "key.unarchive": "退出归档",
        "key.view_archived": "显示归档",
        "key.filter": "过滤",
        "key.project": "项目",
        "key.settings": "设置",
        "key.quit": "退出",
        "key.help": "帮助",
        "key.search": "全文搜索",
        "key.agent": "分析",
        "agent.pick_title": "选择目标文件(u 上一级,Enter 选中,Esc 取消)",
        "agent.append_block": "## {ts} 分支总结草稿(agent 生成,待确认)\n- 分支: {label}({harness})",
        "agent.no_selection": "先选中一个会话或分支",
        "agent.no_files": "该 harness 的会话存在数据库里,暂不支持分析",
        "agent.timeout": "等待超时,已取消",
        "agent.failed": "(失败 rc={rc})",
        "agent.appended": "已追加到: {path}",
        "agent.append_dup": "该文件已有此分支的总结块:\n{line}\n\n仍要追加?",
        "save_target.title": "追加目标(换一个不追加):",
        "save_target.browse": "浏览文件…",
        "agent.template": "你是 sessiontree 的分支分析助手。下面给出一个会话节点的完整对话记录(用户提问与 AI 回复,主线拷贝已剔除)。请用大白话总结这个节点做了什么,像跟同事口头解释一样。要求:\n1. 第一行先写一句话结论,说人话。\n2. 正文用短句,避免术语堆砌;内容少(几条消息)时 2-3 句即可。\n3. 纯文本,禁止任何 markdown 符号(不要用 #、*、-、反引号)。\n4. 只依据给出的内容,不要臆测。",
        "summary.generate": "生成总结",
        "summary.append": "追加文件",
        "summary.generating": "生成中…",
        "summary.generating_n": "正在总结 {i}/{n}:{label}…",
        "summary.placeholder": "(未生成,点 [生成总结] 按钮)",
        "summary.target": "追加到: {path}",
        "summary.target_none": "追加到: 未设置,点 [追加文件] 选择",
        "agent.target_set": "追加目标已设为: {path}",
        "summary.failed": "(总结失败 rc={rc})",
        "summary.orphan_note": "(父文件缺失,未能剔除主线拷贝,内容可能含主线)",
        "summary.budget_note": "(内容过长,中间部分已省略)",
        "summary.segment_intro": "以下是节点 [{label}] 的会话内容(用户提问与 AI 回复,主线拷贝已剔除):",
        "summary.parent_background": "父分支摘要(仅作背景,不要写入你的总结):",
        "status.sessions": "{n} 会话",
        "status.archived": "{n} 归档",
        "status.filter": "过滤:{f}",
        "status.archived_view": "显示归档中",
        "search.title": "全文搜索(Esc 关闭)",
        "search.placeholder": "搜索全部会话的提问…",
        "search.indexing": "正在索引会话…",
        "search.empty": "(无命中)",
        "search.more": "… 还有 {n} 条命中",
        "help.title": "快捷键一览(Esc 关闭)",
        "help.body": (
            "── 树面板 ──────────────────────\n"
            "  Enter    进入会话\n"
            "  f        创建分支(先取名,可跳过)\n"
            "  Tab      对话记录栏\n"
            "  r        改名 / 写入真名\n"
            "  p        切换项目\n"
            "  /        过滤标签\n"
            "  h · u    归档 · 退出归档\n"
            "  v        显示/隐藏已归档\n"
            "  s        设置\n"
            "  g        全文搜索\n"
            "  a        分析分支(总结视图,按钮生成/追加)\n"
            "  ← →      收起 · 展开\n"
            "  Ctrl+R   重载配置\n"
            "  Ctrl+P   命令面板(默认关,设置里开)\n"
            "  q        退出\n"
            "\n"
            "── 对话记录栏 ──────────────────\n"
            "  ↑ ↓      逐条浏览(PgUp/PgDn 翻页)\n"
            "  /        搜索提问(n/N 跳匹配)\n"
            "  Enter    进入会话\n"
            "  Tab/Esc  返回树\n"
            "\n"
            "── 总结面板 ────────────────────\n"
            "  ↑ ↓      滚动总结(PgUp/PgDn 翻页)\n"
            "  Tab/← →  切换按钮\n"
            "  Enter    按下焦点按钮\n"
            "  g · s    生成 · 追加\n"
            "  Esc      关闭 / 取消生成\n"
            "\n"
            "── 弹窗 ────────────────────────\n"
            "  Esc      关闭\n"
            "  ↑ ↓      改名窗切换写入方式\n"
            "  Tab      项目窗切换 harness"
        ),
        "settings.help": "[ 快捷键帮助 ]",
        "fork.name.title": "为新分支命名(留空跳过,存为别名)",
        "confirm.active": "该分支疑似正在别处进行(文件2分钟内有变动)。\n两个进程同写一个 session 可能损坏历史,确定进入?",
        "confirm.keys": "[y/回车] 继续    [n/Esc] 取消",
        "rename.title": "重命名",
        "rename.placeholder": "新名字(仅别名模式下留空清除)",
        "rename.mode": "写入方式",
        "rename.mode.alias": "仅别名(存于 sessiontree)",
        "rename.mode.real": "写入 {name} 真名",
        "rename.mode.hint": "↑↓ 切换",
        "rename.mode.unsupported": "{name} 不支持外部改名",
        "rename.mode.no_tmux": "需要 tmux(未检测到)",
        "rename.mode.active": "会话活跃中,请稍后",
        "rename.mode.no_cwd": "工作目录本机不可达",
        "rename.real.confirm": "将启动 {name} 把该会话真名改为「{value}」,\n过程会追加少量运行记录(harness 正常行为)。继续?",
        "notify.rename_busy": "正在写入真名…",
        "notify.rename_ok": "真名已写入: {value}",
        "rename.err.spawn": "无法启动改名进程(请确认 {name} CLI 可用)",
        "rename.err.timeout": "等待改名记录超时(可能需要先登录 {name})",
        "project.title": "选择项目(回车确认,Esc 取消)",
        "project.switch": "Tab / Shift+Tab 切换 harness",
        "settings.title": "设置(←→ 切换值;↑↓ 选行;Esc 关闭)",
        "tag.archived": "[归档]",
        "settings.skin": "皮肤",
        "settings.lang": "语言 Language",
        "settings.effects": "动效",
        "settings.effects.auto": "自动(随皮肤)",
        "settings.effects.on": "开",
        "settings.effects.off": "关",
        "settings.art": "立绘",
        "settings.art.on": "开",
        "settings.art.off": "关",
        "settings.art.none": "未配置(config.toml 填 [art] image)",
        "settings.palette": "命令面板",
        "settings.palette.on": "开",
        "settings.palette.off": "关",
        "notify.palette": "命令面板: {state}",
        "notify.art_error": "立绘图片无法读取: {path}",
        "settings.ok": "[ 确定 ]",
        "settings.back": "[ 返回 ]",
        "filter.placeholder": "过滤标签…(Esc 清除)",
        "filter.tag": "过滤",
        "no_project": "未找到任何 {name} 项目",
        "no_user_msgs": "(无用户消息)",
        "print.orphan": "⚡断链",
        "cli.no_project": "当前目录没有对应的 session 项目;用 --project <slug> 指定。可选:",
        "cli.project_not_found": "找不到项目: {slug}。可选:",
        "notify.archived": "已归档: {label}(u 撤销,v 查看)",
        "notify.already_archived": "已在归档中(按 u 退出归档)",
        "notify.unarchived": "已退出归档: {label}",
        "notify.undo_archive": "已撤销最近一次归档",
        "notify.not_archived": "该节点未归档(按 v 查看已归档)",
        "notify.show_archived": "显示已归档",
        "notify.hide_archived": "隐藏已归档",
        "notify.config_reloaded": "配置已重载",
        "notify.skin": "皮肤: {name}",
        "notify.back_project": "返回项目: {name}",
        "notify.lang_restart": "语言已切换,正在重启界面…",
        "notify.tcss_error": "theme.tcss 加载失败: {err}",
        "age.now": "刚刚",
        "age.min": "{n}分钟前",
        "age.hour": "{n}h前",
        "age.day": "{n}天前",
        "preview.total": "… (共{n}轮) …",
        "fmt.node": "{label}{marks} ({count}条, {age})",
        "lang.name": "中文",
        "key.dialog": "对话记录",
        "key.enter": "进入",
        "key.match_next": "下一个匹配",
        "dialog.empty": "(该会话没有用户提问)",
        "dialog.search.placeholder": "搜索提问…(回车跳转,n/N 循环,Esc 清除)",
        "notify.dialog_no_match": "没有匹配的提问: {q}",
        "spawn.not_found": "找不到 {bin},请确认该 CLI 已安装(可用环境变量 {hint} 指定路径)",
        "spawn.press_enter": "按回车返回…",
        "spawn.cwd_unreachable": "该会话的工作目录在本机不可达: {cwd}(拒绝在错误目录启动)",
        "notify.no_fork": "{name} 不支持从外部创建分支",
        "notify.no_fork_hint": "{name} 不支持从外部创建分支——请进入会话后用 {hint} 创建",
    },
    "en": {
        "key.fork": "Fork",
        "key.rename": "Rename",
        "key.archive": "Archive",
        "key.unarchive": "Unarchive",
        "key.view_archived": "Archived",
        "key.filter": "Filter",
        "key.project": "Project",
        "key.settings": "Settings",
        "key.quit": "Quit",
        "key.help": "Help",
        "key.search": "Search",
        "key.agent": "Analyze",
        "agent.pick_title": "Pick a target file (u = up, Enter = pick, Esc = cancel)",
        "agent.append_block": "## {ts} branch summary draft (AI-generated, needs review)\n- branch: {label} ({harness})",
        "agent.no_selection": "Select a session or branch first",
        "agent.no_files": "This harness stores sessions in a database; analysis is not supported yet",
        "agent.timeout": "Timed out, cancelled",
        "agent.failed": "(failed rc={rc})",
        "agent.appended": "Appended to: {path}",
        "agent.append_dup": "This file already has a summary block for this branch:\n{line}\n\nAppend anyway?",
        "save_target.title": "Append target (pick without appending):",
        "save_target.browse": "Browse…",
        "agent.template": "You are sessiontree's branch analysis assistant. Below is a session node's full conversation (user questions and AI replies; copied mainline prefix removed). Summarize in plain language, as if explaining to a colleague. Requirements:\n1. First line: a one-sentence conclusion in plain words.\n2. Short sentences, no jargon piles; a few messages → 2-3 sentences only.\n3. Plain text only — no markdown symbols (#, *, -, backticks).\n4. Only use the given content; do not speculate.",
        "summary.generate": "Generate",
        "summary.append": "Append",
        "summary.generating": "Generating…",
        "summary.generating_n": "Generating {i}/{n}: {label}…",
        "summary.placeholder": "(not generated — press the Generate button)",
        "summary.target": "Append to: {path}",
        "summary.target_none": "Append to: not set — press [Append] to pick",
        "agent.target_set": "Append target set to: {path}",
        "summary.failed": "(summary failed rc={rc})",
        "summary.orphan_note": "(parent file missing — copied mainline could not be cut; content may include mainline)",
        "summary.budget_note": "(content too long; middle omitted)",
        "summary.segment_intro": "Below is node [{label}]'s conversation (user questions and AI replies; copied mainline prefix removed):",
        "summary.parent_background": "Parent branch summary (background only — do not include it in your summary):",
        "status.sessions": "{n} sessions",
        "status.archived": "{n} archived",
        "status.filter": "filter:{f}",
        "status.archived_view": "showing archived",
        "search.title": "Full-text search (Esc closes)",
        "search.placeholder": "Search prompts across all sessions…",
        "search.indexing": "Indexing sessions…",
        "search.empty": "(no matches)",
        "search.more": "… {n} more hits",
        "help.title": "Key reference (Esc closes)",
        "help.body": (
            "── Tree ────────────────────────\n"
            "  Enter    resume session\n"
            "  f        fork (name first, skippable)\n"
            "  Tab      turn browser\n"
            "  r        rename / write real name\n"
            "  p        switch project\n"
            "  /        filter labels\n"
            "  h · u    archive · unarchive\n"
            "  v        show/hide archived\n"
            "  s        settings\n"
            "  g        full-text search\n"
            "  a        analyze branch (summary view; buttons generate/append)\n"
            "  ← →      collapse · expand\n"
            "  Ctrl+R   reload config\n"
            "  Ctrl+P   command palette (off by default, enable in settings)\n"
            "  q        quit\n"
            "\n"
            "── Turn browser ────────────────\n"
            "  ↑ ↓      step (PgUp/PgDn page)\n"
            "  /        search prompts (n/N jump)\n"
            "  Enter    resume session\n"
            "  Tab/Esc  back to tree\n"
            "\n"
            "── Summary panel ───────────────\n"
            "  ↑ ↓      scroll (PgUp/PgDn page)\n"
            "  Tab/← →  switch button\n"
            "  Enter    press focused button\n"
            "  g · s    generate · append\n"
            "  Esc      close / cancel generation\n"
            "\n"
            "── Dialogs ─────────────────────\n"
            "  Esc      close\n"
            "  ↑ ↓      rename: switch write mode\n"
            "  Tab      projects: switch harness"
        ),
        "settings.help": "[ Key help ]",
        "fork.name.title": "Name the new branch (empty skips; stored as alias)",
        "confirm.active": "This branch looks live elsewhere (file changed within 2 min).\nTwo processes writing one session may corrupt history. Enter anyway?",
        "confirm.keys": "[y/Enter] Continue    [n/Esc] Cancel",
        "rename.title": "Rename",
        "rename.placeholder": "New name (alias mode: empty clears)",
        "rename.mode": "Write mode",
        "rename.mode.alias": "Alias only (stored by sessiontree)",
        "rename.mode.real": "Write real name into {name}",
        "rename.mode.hint": "↑↓ switch",
        "rename.mode.unsupported": "{name} does not support external rename",
        "rename.mode.no_tmux": "tmux required (not found)",
        "rename.mode.active": "session is live, try later",
        "rename.mode.no_cwd": "working directory unreachable here",
        "rename.real.confirm": "This will launch {name} to set the session's real name to \"{value}\";\na few runtime records will be appended (normal harness behavior). Continue?",
        "notify.rename_busy": "Writing real name…",
        "notify.rename_ok": "Real name written: {value}",
        "rename.err.spawn": "Could not start the rename process (check the {name} CLI)",
        "rename.err.timeout": "Timed out waiting for the rename record (you may need to log in to {name} first)",
        "project.title": "Select project (Enter confirm, Esc cancel)",
        "project.switch": "Tab / Shift+Tab switch harness",
        "settings.title": "Settings (←→ change value; ↑↓ select row; Esc closes)",
        "tag.archived": "[archived]",
        "settings.skin": "Skin",
        "settings.lang": "Language 语言",
        "settings.effects": "Effects",
        "settings.effects.auto": "auto (follow skin)",
        "settings.effects.on": "on",
        "settings.effects.off": "off",
        "settings.art": "Art",
        "settings.art.on": "on",
        "settings.art.off": "off",
        "settings.art.none": "not configured ([art] image in config.toml)",
        "settings.palette": "Command palette",
        "settings.palette.on": "on",
        "settings.palette.off": "off",
        "notify.palette": "Command palette: {state}",
        "notify.art_error": "Cannot read art image: {path}",
        "settings.ok": "[ OK ]",
        "settings.back": "[ Back ]",
        "filter.placeholder": "Filter labels… (Esc to clear)",
        "filter.tag": "filter",
        "no_project": "No {name} projects found",
        "no_user_msgs": "(no user messages)",
        "print.orphan": "⚡broken",
        "cli.no_project": "No session project for the current directory; pick one with --project <slug>. Available:",
        "cli.project_not_found": "Project not found: {slug}. Available:",
        "notify.archived": "Archived: {label} (u undo, v view)",
        "notify.already_archived": "Already archived (press u to unarchive)",
        "notify.unarchived": "Unarchived: {label}",
        "notify.undo_archive": "Undid last archive",
        "notify.not_archived": "Node not archived (press v to view archived)",
        "notify.show_archived": "Showing archived",
        "notify.hide_archived": "Hiding archived",
        "notify.config_reloaded": "Config reloaded",
        "notify.skin": "Skin: {name}",
        "notify.back_project": "Back to project: {name}",
        "notify.lang_restart": "Language changed, restarting UI…",
        "notify.tcss_error": "Failed to load theme.tcss: {err}",
        "age.now": "just now",
        "age.min": "{n}m ago",
        "age.hour": "{n}h ago",
        "age.day": "{n}d ago",
        "preview.total": "… ({n} turns total) …",
        "fmt.node": "{label}{marks} ({count} msgs, {age})",
        "lang.name": "English",
        "key.dialog": "Turns",
        "key.enter": "Enter session",
        "key.match_next": "Next match",
        "dialog.empty": "(no user prompts in this session)",
        "dialog.search.placeholder": "Search prompts… (Enter jump, n/N cycle, Esc clear)",
        "notify.dialog_no_match": "No prompt matches: {q}",
        "spawn.not_found": "{bin} not found; make sure the CLI is installed (override path via {hint})",
        "spawn.press_enter": "Press Enter to return…",
        "spawn.cwd_unreachable": "This session's working directory is unreachable here: {cwd} (refusing to spawn in the wrong place)",
        "notify.no_fork": "{name} does not support forking from outside",
        "notify.no_fork_hint": "{name} does not support forking from outside — run {hint} inside the session instead",
    },
}

_current = "zh"


def set_lang(lang: str | None) -> None:
    global _current
    _current = lang if lang in LANGS else "zh"


def get_lang() -> str:
    return _current


def tr(key: str, **fmt) -> str:
    text = _STRINGS.get(_current, _STRINGS["zh"]).get(key) or _STRINGS["zh"].get(key, key)
    return text.format(**fmt) if fmt else text


def lang_name(code: str) -> str:
    return _STRINGS.get(code, _STRINGS["zh"]).get("lang.name", code)
