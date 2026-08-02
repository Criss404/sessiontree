[中文](CONTRIBUTING.zh-CN.md) | [English](CONTRIBUTING.md)

# 参与贡献

感谢你愿意帮忙。sessiontree 是个小而轻依赖的项目——TUI 用 Textual,其余全是 Python 标准库。

## 开发环境搭建

```bash
git clone https://github.com/Criss404/sessiontree
cd sessiontree
python3 -m venv .venv
.venv/bin/pip install -e .
```

需要 Python 3.11+。

## 运行测试

测试套件是纯 assert 脚本(不依赖 pytest),在仓库根目录运行:

```bash
.venv/bin/python tests/test_config.py      # 配置加载/合并/回退、皮肤、CLI 旗标
.venv/bin/python tests/test_e2e.py         # 17 组端到端按键场景(Textual pilot)
.venv/bin/python contrib/branch-charter/test_branch_charter.py   # 8 组,自包含
```

用 `pyflakes` 检查:

```bash
.venv/bin/pyflakes sessiontree/ tests/ contrib/
```

测试环境说明:

- `test_config.py` 把 `SESSIONTREE_DATA_DIR` 指到临时目录做配置检查,但少数 TUI 断言会用**合成 Qoder 项目**(`SESSIONTREE_QODER_PROJECTS` 指向临时目录)——纯配置断言在任何机器都能跑,不再依赖开发者的真实会话。
- `test_e2e.py` 大多在临时目录里造合成 harness 存储;你新增的测试组也应如此,保证任何机器可跑。
- 新增 e2e 组必须等整个文件全绿才算完成——各组共享辅助状态。

## 代码结构

- `sessiontree/app.py` — TUI(树界面、弹窗、键位绑定)
- `sessiontree/cli.py` — 命令行入口
- `sessiontree/config.py` — `config.toml` 加载、默认值、皮肤、生成模板
- `sessiontree/state.py` — 别名、归档标记、记住的设置
- `sessiontree/tree.py` — 谱系构建与节点标签
- `sessiontree/rename.py` — tmux 驱动的写真名改名
- `sessiontree/effects.py`、`sessiontree/art.py` — 花瓣与立绘
- `sessiontree/i18n.py` — zh/en 字符串;新增 UI 文本时两种语言都要加
- `sessiontree/adapters/` — 每家 harness 一个模块;`base.py` 定义 `HarnessAdapter`,`jsonl_family.py` 是 JSONL 家族共享(Qoder、Claude Code、CodeBuddy、pi)

## 新增 harness 适配器

1. 从 `sessiontree/adapters/base.py` 开始。存储是 Qoder/Claude Code 形态的 JSONL 就继承 `JsonlFamilyAdapter` 并覆写记录钩子(`_role_of` / `_uid_of` / `_text_of` / `_ts_of`);否则自己写解析(定制 JSONL 参考 `pi.py`,SQLite 参考 `opencode.py`)。
2. 谱系要搞对:`forkedFrom`(或该家存储的原生父字段)决定树;harness 不记录谱系时注册 `supports_fork=False` 语义,交给 sidecar。
3. 实现 `resolve_project`、`slug_for_cwd`、`binary` 与 spawn 路径(`--resume` / `--fork` 参数)。harness 有改名命令就把 `rename` 接进 `app.py` + `rename.py` 的写真名路径。
4. 在 `sessiontree/adapters/__init__.py`(`ADAPTERS`)注册。
5. 在 `tests/test_e2e.py` 加一组合成存储的测试,覆盖扫描、建树、spawn,以及(若支持)改名。
6. 跑全部三个套件 + pyflakes,并用该 harness 的真实会话在真实项目里实测。

## 约定

- 除 `textual` 与 `pillow` 外一律标准库——新的运行时依赖需要充分理由
- 不写"是什么"的注释;只写非显然的"为什么"
- 坏的外部数据绝不能弄崩程序:适配器容忍畸形记录,配置回落默认值并显示警告
- 一次一个逻辑变更,提交信息沿用历史风格(短摘要,可选版本号)
- PR 就绪的标准:测试全绿 + pyflakes 干净

## License

贡献即表示你同意你的贡献按项目的 [MIT license](LICENSE) 授权。
