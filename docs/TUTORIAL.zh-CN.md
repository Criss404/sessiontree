# sessiontree 上手教程

CLI agent harness(承载 agent 的运行环境/CLI)把分叉会话存成扁平的会话列表——`/resume` 显示的是无差别的选择器。sessiontree 从原生会话数据重建 fork(分叉)谱系,给你一棵可导航的树。

## 安装

```bash
pip install git+https://github.com/Criss404/sessiontree
```

需要 Python 3.11+。开发安装见 [README](../README.zh-CN.md#安装);想调整任何东西时再看[配置参考](CONFIGURATION.zh-CN.md)。

## 首次运行

```bash
cd your-project
sessiontree
```

自动探测已安装的 harness(存在会话数据即视为已安装);树打开当前项目(取最近活跃的那家)。你会看到类似:

```
 sessiontree — my-project [Claude Code]
 ├─ RAG knowledge base          (32 msgs, 2h ago)
 │   ├─ Embedding concepts        (8 msgs, 1h ago)
 │   │   └─ LangGraph vs LangChain ● (5 msgs, just now)
 │   └─ Chroma selection          (3 msgs, yesterday)
 └─ WeChat mini-app debugging    (17 msgs, 3d ago)
```

- 节点标签按 **你的别名 → 原生会话标题 → AI 标题 → 首条用户消息** 的优先级取
- `●` 标记活跃窗口内写过数据的会话;`⚡断链` 标记孤儿(父文件缺失);`📦` 标记已归档
- 头部显示当前 harness;footer 显示常用键——按 `?` 看完整键位

## 核心操作

| 想… | 操作 |
|---|---|
| 打开会话 | 高亮它,`Enter`(双开活跃会话前有软警告) |
| 开分支 | `f`——输入名称(可选,存为别名)或直接 `Enter` 跳过 |
| 改节点名 | `r`——默认别名;`↑`/`↓` 在 Claude Code / pi / Qoder / Hermes 上切换"写真名" |
| 切项目或 harness | `p`——Tab 分页选择器,每家 harness 一页 |
| 过滤树 | `/` 输入(Esc 清除) |
| 归档 | `h` 归档,`u` 取消归档,`v` 切换已归档可见 |
| 换外观与语言 | `s`——皮肤、zh/en、特效、立绘 |
| 找回以前聊过的内容 | `g`——输入即搜当前项目全部会话的提问;Enter 打开会话 |
| 一览无余 | `sessiontree --print`(文本树,不进 TUI) |

### 写真名改名

Claude Code、pi、Qoder 可以在隐藏 tmux 会话里用 harness 自己的 `-n` 参数恢复会话以写入真名;Hermes 用原生 `sessions rename`。名字由 harness 自己写,成功以它的存储为准、之后才清你的别名;失败则什么都不改。活跃会话与不支持的 harness(OpenCode、Mimocode、CodeBuddy)该选项灰显并显示原因。

## 对话记录浏览器

`Tab` 把底部面板展开成可滚动列表,显示高亮会话里你发过的每条 prompt 全文(AI 回复有意排除——用户 prompt 是各家 harness 之间最稳定的字段)。

- `↑`/`↓` 逐条移动,`PgUp`/`PgDn`/`Home`/`End` 跳转
- `/` 搜索你的 prompt,`n`/`N` 循环匹配
- `Enter` 恢复会话(harness CLI 无法定位到某条 turn,所以总是从末尾打开)
- `Tab` 收起;`Esc` 也收起(有搜索词时先清词)

面板压矮树时,立绘等比缩小(设 `[art] shrink = "clip"` 可保持原大)。

## 60 秒主题定制

```bash
sessiontree --init-config    # 生成带注释的 config.toml + theme.tcss
```

1. **皮肤** — 按 `s`,循环 `default` → `sakura` 🌸 → `penguin` 🐧 → `sailor` ⚓。每个绑定一整套主题,弹窗也会换肤。
2. **花瓣特效** — sakura/penguin/sailor 默认开启。在 `[effects]` 强制开关或调速度/密度;慢终端或 SSH 卡顿时调低 `fps`。
3. **立绘** — 把 `[art] image` 指向透明 PNG(或动图 GIF/APNG),以四分块字符画渲染进树背景。`sailor` 自带捆绑示例可以直接看效果。自制素材先抠图(如 `rembg i -m isnet-anime input.jpg output.png`);动图必须有内建 alpha 通道。
4. **`theme.tcss`** — Textual CSS,存在即自动加载。改完按 `Ctrl+R` 热重载。
5. **透明模式** — 在终端模拟器里设背景图,开 `[ui] transparent = true`;树直接渲染在你的壁纸上。

坏配置不会让程序崩溃——回落默认值并显示警告。

## 小贴士

- **多 harness** — `sessiontree opencode` 单次限定一家;`config.toml` 里 `[harness] enabled = ["claude", "codex"]` 永久限制自动探测。树头部显示当前数据源。
- **非常规位置** — 每家的路径都能用 `SESSIONTREE_*` 变量覆盖(见[环境变量](CONFIGURATION.zh-CN.md#环境变量))。
- **WSL** — 自动读取 Windows 侧的 Claude Code 数据;本机不可达的会话目录仍会列出,但拒绝 spawn,而不是在错误目录启动。`claude.exe` 在 WSL 下可用于写真名改名。
- **归档** — `h` 收起一条会话;`--all` 在隐藏时也显示归档项。

## FAQ

**会修改我的会话吗?** 不会——默认只读存储。唯一例外是显式开启的"写真名"改名模式,它驱动 harness 自己的改名机制,并且先校验成功才清别名。

**某家 harness 的树是空的。** 要么这家在本项目没有会话数据,要么自动探测没识别——试试 `sessiontree <harness> --print` 看这家单独报告什么,并检查[环境变量](CONFIGURATION.zh-CN.md#环境变量)里的路径覆盖。

**为什么 OpenCode 家族的 fork 显示为兄弟而不是嵌套?** OpenCode 和 Mimocode 分叉时不记录父链接。sessiontree 自己 spawn 的 fork(`f`)会用自己的 sidecar 记录谱系并嵌套;外部 fork 仍会显示,只是平铺。

**Hermes 上按 `f` 只显示提示?** Hermes 用会话内 `/branch` 记录谱系,没有外部 fork 参数,所以 sessiontree 无法驱动——请在会话内用 `/branch`。

**SSH 上特效很卡。** 调低 `[effects] fps`(只影响平滑度),或 `enabled = "off"`。

**立绘不显示。** 检查 `[art] image` 指向的文件带 alpha 通道(透明 PNG,或由透明帧构成的 APNG/GIF——Giphy/Tenor 那种不透明 GIF 不行)。

**收到活跃会话警告。** 该会话正在另一个终端运行;再进一次虽然允许,但通常不是你想要的。`●` 标记哪些是热的。

**支持 macOS 吗?** 未测试——支持平台是 Linux 和 WSL。

## 下一步

- [配置参考](CONFIGURATION.zh-CN.md) — 每个键、变量、旗标、键位
- [更新日志](../CHANGELOG.zh-CN.md) — 各版本变化
- [参与贡献](../CONTRIBUTING.zh-CN.md) — 搭建开发环境、新增 harness 适配器
