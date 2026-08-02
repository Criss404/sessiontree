# branch-charter v0.1 — 分支纪律 hook 工具包

把「分支议事 → 决议落盘 → 主线读指针」的工作流做成 harness hook,
让"分支讨论完要落一份决议"这条纪律不再依赖人肉记忆或文档口口相传。

**这不是 sessiontree 的 TUI 功能**:纯配套工具,不装则 sessiontree 行为零变化。

## 它做什么

单脚本 `branch_charter_hook.py` 挂在 Qoder 的 UserPromptSubmit hook 上,每条消息触发时:

1. **宪章注入**(每分支一次):检测本会话是分支(transcript 首行 `forkedFrom`,
   `/branch` 与 sessiontree `f` 两路同构)→ 注入分支纪律:议事分支终点 = 决议写入
   目标文件 + 输出 `[分支完结] 决议见 <文件> §N` 指针行;三档出口(正式决议 /
   一行否决 / 显式弃权);代码实验分支忽略。
2. **回流提醒**(每子分支一次):扫描以本会话为母本的直接子分支,发现 `[分支完结]`
   哨兵行 → 提醒"分支 X 已完结,是否读取结论"。

去重状态存于 `~/.config/branch-charter/state.json`(可用 `BRANCH_CHARTER_STATE` 覆盖);
脚本只读 harness 存储,任何异常静默退出,绝不影响会话。

## 安装(项目级,opt-in)

> ⚠️ 只装进你想测试的项目。装全局会覆盖所有项目——包括你已有成熟文档流程的项目。

在目标项目根创建/编辑 `.qoder/settings.json`:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "BRANCH_CHARTER_DOC=docs/DECISIONS.md python3 /path/to/sessiontree/contrib/branch-charter/branch_charter_hook.py",
            "timeout": 15,
            "name": "branch-charter"
          }
        ]
      }
    ]
  }
}
```

- `BRANCH_CHARTER_DOC`:决议落盘目标文件(相对项目根)。项目已有正史/决策文档
  就指向它;没有则保持默认 `docs/DECISIONS.md`,首次落盘时由 agent 自建。
- 首次在该项目启动 qodercli 会弹目录信任确认,信任后 hook 生效(热加载,无需重启)。

## 使用流程

```
主线聊到需要多轮讨论的议题
  → /branch 拉分支(或 sessiontree 里选中主线按 f)
  → 分支里发第一条消息,agent 收到宪章,知道"讨论完要落盘"
  → 议事……收尾时 agent 主动提"要收官落盘吗"
  → 落盘 + 输出 [分支完结] 指针行
  → 回主线随便说句话,收到"分支已完结,是否读取结论"提醒
```

## 自测

```bash
python3 contrib/branch-charter/test_branch_charter.py
```

## 已知局限

- 分支未收官就弃 → 无提醒;对话原文永在,随时可进分支补一句"收官"。
- 只扫直接子分支;孙分支的结论应先回其父。
- 仅 Qoder(注入机制已实测);OpenCode 有 plugin 通道(`session.created` 等事件)
  但其 fork 无原生谱系,判定受限,列入后续版本。
- 宪章为中文;多语言待需求。
