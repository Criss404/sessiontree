#!/usr/bin/env python3
"""branch-charter 自测:伪 transcript 断言注入判定/哨兵命中/去重(REQUIREMENTS §28-Q5)。"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
HOOK = HERE / "branch_charter_hook.py"
TMP = Path("/tmp/branch-charter-test")
PROJ = TMP / "projects" / "-tmp-demo"
STATE = TMP / "state.json"


def run_hook(session_id: str, extra_env=None) -> dict:
    payload = {"session_id": session_id, "transcript_path": str(PROJ / f"{session_id}.jsonl"),
               "hook_event_name": "UserPromptSubmit", "prompt": "hi"}
    env = dict(os.environ, BRANCH_CHARTER_STATE=str(STATE), BRANCH_CHARTER_DOC="docs/DECISIONS.md")
    env.update(extra_env or {})
    proc = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload),
                          capture_output=True, text=True, env=env, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


def ctx(out: dict) -> str:
    return out.get("hookSpecificOutput", {}).get("additionalContext", "")


def write(sid: str, recs: list) -> None:
    (PROJ / f"{sid}.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n", encoding="utf-8")


def msg(sid: str, role: str, text: str, fork=None) -> dict:
    rec = {"type": role, "sessionId": sid, "uuid": f"u-{time.time_ns()}",
           "message": {"role": role, "content": text}}
    if fork:
        rec["forkedFrom"] = {"sessionId": fork, "messageUuid": "m-1"}
    return rec


shutil.rmtree(TMP, ignore_errors=True)
PROJ.mkdir(parents=True)

MAIN, BR, ORPHAN = "main-1111", "branch-2222", "plain-3333"
write(MAIN, [msg(MAIN, "user", "主线第一问")])
write(BR, [msg(BR, "user", "分支第一问", fork=MAIN)])
write(ORPHAN, [msg(ORPHAN, "user", "普通会话")])

# 1. 分支会话首条消息 → 注入宪章(含目标文件与哨兵格式)
out = ctx(run_hook(BR))
assert "【分支纪律】" in out and "docs/DECISIONS.md" in out and "[分支完结]" in out, out
print("charter inject OK")

# 2. 同分支再次触发 → 去重,不再注入
assert ctx(run_hook(BR)) == "", "宪章应只注入一次"
print("charter dedup OK")

# 3. 非分支会话 → 零打扰
assert ctx(run_hook(ORPHAN)) == "", "非分支不得注入"
print("non-fork silence OK")

# 4. 子分支无哨兵 → 主线无回流提醒
assert "[分支回流]" not in ctx(run_hook(MAIN)), "无哨兵不得提醒"
print("no-sentinel silence OK")

# 5. 子分支写入哨兵行(带标题)→ 主线注入回流提醒,含指针与标题
with (PROJ / f"{BR}.jsonl").open("a", encoding="utf-8") as fh:
    fh.write(json.dumps({"type": "custom-title", "sessionId": BR, "customTitle": "数据库选型分支"},
                        ensure_ascii=False) + "\n")
    fh.write(json.dumps(msg(BR, "assistant", "讨论完毕。\n[分支完结] 决议见 docs/DECISIONS.md §2"),
                        ensure_ascii=False) + "\n")
out = ctx(run_hook(MAIN))
assert "[分支回流]" in out and "数据库选型分支" in out and "§2" in out, out
print("reflow inject OK")

# 6. 回流去重:再次触发不重复提醒
assert ctx(run_hook(MAIN)) == "", "回流应只提醒一次"
print("reflow dedup OK")

# 7. 坏数据容忍:transcript 混入坏行、payload 缺字段都不崩
with (PROJ / f"{MAIN}.jsonl").open("a", encoding="utf-8") as fh:
    fh.write("{broken json\n")
assert ctx(run_hook(MAIN)) == ""
proc = subprocess.run([sys.executable, str(HOOK)], input="{}", capture_output=True, text=True,
                      env=dict(os.environ, BRANCH_CHARTER_STATE=str(STATE)), timeout=30)
assert proc.returncode == 0 and proc.stdout.strip() == ""
print("bad-data tolerance OK")

# 8. mtime 缓存:无哨兵子分支未变化时不重扫(state 内有缓存记录)
state = json.loads(STATE.read_text(encoding="utf-8"))
assert BR in state["delivered"] and BR in state["chartered"], state
print("state bookkeeping OK")

print("ALL BRANCH-CHARTER TESTS PASSED")
