#!/usr/bin/env python3
"""branch-charter v0.1 — 分支纪律 hook(Qoder UserPromptSubmit)。

一个脚本两件事(REQUIREMENTS §28,事实依据 §28.5 实测):
1. 宪章注入:本会话 transcript 首行含 forkedFrom(= 分支,/branch 与
   sessiontree f 两路同构)且未注入过 → 注入分支纪律宪章。
2. 回流提醒:扫描同项目内以本会话为母本的直接子分支 transcript,发现
   "[分支完结]" 哨兵行且未投递过 → 注入"分支已完结"提醒。

设计约束:纯标准库、只读 harness 存储、任何异常静默退出(绝不弄坏会话);
状态(去重)写在自己的状态文件里,默认 ~/.config/branch-charter/state.json。

配置(hook command 里以环境变量传入):
  BRANCH_CHARTER_DOC    决议落盘目标文件,默认 docs/DECISIONS.md
  BRANCH_CHARTER_STATE  状态文件路径,默认 ~/.config/branch-charter/state.json
"""
import json
import os
import sys
from pathlib import Path

SENTINEL = "[分支完结]"

CHARTER = (
    "【分支纪律】本会话由母会话分叉而来。若本次分支用于议事(讨论方向/方案/调研),"
    "终点必须是\u201c定下来\u201d:把决议写入 {doc}(追加新节,含背景与结论;否决结论也值得记一行,"
    "防未来重议),并在最后输出固定格式指针行:[分支完结] 决议见 {doc} §N。"
    "若讨论未收敛、或结论经用户确认无保留价值,可显式弃权:说明\u201c本分支弃权不落盘\u201d即可结束。"
    "若只是代码实验或临时侧线,忽略本提醒。"
)

REFLOW = (
    "[分支回流] 检测到本会话的分支「{label}」已完结:{pointer}\n"
    "回答用户当前问题之余,请在末尾提醒用户该分支已有结论,问是否读取。"
)


def _first_record(path: Path) -> dict:
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    rec = json.loads(line)
                    return rec if isinstance(rec, dict) else {}
                except json.JSONDecodeError:
                    return {}
    return {}


def _fork_parent(path: Path) -> str | None:
    ff = _first_record(path).get("forkedFrom")
    return ff.get("sessionId") if isinstance(ff, dict) else None


def _text_of(rec: dict) -> str:
    content = (rec.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content
                         if isinstance(b, dict) and b.get("type") == "text")
    return ""


def _scan_child(path: Path) -> tuple[str | None, str | None]:
    """(哨兵指针行, 显示名);哨兵词宽松匹配(§28.4-3),取最后一次出现。"""
    pointer, title = None, None
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if SENTINEL not in line and '"type": "custom-title"' not in line \
                    and '"type": "ai-title"' not in line and '"customTitle"' not in line \
                    and '"aiTitle"' not in line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(rec, dict):
                continue
            if rec.get("type") == "custom-title":
                title = rec.get("customTitle") or title
                continue
            if rec.get("type") == "ai-title":
                title = title or rec.get("aiTitle")
                continue
            text = _text_of(rec)
            if SENTINEL in text:
                for seg in text.splitlines():
                    if SENTINEL in seg:
                        pointer = seg.strip()[:200]
    return pointer, title


def _load_state(path: Path) -> dict:
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        state = {}
    state.setdefault("chartered", [])
    state.setdefault("delivered", [])
    state.setdefault("child_cache", {})
    return state


def _save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def main() -> None:
    payload = json.loads(sys.stdin.read())
    session_id = payload.get("session_id")
    transcript = payload.get("transcript_path")
    if not session_id or not transcript:
        return
    transcript = Path(transcript)
    if not transcript.is_file():
        return
    doc = os.environ.get("BRANCH_CHARTER_DOC") or "docs/DECISIONS.md"
    state_path = Path(os.environ.get("BRANCH_CHARTER_STATE")
                      or Path.home() / ".config" / "branch-charter" / "state.json").expanduser()
    state = _load_state(state_path)
    dirty = False
    parts: list[str] = []

    # 1. charter: fork session, once
    if session_id not in state["chartered"] and _fork_parent(transcript):
        parts.append(CHARTER.format(doc=doc))
        state["chartered"].append(session_id)
        dirty = True

    # 2. reflow: direct children carrying the sentinel, once per child
    for path in transcript.parent.glob("*.jsonl"):
        child_id = path.stem
        if child_id == session_id or child_id in state["delivered"]:
            continue
        if _fork_parent(path) != session_id:
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        cache = state["child_cache"].get(child_id)
        if cache and cache.get("mtime") == mtime and not cache.get("sentinel"):
            continue  # unchanged since last scan and had no sentinel
        pointer, title = _scan_child(path)
        state["child_cache"][child_id] = {"mtime": mtime, "sentinel": bool(pointer)}
        dirty = True
        if pointer:
            parts.append(REFLOW.format(label=title or child_id[:8], pointer=pointer))
            state["delivered"].append(child_id)

    if dirty:
        _save_state(state_path, state)
    if parts:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": "\n\n".join(parts),
        }, "suppressOutput": True}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(0)  # a broken hook must never break the session
