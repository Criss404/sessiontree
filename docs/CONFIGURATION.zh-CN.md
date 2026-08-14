# sessiontree 配置参考

从代码枚举的全部可配置项。生成带注释的起始文件:

```bash
sessiontree --init-config    # 写 config.toml + theme.tcss(绝不覆盖已有文件)
```

## 文件与优先级

| 文件 | 位置 | 用途 |
|---|---|---|
| `config.toml` | `<数据目录>/config.toml` | 下面所有用户设置 |
| `theme.tcss` | `<数据目录>/theme.tcss` | Textual CSS 覆盖,存在即自动加载 |
| `state.json` | `<数据目录>/state.json` | 运行时状态:别名、归档标记、上次选择的皮肤/语言 |

`<数据目录>` 默认 `~/.config/sessiontree`,用 `SESSIONTREE_DATA_DIR` 覆盖。

**优先级:** 内置默认 < 皮肤预设 < 你在 `config.toml` 里显式写的键。坏文件(或无效数值)不会让程序崩溃——坏的部分回落默认值并显示警告。TUI 里按 `Ctrl+R` 热重载两个文件。

## `config.toml` 键

### `[icons]`

| 键 | 默认 | 含义 |
|---|---|---|
| `active` | `"●"` | 活跃窗口内写过数据的会话标记 |
| `orphan` | `"⚡断链"` | 父会话文件缺失的标记 |
| `archived` | `"📦"` | 已归档标记(显示归档项时可见) |

### `[colors]`

| 键 | 默认 | 含义 |
|---|---|---|
| `active` | `"red"` | 活跃会话标记颜色 |
| `orphan` | `"yellow"` | 断链标记颜色 |
| `archived` | `"dim"` | 已归档标记颜色 |
| `meta` | `"dim"` | 消息数/时间等元信息颜色 |

取值接受 Textual/rich 颜色名或十六进制,如 `"red"`、`"#ff79c6"`、`"bold magenta"`。

### `[ui]`

| 键 | 默认 | 含义 |
|---|---|---|
| `skin` | `"default"` | 皮肤:`default` / `sakura` / `penguin` / `sailor` / `cyan`(见"皮肤") |
| `preview_lines` | `3` | 预览面板顶部/底部各显示几条消息 |
| `label_max` | `60` | 节点标签截断长度 |
| `active_window` | `120` | 活跃会话判定窗口(距上次写入的秒数) |
| `transparent` | `false` | `true` = ANSI 透明模式,终端背景图透出(需在终端模拟器里设背景图,如 Windows Terminal 的 `backgroundImage`) |
| `dialog_height` | `0.6` | 对话记录栏高度占屏比例(0.2–0.9) |

### `[format]`

| 键 | 默认 | 含义 |
|---|---|---|
| `node` | `""`(i18n 默认) | 节点行模板;字段 `{label} {marks} {count} {age}`——自由排列/删减;必须含 `{label}`,否则回落默认 |

### `[effects]`

花瓣背景特效,只渲染进树区空白格——文字永不被遮挡。

| 键 | 默认 | 含义 |
|---|---|---|
| `enabled` | `"auto"` | `auto` = 跟随皮肤(sakura/penguin/sailor/cyan 开,default 关);`"on"`/`"off"` 强制 |
| `fps` | `15` | 刷新帧率;只影响平滑度(慢终端/SSH 下调低) |
| `fall_speed` | `4` | 下落速度(行/秒),与 fps 无关 |
| `density` | `0.008` | 花瓣数 ≈ 树区格数 × density |
| `chars` | `["·", "✻"]` | 花瓣字符;靠前的出现更频繁 |
| `color` | `"grey62"` | 花瓣颜色 |
| `drift` | `1.2` | 横向漂移次数/秒;`0` = 垂直下落 |

### `[art]`

立绘(任意透明 PNG/GIF/APNG)以四分块字符画融入树背景。动图自动播放;文字和花瓣永远在上层。

| 键 | 默认 | 含义 |
|---|---|---|
| `image` | `""` | 图片路径;空 = 关闭 |
| `max_width` | `0.6` | 最多占树宽比例 |
| `dim` | `1.0` | 亮度;调低 = 水印感(如 `0.5`) |
| `crop` | `"full"` | `"full"` = 全身;`"head"` = 自动裁头肩 |
| `fps` | `10` | 动图播放帧率(上限 30) |
| `anchor` | `"bottom-right"` | `"bottom-right"` 或 `"bottom-left"` |
| `margin` | `1` | 锚定边保留格数 |
| `alpha_min` | `40` | 像素可见的 alpha 阈值(1–255);调大边缘更硬 |
| `shrink` | `"scale"` | 对话栏压矮树时:`"scale"` 或 `"clip"` |

皮肤级绑定——该皮肤下,子表的立绘覆盖全局块:

```toml
[art.sakura]
image = "~/Pictures/miku.png"
```

### `[harness]`

| 键 | 默认 | 含义 |
|---|---|---|
| `enabled` | `[]` | harness id 白名单;空/缺省 = 自动探测所有已适配且本机有数据的 harness |

已适配 id(按市场占有率排序的规范顺序):`claude`、`codex`、`opencode`、`pi`、`qoder`、`deepseek`、`mimocode`、`hermes`、`codebuddy`。命令行位置参数(`sessiontree <harness>`)可覆盖白名单(仅本次运行)。

### `[agent]`

预览区会话一行摘要:选中会话按 `x` 开启该会话的摘要——该会话所属 harness 自己的 CLI 基于注入的会话内容生成一句话总结(fork 文件里的主线拷贝前缀自动剔除);结果按会话缓存、文件变更后失效。**每个会话默认关闭,浏览不会触发任何生成**;`enabled` 是全局总开关(默认开,设置菜单覆盖此值)。文件型存储的 harness(Claude Code、Codex、pi、Qoder、CodeBuddy)支持摘要;SQLite 型(OpenCode、Mimocode、Hermes)跳过。设 `SESSIONTREE_SUMMARIES=0` 可禁用懒生成(headless/测试用)。

| 键 | 默认 | 含义 |
|---|---|---|
| `enabled` | `true` | 摘要全局总开关(默认开;单会话仍需 `x` 开启才会生成) |
| `prompt_template` | `""` | 自定义一句话摘要 prompt;留空 = 内置模板(跟随界面语言) |
| `timeout` | `120` | 单次摘要超时秒数(超时自动取消) |

## 皮肤

皮肤 = Textual 主题 + 图标 + 颜色 + 特效素材的预设包。你在 `config.toml` 显式写的键永远优先于皮肤。

| 皮肤 | 主题 | 特效 | 备注 |
|---|---|---|---|
| `default` | `textual-dark` | 关(`auto`) | 中性 |
| `sakura` | `rose-pine` | 开:`、·❀✿` 粉 | 樱花 |
| `penguin` | `nord` | 开:`·❄❆✻` 雪 | |
| `sailor` | `tokyo-night` | 开:`·✦✧˚` 星屑 | 自带捆绑示例立绘(AI 生成原创角色,MIT) |

TUI 内切换皮肤(`s` 菜单)会把选择记进 `state.json`,优先于 `[ui] skin`。

## 环境变量

| 变量 | 覆盖 | 默认 |
|---|---|---|
| `SESSIONTREE_DATA_DIR` | sessiontree 自身状态/配置目录 | `~/.config/sessiontree` |
| `SESSIONTREE_CLAUDE_BIN` | Claude Code 二进制(spawn/改名) | `PATH` 里的 `claude` 或 `claude.exe` |
| `SESSIONTREE_CLAUDE_PROJECTS` | Claude Code 项目根 | `~/.claude/projects`(WSL 另有 `/mnt/c/Users/*/.claude/projects`) |
| `SESSIONTREE_CODEX_BIN` | Codex 二进制 | `PATH` 里的 `codex` |
| `SESSIONTREE_CODEX_SESSIONS` | Codex sessions 根目录 | `~/.codex/sessions` |
| `SESSIONTREE_OPENCODE_BIN` | OpenCode 二进制 | `PATH` 里的 `opencode` |
| `SESSIONTREE_OPENCODE_DB` | OpenCode 数据库 | `~/.local/share/opencode/opencode.db` |
| `SESSIONTREE_PI_BIN` | pi 二进制 | `PATH` 里的 `pi` |
| `SESSIONTREE_PI_SESSIONS` | pi sessions 目录 | `~/.pi/agent/sessions` |
| `SESSIONTREE_QODER_BIN` | Qoder 二进制(spawn/改名) | `PATH` 里的 `qodercli` |
| `SESSIONTREE_QODER_PROJECTS` | Qoder 项目根 | `~/.qoder/projects` |
| `SESSIONTREE_DEEPSEEK_HOME` | dsh 主目录(会话 + 工作区索引) | `~/.dsh` |
| `SESSIONTREE_DEEPSEEK_BIN` | dsh 二进制(spawn) | `PATH` 里的 `dsh` |
| `SESSIONTREE_MIMOCODE_BIN` | Mimocode 二进制 | `PATH` 里的 `mimocode` |
| `SESSIONTREE_MIMOCODE_DB` | Mimocode 数据库 | `~/.local/share/mimocode/mimocode.db` |
| `SESSIONTREE_HERMES_BIN` | Hermes 二进制 | `PATH` 里的 `hermes` |
| `SESSIONTREE_HERMES_DB` | Hermes 数据库 | `~/.hermes/state.db` |
| `SESSIONTREE_CODEBUDDY_BIN` | CodeBuddy 二进制 | `PATH` 里的 `codebuddy` |
| `SESSIONTREE_CODEBUDDY_PROJECTS` | CodeBuddy 项目根 | `~/.codebuddy/projects` |

## 命令行旗标

```
sessiontree [harness] [options]
```

| 旗标 | 含义 |
|---|---|
| `harness`(位置参数) | 限定单家:`claude`、`codex`、`opencode`、`pi`、`qoder`、`deepseek`、`mimocode`、`hermes`、`codebuddy` |
| `--project SLUG` | 打开所选 harness 内的指定项目 slug(默认:当前目录);未知 slug 报错退出 |
| `--print` | 打印文本树后退出(非交互) |
| `--all` | 包含已归档会话 |
| `--init-config` | 生成带注释的 `config.toml` + `theme.tcss` 模板后退出 |

## 键位

### 树界面

| 键 | 动作 |
|---|---|
| `↑` / `↓` | 移动光标(鼠标只移动高亮——不会误进会话) |
| `←` / `→` | 折叠 / 展开分支 |
| `Enter` | 恢复高亮会话(双开活跃会话前有软警告) |
| `f` | 从高亮会话分出新分支(先询问可选名称) |
| `r` | 改名:默认别名;弹窗里 `↑`/`↓` 切换"写真名"模式(支持的 harness) |
| `h` / `u` | 归档 / 取消归档 |
| `v` | 切换已归档会话可见 |
| `/` | 按标签过滤节点 |
| `p` | 项目选择器(Tab / Shift+Tab 按 harness 翻页) |
| `s` | 设置菜单(皮肤、语言、特效、立绘) |
| `g` | 全文搜索当前项目全部会话的提问(输入即搜;Enter 恢复命中会话) |
| `?` | 完整键位参考弹窗 |
| `Tab` | 打开对话记录浏览器(底部面板) |
| `Ctrl+R` | 热重载 `config.toml` + `theme.tcss` |
| `Ctrl+P` | Textual 命令面板——默认关闭;设置菜单(`s` → 命令面板)开启 |
| `Esc` | 清除过滤 |
| `q` | 退出 |

### 对话记录浏览器(底部面板)

| 键 | 动作 |
|---|---|
| `↑` / `↓` | 逐条移动 |
| `PgUp` / `PgDn` / `Home` / `End` | 跳转 |
| `/` | 搜索你的 prompt;`n` / `N` 循环匹配 |
| `Enter` | 恢复会话 |
| `Tab` / `Esc` | 收起(Esc 先清搜索词,若有) |

### 弹窗

| 弹窗 | 键 |
|---|---|
| 帮助(`?`) | `?` / `Esc` / `q` 关闭 |
| 改名 / 分支命名 | `Enter` 提交 · `↑`/`↓` 切换别名↔真名(仅改名)· `Esc` 取消 |
| 设置 | `←`/`→` 循环改值 · `Enter` 应用语言 / `[ OK ]` · `Esc` / `[ Back ]` 关闭 |
| 搜索(`g`) | 输入即搜 · `↑`/`↓` 移动结果光标 · `Tab` 循环 输入框→结果→预览 · 预览:`↑`/`↓`/`PgUp`/`PgDn` 滚动 · `Enter` 恢复高亮 · `Esc` 关闭 |
| 确认 | `y` / `Enter` 是 · `n` / `Esc` 否 |

## `state.json`

跨运行记住的状态(除你输入的别名外,其余重做一次动作即可再生):

- 会话别名
- 归档标记
- 上次选择的皮肤与 UI 语言

## 备注

- **默认不修改任何会话数据**。唯一例外是改名弹窗里的显式"写真名"模式——它驱动 harness 自己的改名机制,并在清你的别名前对 harness 存储做成功校验。
- WSL 下自动读取 Windows 侧的 Claude Code 数据;本机不可达的会话目录仍会列出,但拒绝 spawn,而不是在错误目录启动。
