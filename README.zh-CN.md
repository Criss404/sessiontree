[中文](README.zh-CN.md) | [English](README.md)

[![CI](https://github.com/Criss404/sessiontree/actions/workflows/ci.yml/badge.svg)](https://github.com/Criss404/sessiontree/actions)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue)](pyproject.toml)

# sessiontree

CLI agent 会话 fork(分叉)树的树形视图与管理器——像 `tree` 一样查看你的 `/branch` 谱系,一键跳进任意会话。

CLI agent harness(承载 agent 的运行环境/CLI)(Claude Code、Codex、OpenCode 等)把分叉会话存成扁平的会话列表;`/resume` 显示的是无差别的选择器。sessiontree 从原生会话数据重建 fork 谱系,给你一棵可导航的树:

```
 sessiontree — my-project [Claude Code]
 ├─ RAG knowledge base          (32 msgs, 2h ago)
 │   ├─ Embedding concepts        (8 msgs, 1h ago)
 │   │   └─ LangGraph vs LangChain ● (5 msgs, just now)
 │   └─ Chroma selection          (3 msgs, yesterday)
 └─ WeChat mini-app debugging    (17 msgs, 3d ago)
```

![sessiontree 截图](docs/images/screenshot.svg)

![sessiontree 演示](docs/images/demo.gif)

## 目录

- [功能特性](#功能特性)
- [安装](#安装)
- [用法](#用法)
- [键位速查](#键位速查)
- [主题定制](#主题定制)
- [环境变量](#环境变量)
- [平台支持](#平台支持)
- [文档](#文档)
- [许可](#许可)

## 功能特性

- **Fork 谱系树** — 由原生 `forkedFrom` 元数据构建,无包装、无锁定;默认不触碰你的会话数据
- **Enter** 恢复任一节点;**f** 从它分出新分支(先询问分支名——可选,存为别名);**←/→** 折叠/展开分支(鼠标只移动高亮——不会误进会话)
- 四层标签:你的别名 → 原生会话标题 → AI 标题 → 首条用户消息
- **改名**(`r`)默认写别名;在支持的 harness(Claude Code、pi、Qoder、Hermes)上可切换"写真名"模式——由 harness 自己写(隐藏 tmux 会话里的 `-n` resume,或 Hermes 原生 `sessions rename`),绝不手改存储
- 预览面板、标签过滤(`/`)、归档(`h`/`u`/`v`)、设置菜单(`s`:皮肤、语言 zh/en、特效与立绘开关、命令面板开关、OK/Back 行);按 **?** 看完整键位——footer 只显示常用键
- **对话记录浏览器** — `Tab` 展开底部面板,浏览高亮会话里你发过的每条 prompt 全文,新的在前;`/` 搜索(`n`/`N` 循环匹配),Enter 恢复会话,`Tab`/`Esc` 收起
- **全文搜索** — 按 `g` 搜索当前工作区(当前项目)全部会话里你发过的提问;输入即搜,结果按时间倒序、带高亮片段,Enter 直接进入会话
- **花瓣背景特效** 🌸 — 花瓣只在树区空白格飘落,永不遮挡文字;`sakura` 皮肤默认开启,完全可配置
- **立绘** 🎨 — 你的动漫角色以四分块字符画融入树背景,随窗口自适应,零终端要求
- 活跃会话检测,双开前有软警告
- **零额外活动部件** — 无守护进程、无 LLM 调用、无索引文件:直接只读会话存储,完全离线运行
- **会话一行摘要** — 选中会话按 `x` 开启该会话的一句话摘要,由所选 harness 自己的 CLI 基于注入的会话内容懒生成(fork 文件里的主线拷贝前缀自动剔除),按会话缓存、文件变更后自动失效。**每个会话默认关闭,浏览不会触发任何生成**;设置菜单有全局总开关,未开启的会话预览区有明确提示。
- **状态行显示当前位置** — 多次 `p` 切换后状态行只剩末段目录名,看不出在第几层;现在状态行追加当前项目的完整绝对路径(超宽时按 cell 宽度截断中间,保留根侧与项目名)+ 切换计数:本次会话打开的第 N 个项目(`p` 切换 +1,Esc 回退 -1)。
- **超大会话库也流畅** — 预览扫描按行字符串预过滤并按文件缓存,光标扫过 20 MB+ 的大会话耗时微秒级而不是全文件重解析;项目选择器的预扫描按文件快照缓存,再次按 `p` 会话数秒出(正在写入的项目自动失效重扫)。
- **分支纪律 hook(contrib)** — [`contrib/branch-charter`](contrib/branch-charter/README.md) 把分叉变成可重复的纪律:被 fork 的会话会收到宪章,提醒它收官时把决议写下来;分支完结时主线会收到回流提醒——LLM 摘要式 merge 的轻量替代

## 安装

尚未发布到 PyPI——直接从 GitHub 安装:

```bash
pip install git+https://github.com/Criss404/sessiontree
```

或 clone 后本地安装(开发用,见 [CONTRIBUTING.md](CONTRIBUTING.md)):

```bash
git clone https://github.com/Criss404/sessiontree
cd sessiontree
pip install -e .
```

需要 Python 3.11+;`textual` 与 `pillow` 会自动安装。可选的"写真名"改名功能额外需要 `PATH` 里有 `tmux`。

## 用法

```bash
cd your-project
sessiontree                 # 自动探测已安装 harness;打开当前项目(取最近活跃的那家)
sessiontree claude          # 限定单家(可选:claude, codex, opencode, pi, qoder, deepseek, mimocode, hermes, codebuddy)
sessiontree --print         # 打印文本树后退出(非交互)
sessiontree --all           # 包含已归档会话
sessiontree --project SLUG  # 打开所选 harness 内的指定项目 slug
sessiontree --init-config   # 生成带注释的 config.toml + theme.tcss 模板后退出
```

自动探测规则:某家 harness 存在会话数据即视为已安装。按 `p` 按 harness 分组浏览所有项目并切换;树头部显示当前数据源(`[Claude Code]`/`[Codex]`)。限制自动探测:在 `config.toml` 里设 `[harness] enabled = ["claude", "codex"]`;命令行位置参数可临时覆盖白名单。

别名、归档标记等状态存在 `~/.config/sessiontree/state.json`;用 `SESSIONTREE_DATA_DIR` 覆盖目录。**默认不触碰会话数据**——唯一例外是改名弹窗里的显式"写真名"模式(`r` 后 `↑`/`↓` 切换),需要确认后由 harness 自己写:Claude Code / pi / Qoder 通过隐藏 tmux 会话里的 `-n` 参数恢复(需要 `tmux`;resume 会追加少量正常运行记录),Hermes 用原生 `sessions rename` 命令。成功以 harness 存储中出现新名为准,之后才清你的别名;超时或失败则什么都不改。活跃会话与不支持的 harness(Codex、OpenCode、Mimocode、CodeBuddy)该选项灰显并显示原因。

**对话记录浏览器**:按 `Tab` 把底部面板展开成可滚动列表,显示高亮会话里你发过的每条 prompt 全文(AI 回复有意排除——用户 prompt 是各家 harness 之间最稳定的字段)。`↑`/`↓` 逐条移动,`PgUp`/`PgDn`/`Home`/`End` 跳转,`/` 搜索你的 prompt 并用 `n`/`N` 循环匹配,Enter 恢复会话(harness CLI 无法定位到某条 turn,所以总是从末尾打开),`Tab` 收起。footer 上下文感知:每个面板只显示自己的键。面板高度:`[ui] dialog_height`(默认 0.6)。树被压矮时立绘等比缩小;设 `[art] shrink = "clip"` 可保持原大、下半身被遮挡。

## 键位速查

| 按键 | 作用 |
|---|---|
| `↑` / `↓` | 在树中移动 |
| `←` / `→` | 折叠 / 展开高亮分支 |
| `Enter` | 恢复高亮会话 |
| `f` | 从高亮会话分出新分支 |
| `r` | 改名(默认写别名;支持的 harness 可写真名) |
| `Tab` | 开关对话记录浏览器 |
| `/` | 过滤树标签(对话记录浏览器里:搜索你的 prompt) |
| `n` / `N` | 对话记录浏览器中下一个 / 上一个匹配 |
| `g` | 全文搜索当前工作区全部会话 |
| `p` | 项目选择器——全部 harness,按 Tab 分页 |
| `x` | 开关当前会话的一行摘要 |
| `s` | 设置菜单(皮肤、语言、特效、立绘、命令面板) |
| `h` / `u` / `v` | 归档 / 取消归档 / 切换归档视图 |
| `?` | 完整键位参考 |
| `Esc` | 关闭弹窗 / 清除过滤 / 回退项目 |
| `Ctrl+R` | 热重载 `config.toml` + `theme.tcss` |
| `q` | 退出 |

## 主题定制

一切视觉均可定制。先生成带注释的模板:

```bash
sessiontree --init-config    # 写 config.toml + theme.tcss(绝不覆盖已有文件)
```

![设置菜单,sakura 皮肤](docs/images/settings-sakura.svg)

**`config.toml`** — 图标、颜色、布局数字、节点行模板:

```toml
[icons]
active = "🔥"                # 任意字符串
[colors]
active = "magenta"           # rich/Textual 颜色名或十六进制
[ui]
preview_lines = 3
transparent = true           # ANSI 模式:终端背景图透出
[format]
node = "{label}{marks} ({count}, {age})"   # 自由排列或删减字段
```

**皮肤与语言** — 按 `s` 打开设置菜单:`←`/`→` 原地改值。皮肤(`default` → `sakura` 🌸 → `penguin` 🐧 → `sailor` ⚓ → `cyan` 💧,每个映射一整套 Textual 主题,弹窗也会换肤)与特效开关即时生效;UI 语言(中文 / English)按 Enter 或 `[ OK ]` 行生效;`[ Back ]`/Esc 只关闭。所有选择记在 `state.json`。启动皮肤用 `[ui] skin = "sakura"`。你在 `[icons]`/`[colors]` 显式写的键永远优先于皮肤。

**背景特效** — 花瓣只渲染进树区空白格(文字永不被遮挡;花瓣"飘过"标签时那一帧直接消失)。`auto` 跟随皮肤:`sakura`(粉 `、·❀✿`)、`penguin`(雪 `·❄❆✻`)、`sailor`(星屑 `·✦✧˚`)、`cyan`(冰 `·✧˚❋`)开,`default` 关(强制开启时有一套中性灰 `·✻`)。设置菜单里实时切换,或配置:

```toml
[effects]
enabled = "auto"     # auto = 跟随皮肤;"on"/"off" 强制
fps = 15             # 只影响平滑度(慢终端/SSH 下调低)
fall_speed = 4       # 行/秒,与 fps 无关
density = 0.008      # 花瓣数 ≈ 树区格数 × density
chars = ["、", "·", "❀", "✿"]   # 靠前的出现更频繁
color = "pink1"
drift = 1.2          # 横向漂移次数/秒;0 = 垂直下落
```

弹窗打开时动画暂停,进入会话后完全停止。实测开销(WSL,120×40):5 fps 时 ≈ 单核 7%,30 fps 时 ≈ 19%。

**立绘** — 把动漫角色(或任意透明 PNG)以四分块字符画融入树区空白格:每格 2×2 子像素 + 前景/背景色(chafa 系技术,纯 Pillow,无需图形协议——任何终端可用)。文字和花瓣永远在上层;花瓣在角色周围飘落。立绘随窗口缩放(高度适配,右下锚定)。

```toml
[art]
image = "~/Pictures/mychar.png"   # 透明 PNG 或动图 GIF/APNG;不填 = 关闭
max_width = 0.6                   # 最多占树宽比例
dim = 1.0                         # 调低 = 水印感(如 0.5)
crop = "full"                     # "head" 自动裁头肩
fps = 10                          # 动图播放帧率
anchor = "bottom-right"           # 或 "bottom-left"
margin = 1                        # 锚定边保留格数
alpha_min = 40                    # 像素可见阈值(1-255);调大边缘更硬
shrink = "scale"                  # 对话栏压矮树时:"scale" 或 "clip"

[art.sakura]                      # 皮肤级绑定:该皮肤用专属立绘
image = "~/Pictures/miku.png"
```

动图 GIF/APNG 自动播放(帧按窗口尺寸预转换;弹窗打开时暂停)。`[art.<皮肤>]` 子表覆盖全局 `[art]`,每个皮肤可带自己的角色。

`sailor` 皮肤自带**捆绑示例**——作者 AI 生成的原创角色,随仓库以 MIT 分发。你自己的 `[art]`/`[art.sailor]` 设置永远覆盖它。

> 动图必须有**内建 alpha 通道**(精灵表、APNG 或带 alpha 的 PNG 序列)。不透明背景的 GIF(如 Giphy/Tenor 下载的)需要逐帧去背景,会逐帧闪烁,不支持——请从透明源帧开始。

设置菜单里实时开关(`s` → Art 行)。

自制立绘素材:抠图后效果最好。推荐(仅作者侧工具,非运行时依赖):

```bash
pip install rembg && rembg i -m isnet-anime input.jpg output.png
```

**`theme.tcss`** — 存在即自动加载的 Textual CSS;重排布局、边框、高亮、弹窗。TUI 里按 `Ctrl+R` 热重载两个文件。

**背景图**:在终端模拟器里设背景图(如 Windows Terminal 的 `backgroundImage`)并开 `transparent = true`——树直接渲染在你的壁纸上。坏配置不会让程序崩溃;回落默认值并显示警告。

## 环境变量

可选覆盖,harness 数据在非常规位置、或二进制不在 `PATH` 时很有用。完整默认值表见 [docs/CONFIGURATION.zh-CN.md](docs/CONFIGURATION.zh-CN.md#环境变量)。

- `SESSIONTREE_DATA_DIR` — sessiontree 自身状态与配置目录(默认 `~/.config/sessiontree`)
- `SESSIONTREE_CLAUDE_BIN`、`SESSIONTREE_OPENCODE_BIN`、`SESSIONTREE_PI_BIN`、`SESSIONTREE_QODER_BIN`、`SESSIONTREE_MIMOCODE_BIN`、`SESSIONTREE_HERMES_BIN`、`SESSIONTREE_CODEBUDDY_BIN` — 覆盖各 harness 二进制路径(用于恢复/分叉/写真名)
- `SESSIONTREE_CLAUDE_PROJECTS`、`SESSIONTREE_QODER_PROJECTS`、`SESSIONTREE_CODEBUDDY_PROJECTS` — 覆盖 JSONL 项目根目录
- `SESSIONTREE_OPENCODE_DB`、`SESSIONTREE_MIMOCODE_DB`、`SESSIONTREE_HERMES_DB` — 覆盖 SQLite 数据库路径
- `SESSIONTREE_PI_SESSIONS` — 覆盖 pi 的 sessions 目录

## 平台支持

v2 支持 Linux / WSL 上的 Claude Code、Codex、OpenCode、pi、Qoder、Mimocode、Hermes、CodeBuddy 八家 CLI。Claude Code、Qoder、CodeBuddy 读取 JSONL 会话文件;pi 读取 JSONL(文件头部原生谱系);Codex 读取 rollout JSONL(用户提问来自 `event_msg` 记录);DeepSeek(dsh)读取 `~/.dsh` 下的 zstd 压缩 JSONL 会话文件(原生 `parentSession` 谱系,分支可直接还原);OpenCode、Mimocode(OpenCode 家族存储)、Hermes 直接(只读)读 SQLite 数据库,内部子会话(subagent 任务、检查点写入者)会被过滤,树里只显示你自己的会话与 fork。Codex 原生记录 fork 的父会话(`forked_from_id`,`/side` 侧聊同样),因此其 fork 无需额外处理即可嵌套进树,内部子代理线程会被过滤。OpenCode 家族 CLI 不原生记录 fork 谱系(`--fork` 复制历史但不存父链接),sessiontree 对自己 spawn 的 fork(`f` 键)自行记录谱系并嵌套进树;外部 fork 仍以兄弟节点出现。Hermes 用会话内 `/branch` 原生记录谱系,但没有外部 fork 参数,所以 `f` 键显示提示而不 spawn。写真名改名支持 Claude Code、pi、Qoder(tmux 驱动 `-n` resume;WSL 下 Windows 侧 `claude.exe` 可用)与 Hermes(`sessions rename`,写 harness 标题;Hermes 会话内 display name 若已设置,树里优先显示它)。WSL 下自动读取 Windows 侧的 Claude Code 数据;Windows 形态工作目录映射回 WSL 路径;本机不可达的会话目录仍会列出,但拒绝 spawn,而不是在错误目录启动。macOS 未测试。

## 文档

- [上手教程](docs/TUTORIAL.zh-CN.md) — 安装、首次运行、分叉与改名、对话记录浏览器、主题定制、FAQ
- [配置参考](docs/CONFIGURATION.zh-CN.md) — 每个 `config.toml` 键、环境变量、CLI 旗标、键位
- [更新日志](CHANGELOG.zh-CN.md) — 版本历史
- [参与贡献](CONTRIBUTING.zh-CN.md) — 开发环境、运行测试、新增 harness 适配器

英文文档:[README.md](README.md) · [Tutorial](docs/TUTORIAL.md) · [Configuration](docs/CONFIGURATION.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

## License

MIT
