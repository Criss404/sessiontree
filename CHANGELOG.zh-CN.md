# 更新日志

sessiontree 的所有重要变更。版本号跟随 `pyproject.toml`;`contrib/` 工具包独立版本。

## [2.10.0] — 2026-08-02

- **Agent 分析面板** — 选中会话/分支按 `a`:右侧对话面板,由所选 harness 自己的 CLI 回答分支情况(做了什么/关键决策/未完成事项)。多轮历史拼接进每次 prompt;问答在隔离工作区运行,产生的会话不污染你的树;Esc 取消。`Ctrl+S` 把最近一次回答存为草稿,或追加(带"AI 草稿,待确认"标注)到你用内置浏览器选择的文件;最近目标按项目记忆。文件型存储的 harness(Qoder、Claude Code、CodeBuddy、pi、Codex)支持;SQLite 型(OpenCode、Mimocode、Hermes)显示提示。新增 `[agent]` 配置节(prompt 模板/timeout/草稿目录)与 `[ui] agent_width`。

## [2.9.0] — 2026-08-02

- **Codex 适配器** — 新 harness:OpenAI Codex CLI,读取 `~/.codex/sessions` 下的 rollout JSONL(用户提问来自 `event_msg` 记录;`codex resume` / `codex fork` 子命令;项目按会话头部记录的 cwd 分组)。Codex 不存原生父链接,fork 谱系由 sidecar 层记录。支持面现为 8 家:Claude Code、Codex、OpenCode、pi、Qoder、Mimocode、Hermes、CodeBuddy。
- **规范排列顺序** — 注册表、`p` 选择器、CLI 选项、配置模板与全部文档改为按市场占有率排序(Claude Code、Codex、OpenCode、pi、Qoder 前五),不再是 Qoder 开头。
- **项目选择器提速** — 按 `p` 打开不再因扫描项目而卡住:扫描移到后台线程,计数就绪即显示(此前首次切到大 harness 页面会阻塞 UI 一秒以上)。
- **`s` 与 `/` 常显** — 设置与过滤键加入 footer(Tab / f / r / / / p / s / ? / q),其余仍在 `?` 帮助弹窗。
- **状态行** — 树底新增一行上下文信息(harness · 项目 · 会话数 · 归档数 · 当前过滤词),reload/归档/过滤后自动刷新。
- **圆角边框与主题滚动条** — 弹窗改用圆角边框(╭╮╰╯),滚动条跟随当前皮肤的强调色,不再用框架默认色。

## [2.8.1] — 2026-08-01

- **搜索弹窗导航** — `g` 弹窗内 `Tab` 循环 输入框 → 结果 → 预览;预览区聚焦后可滚动长文(↑/↓、PgUp/PgDn),每一步焦点都有选中框提示,`Enter` 从预览直接恢复高亮命中(不再泄漏到树界面)。
- **搜索范围改为当前工作区** — `g` 只搜当前项目(工作区)的会话(此前覆盖该 harness 的全部项目);跨项目搜索列为后续可选项。

## [2.8.0] — 2026-08-01

- **跨 session 全文搜索** — 按 `g` 搜索当前 harness 全部项目的所有用户提问。输入即搜(大小写不敏感子串,与对话记录栏同口径),结果按时间倒序,每行显示项目、会话标签、时间与高亮片段;Enter 直接进入该会话(活跃会话确认保护生效)。内存索引懒构建 + mtime 增量重扫 + 启动预热,首次搜索即秒开;只索引用户提问,与对话栏口径一致。结果上限 200 条并提示「还有 N 条」。
- **命令面板改为开关** — 框架的 `Ctrl+P` 命令面板默认关闭;可在设置菜单(`s` → 命令面板)开启,选择会被记住。

## [2.7.0] — 2026-07-31

UX 改良批:

- **`?` 帮助弹窗** — 完整键位参考弹窗(`?` / `Esc` / `q` 关闭);footer 只显示常用键(Tab / f / r / p / ? / q),其余收进弹窗
- **Esc 关闭对话记录栏** — 有搜索词先清词,无则收起面板(镜像 Tab)
- **项目选择器间距** — 行距改善
- **分叉前命名** — 按 `f` 先询问分支名(可选别名;Enter / Esc 跳过)再 spawn;退出分支后把名字套到精确识别出的新会话上,无唯一新会话时静默丢弃
- contrib:**branch-charter v0.1** 分支纪律 hook 工具包(见 `contrib/branch-charter/README.md`)

## [2.6.0] — 2026-07-31

- **写真名改名** — 改名弹窗新增可选的"写真名"模式:Qoder、Claude Code、pi 通过隐藏 tmux 驱动的 `-n` resume(需要 tmux;否则灰显并显示原因),Hermes 用原生 `sessions rename`。名字由 harness 自己写——绝不手改存储;成功以 harness 存储为准后才清别名;超时或失败则什么都不改

## [2.5.0] — 2026-07-30/31

- **pi 适配器**(定制 JSONL 存储,原生 fork 谱系 `header.parentSession`,spawn 用 `--session` / `--fork`)
- 审查修复:各适配器坏数据防护、pi 谱系回退、会话去重、配置数值类型错误回退(坏值按键回退默认而非崩溃)、`--project` 未知 slug 报错退出、CLI 消息 i18n 化

## [2.4.0] — 2026-07-30

- **CodeBuddy 适配器**(Qoder / Claude Code 家族 JSONL,只读);sessiontree 内 fork 有 sidecar 谱系,外部 fork 平铺

## [2.3.0] — 2026-07-30

- **Hermes 适配器**(SQLite `state.db`,只读);原生会话内 `/branch` 谱系;`f` 显示提示而不 spawn(Hermes 无外部 fork 参数)

## [2.2.0] — 2026-07-30

- **Sidecar fork 谱系** — 对无谱系的 harness(OpenCode 家族,`--fork` 复制历史但不存父链接),sessiontree 对自己 spawn 的 fork 自行记录谱系并嵌套进树

## [2.1.0] — 2026-07-30

- **Mimocode 适配器**(OpenCode 家族 SQLite)

## [2.0.0] — 2026-07-30

- **适配器层 + Claude Code 支持** — 统一多 harness 入口
- **OpenCode 适配器**(SQLite,只读)
- **Tab 分页项目选择器** — 每家 harness 一页,不再一长串
- 选择器打开时项目扫描缓存

## [1.x] — 2026-07-27/28

初始版本(至 1.7.1),仅 Qoder:

- **1.2.1** — CLI agent 会话 fork 谱系树 TUI
- 方向键折叠/展开不跳光标;语言切换即时生效
- 手动折叠状态跨树重载保留;光标复位与归档节点突出修复
- 设置打磨:Enter 应用语言、子窗口皮肤主题、双归档标记
- **1.3–1.5** — 视觉皮肤系统:花瓣背景特效、立绘(四分块渲染)、sakura / penguin / sailor 皮肤,sailor 自带捆绑示例立绘
- **1.7 / 1.7.1** — 对话记录浏览器:Tab 展开底部面板浏览你的 prompt;过滤与面板状态修复
