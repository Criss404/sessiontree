"""Headless end-to-end tests on synthetic session data (pytest + pytest-asyncio not required; run with python)."""
from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from pathlib import Path

os.environ.setdefault("SESSIONTREE_DATA_DIR", "/tmp/sessiontree-test-state")
os.environ.setdefault("SESSIONTREE_SUMMARIES", "0")  # summary lazy-generation off for other groups
os.makedirs("/tmp/sessiontree-test-bin", exist_ok=True)
FAKE = Path("/tmp/sessiontree-test-bin/fakeqoder")
FAKE.write_text('#!/bin/sh\necho "$@" > /tmp/sessiontree-test-args\necho "cwd=$(pwd)" >> /tmp/sessiontree-test-args\n')
FAKE.chmod(0o755)
os.environ["SESSIONTREE_QODER_BIN"] = str(FAKE)

import sessiontree.adapters.qoder as P  # noqa: E402

P.QODER_BIN = str(FAKE)

from sessiontree.app import ConfirmScreen, SessionTreeApp  # noqa: E402
from sessiontree.state import State  # noqa: E402
from textual.widgets import Tree  # noqa: E402

PROJ_ROOT = Path("/tmp/sessiontree-test-proj")
PROJ = PROJ_ROOT / "-tmp-demo"
CWD = Path("/tmp/sessiontree-demo-cwd")


def make_session(sid: str, forked: str | None = None, title: str | None = None) -> None:
    recs = []
    user = {
        "type": "user",
        "uuid": str(uuid.uuid4()),
        "timestamp": "2026-07-28T10:00:00.000Z",
        "sessionId": sid,
        "message": {"role": "user", "content": f"关于{title}的问题"},
        "cwd": str(CWD),
    }
    if forked:
        user["forkedFrom"] = {"sessionId": forked, "messageUuid": str(uuid.uuid4())}
    recs.append(user)
    if title:
        recs.append({"type": "ai-title", "sessionId": sid, "aiTitle": title})
    (PROJ / f"{sid}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs))


def setup() -> tuple[str, str, str]:
    import shutil

    shutil.rmtree(PROJ_ROOT, ignore_errors=True)
    shutil.rmtree(os.environ["SESSIONTREE_DATA_DIR"], ignore_errors=True)
    PROJ.mkdir(parents=True)
    CWD.mkdir(parents=True, exist_ok=True)
    a, b, c = "aaaaaaaa-a", "bbbbbbbb-b", "cccccccc-c"
    make_session(a, title="主线RAG")
    make_session(b, forked=a, title="侧枝Embedding")
    make_session(c, forked="xxxxxxxx-x", title="孤儿分支")
    old = time.time() - 3600
    os.utime(PROJ / f"{a}.jsonl", (old, old))
    os.utime(PROJ / f"{c}.jsonl", (old, old))
    P.QODER_PROJECTS = PROJ_ROOT
    return a, b, c


def find(node, key):
    for ch in node.children:
        if key in str(ch.label):
            return ch
        hit = find(ch, key)
        if hit:
            return hit
    return None


def _cwd_ok(args: str, cwd: Path) -> bool:
    # macOS /tmp is a symlink to /private/tmp: the fake harness records the
    # physical cwd, so accept the resolved form as well as the literal one
    return f"cwd={cwd}" in args or f"cwd={cwd.resolve()}" in args


async def run_all() -> None:
    a, b, c = setup()
    app = SessionTreeApp(project_dir=PROJ, state=State())
    async with app.run_test(size=(120, 40)) as pilot:
        tree = app.query_one("#tree", Tree)
        labels = [str(n.label) for n in tree.root.children]
        assert len(tree.root.children) == 2, labels
        assert any("断链" in x for x in labels), "orphan mark missing"
        nb = find(tree.root, "侧枝Embedding")
        assert nb is not None and "●" in str(nb.label), "active mark missing"

        # mouse click only highlights; it must never enter a session
        Path("/tmp/sessiontree-test-args").write_text("")
        na = find(tree.root, "主线RAG")
        tree.move_cursor(find(tree.root, "孤儿分支"))
        await pilot.pause()
        await pilot.click(Tree, offset=(8, 0))  # line 0 = 主线RAG label
        await pilot.pause(0.3)
        assert tree.cursor_node is na, f"点击应移动光标: {tree.cursor_node}"
        assert len(app.screen_stack) == 1, "点击不应弹出确认窗"
        assert Path("/tmp/sessiontree-test-args").read_text() == "", "点击不应进入 session"

        # soft-block on active session, then confirm
        tree.move_cursor(nb)
        await pilot.press("enter")
        await pilot.pause()
        assert isinstance(app.screen, ConfirmScreen)
        await pilot.press("y")
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-test-args").read_text()
        assert f"--resume {b}" in args and _cwd_ok(args, CWD)

        # fork from inactive parent: no confirm dialog
        na = find(tree.root, "主线RAG")
        tree.move_cursor(na)
        await pilot.press("f")
        await pilot.pause()
        await pilot.press("enter")  # skip fork naming
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-test-args").read_text()
        assert f"--resume {a}" in args and "--fork-session" in args

        # filter keeps ancestor path
        await pilot.press("slash")
        for ch in "Embedding":
            await pilot.press(ch)
        await pilot.press("enter")
        await pilot.pause()
        assert len(tree.root.children) == 1
        await pilot.press("escape")
        await pilot.pause()
        assert len(tree.root.children) == 2

        # rename persists
        app.state.set_alias(a, "别名A")
        app.reload()
        await pilot.pause()
        assert find(tree.root, "别名A") is not None

        # archive hides, v reveals, u undoes
        tree.move_cursor(find(tree.root, "孤儿分支"))
        await pilot.press("h")
        await pilot.pause()
        assert State().archived(c)
        assert len(tree.root.children) == 1
        await pilot.press("v")
        await pilot.pause()
        assert len(tree.root.children) == 2
        await pilot.press("v")
        await pilot.pause()
        assert len(tree.root.children) == 1
        # u anywhere undoes the last archive even though node is hidden
        await pilot.press("u")
        await pilot.pause()
        assert not State().archived(c)
        assert len(tree.root.children) == 2
        # archive again, then unarchive directly on the node inside v-view
        tree.move_cursor(find(tree.root, "孤儿分支"))
        await pilot.press("h")
        await pilot.pause()
        await pilot.press("v")
        await pilot.pause()
        tree.move_cursor(find(tree.root, "孤儿分支"))
        await pilot.press("u")
        await pilot.pause()
        assert not State().archived(c)
        # left collapses, right expands; no cursor jumps
        na = find(tree.root, "别名A")
        tree.move_cursor(na)
        await pilot.press("left")
        await pilot.pause()
        assert not na.is_expanded, "左键应收起分支"
        assert tree.cursor_node is na, "收起后光标不应移动"
        await pilot.press("right")
        await pilot.pause()
        assert na.is_expanded, "右键应展开分支"
        await pilot.press("right")
        await pilot.pause()
        assert tree.cursor_node is na, "已展开时右键不应移动光标"
        # collapse state survives reloads (v toggles rebuild the tree)
        await pilot.press("left")
        await pilot.pause()
        await pilot.press("v")
        await pilot.pause()
        await pilot.press("v")
        await pilot.pause()
        na2 = find(tree.root, "别名A")
        assert na2 is not None and not na2.is_expanded, "收起状态应在 reload 后保持"
        tree.move_cursor(na2)
        await pilot.press("right")
        await pilot.pause()
        await pilot.press("v")
        await pilot.pause()
        await pilot.press("v")
        await pilot.pause()
        na3 = find(tree.root, "别名A")
        assert na3 is not None and na3.is_expanded, "重新展开也应在 reload 后保持"
    print("ALL TESTS PASSED")


async def run_petals() -> None:
    import random

    setup()
    st = State()
    st.set_skin("sakura")
    app = SessionTreeApp(project_dir=PROJ, state=st, petal_rng=random.Random(42))
    async with app.run_test(size=(120, 40)) as pilot:
        tree = app.query_one("#tree", Tree)
        assert tree.petal_field is not None, "sakura 下动效应启用"
        field = tree.petal_field
        app._petal_timer.stop()  # drive frames manually for determinism
        for _ in range(30):
            app._tick_petals()
        await pilot.pause()
        assert field.petals, "应有花瓣存在"
        hits = 0
        for p in field.petals:
            if int(p.y) >= tree.size.height:
                continue
            cell = tree.render_line(int(p.y)).crop(p.x, p.x + p.width).text
            if cell == p.char:
                hits += 1
        assert hits > 0, "至少应有花瓣被渲染进空白格"
        texts = [tree.render_line(y).text for y in range(tree.size.height)]
        for label in ("主线RAG", "侧枝Embedding", "孤儿分支"):
            assert any(label in t for t in texts), f"标签 {label} 被花瓣破坏"
        # modal pauses ticking
        await pilot.press("s")
        await pilot.pause()
        ok_label = app.screen.query_one("#opt-ok")
        assert getattr(ok_label.content, "plain", "") == "[ 确定 ]", "确定按钮文字被 markup 吞掉"
        frame = field.frame
        app._tick_petals()
        assert field.frame == frame, "弹窗打开时应暂停"
        await pilot.press("escape")
        await pilot.pause()
        app._tick_petals()
        assert field.frame == frame + 1, "关闭弹窗后应恢复"
        # settings: effects row cycles live and persists to state.json
        await pilot.press("s")
        await pilot.pause()
        await pilot.press("down")
        await pilot.press("down")  # skin -> lang -> effects
        await pilot.press("right")
        await pilot.pause()
        assert State().effects() == "on", "动效模式未持久化"
        await pilot.press("right")
        await pilot.pause()
        assert State().effects() == "off"
        assert tree.petal_field is None, "off 应立即关闭动效"
        await pilot.press("right")
        await pilot.pause()
        assert State().effects() == "auto"
        assert tree.petal_field is not None, "auto+sakura 应恢复动效"
        # bottom [back] row closes without applying pending language
        await pilot.press("down")
        await pilot.press("down")
        await pilot.press("down")
        await pilot.press("down")
        await pilot.press("down")  # effects -> art -> palette -> summary -> ok -> back
        await pilot.press("enter")
        await pilot.pause()
        assert len(app.screen_stack) == 1, "返回应关闭设置窗"
        assert not app.restart
        # [ok] row applies pending language
        await pilot.press("s")
        await pilot.pause()
        await pilot.press("down")
        await pilot.press("right")  # lang pending -> en
        await pilot.press("down")
        await pilot.press("down")
        await pilot.press("down")
        await pilot.press("down")
        await pilot.press("down")  # effects -> art -> palette -> summary -> ok
        await pilot.press("enter")
        await pilot.pause()
    assert app.restart and app.reopen_settings, "确定应提交语言并请求重启"
    assert State().lang() == "en"
    from sessiontree import i18n as _i18n
    _i18n.set_lang("zh")
    # default skin: effects off under auto
    st.set_skin("default")
    app2 = SessionTreeApp(project_dir=PROJ, state=State())
    async with app2.run_test(size=(120, 40)):
        tree2 = app2.query_one("#tree", Tree)
        assert tree2.petal_field is None, "default 皮肤 auto 下不应有动效"
    print("PETAL TESTS PASSED")


def write_config(text: str) -> None:
    d = Path(os.environ["SESSIONTREE_DATA_DIR"])
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.toml").write_text(text, encoding="utf-8")


def make_art_png(path: str) -> None:
    from PIL import Image as PILImage

    img = PILImage.new("RGBA", (40, 160), (0, 0, 0, 0))
    for y in range(160):
        for x in range(40):
            img.putpixel((x, y), (0, 0, 255, 255) if y < 54 else (255, 0, 0, 255))
    img.save(path)


async def run_art() -> None:
    setup()
    png = "/tmp/sessiontree-test-art.png"
    make_art_png(png)
    st = State()
    st.set_skin("sakura")  # petals on, to prove they avoid the art
    write_config(f'[art]\nimage = "{png}"\n')
    app = SessionTreeApp(project_dir=PROJ, state=State())
    async with app.run_test(size=(120, 40)) as pilot:
        tree = app.query_one("#tree", Tree)
        assert tree.art_field is not None, "配置 image 后立绘应启用"
        assert app._art_timer is None, "静态图不应启动动画 timer"
        await pilot.pause()
        field = tree.art_field
        h = tree.size.height
        field.fit(tree.size.width, h)
        assert field.grid, "立绘网格不应为空"
        # aspect: cols ≈ rows*2*W/H (W=40 H=160)
        assert abs(field.cols - field.rows * 2 * 40 / 160) <= 2, (field.cols, field.rows)
        # bottom row renders quadrant blocks at the anchored position
        # (solid cells split into fg/bg pairs, e.g. ▄ with same fg+bg)
        bottom = tree.render_line(h - 1).text
        assert any(c in bottom for c in "▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"), f"底行应有立绘块: {bottom!r}"
        # labels intact
        texts = [tree.render_line(y).text for y in range(h)]
        for label in ("主线RAG", "侧枝Embedding", "孤儿分支"):
            assert any(label in t for t in texts), f"标签 {label} 被立绘破坏"
        # petals avoid the art: art cells stable across ticks
        app._petal_timer.stop()
        art_zone_start = tree.size.width - field.cols - 1
        art_zone_end = tree.size.width - 1  # exclude the right margin col
        before = tree.render_line(h - 2).crop(art_zone_start, art_zone_end).text
        for _ in range(20):
            app._tick_petals()
        after = tree.render_line(h - 2).crop(art_zone_start, art_zone_end).text
        assert before == after, "花瓣不应打洞立绘区"
        # settings row toggles art off/on with persistence
        await pilot.press("s")
        await pilot.pause()
        for _ in range(3):
            await pilot.press("down")  # skin -> lang -> effects -> art
        await pilot.press("right")
        await pilot.pause()
        assert State().art() == "off" and tree.art_field is None, "立绘 off 未生效"
        await pilot.press("right")
        await pilot.pause()
        assert State().art() == "on" and tree.art_field is not None, "立绘 on 未恢复"
        await pilot.press("escape")
        await pilot.pause()
    # max_width clamps columns
    write_config(f'[art]\nimage = "{png}"\nmax_width = 0.1\n')
    app2 = SessionTreeApp(project_dir=PROJ, state=State())
    async with app2.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        f2 = app2.query_one("#tree", Tree).art_field
        assert f2 is not None and f2.cols <= 12, f"max_width 未钳制: {f2.cols}"
    # margin shifts the art away from the anchored edge
    write_config(f'[art]\nimage = "{png}"\nmargin = 8\n')
    app_m = SessionTreeApp(project_dir=PROJ, state=State())
    async with app_m.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        tree_m = app_m.query_one("#tree", Tree)
        fm = tree_m.art_field
        assert fm is not None and fm.margin == 8
        w, h = tree_m.size.width, tree_m.size.height
        quads = "▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"
        strip = tree_m.render_line(h - 1)
        assert strip.crop(w - 9, w - 8).text in quads, "立绘最右列应在 margin 左侧一格"
        assert not any(c in quads for c in strip.crop(w - 8, w).text), "margin 区不应有立绘"
    # bottom-left anchor puts the art at the left edge
    write_config(f'[art]\nimage = "{png}"\nanchor = "bottom-left"\nmargin = 2\n')
    app_l = SessionTreeApp(project_dir=PROJ, state=State())
    async with app_l.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        tree_l = app_l.query_one("#tree", Tree)
        fl = tree_l.art_field
        h = tree_l.size.height
        strip = tree_l.render_line(h - 1)
        quads = "▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"
        assert strip.crop(2, 3).text in quads, "bottom-left 锚点立绘应从第 margin 格开始"
        assert not any(c in quads for c in strip.crop(0, 2).text), "左 margin 区不应有立绘"
        assert not any(c in quads for c in strip.crop(2 + fl.cols, tree_l.size.width).text), "立绘不应出现在左锚区右侧"
    # dim halves colors
    write_config(f'[art]\nimage = "{png}"\ndim = 0.5\n')
    app3 = SessionTreeApp(project_dir=PROJ, state=State())
    async with app3.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        f3 = app3.query_one("#tree", Tree).art_field
        f3.fit(100, 38)
        cell_style = next(iter(f3.grid.values()))[0][2]
        trip = cell_style.color.triplet
        assert max(trip.red, trip.green, trip.blue) <= 130, f"dim 未生效: {trip}"
    # missing file -> silently disabled
    write_config('[art]\nimage = "/nonexistent/x.png"\n')
    app4 = SessionTreeApp(project_dir=PROJ, state=State())
    async with app4.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app4.query_one("#tree", Tree).art_field is None, "坏路径应关闭立绘"
    Path(os.environ["SESSIONTREE_DATA_DIR"], "config.toml").unlink()
    print("ART TESTS PASSED")


def append_turns(sid: str, texts: list[str]) -> None:
    recs = []
    for i, txt in enumerate(texts):
        recs.append({
            "type": "user", "uuid": f"extra-{i}", "timestamp": f"2026-07-28T11:0{i}:00.000Z",
            "sessionId": sid, "message": {"role": "user", "content": txt}, "cwd": str(CWD),
        })
    recs.append({"type": "user", "uuid": "cmd-x", "timestamp": "2026-07-28T11:09:00.000Z",
                 "sessionId": sid, "message": {"role": "user", "content": "<command-message>x</command-message>"}})
    recs.append({"type": "user", "uuid": "side-x", "isSidechain": True, "timestamp": "2026-07-28T11:09:30.000Z",
                 "sessionId": sid, "message": {"role": "user", "content": "sidechain 内容不应出现"}})
    recs.append({"type": "user", "uuid": "goal-x", "timestamp": "2026-07-28T11:09:40.000Z",
                 "sessionId": sid, "message": {"role": "user", "content": 'Goal still active - model has not called update_goal(status="complete")'}})
    recs.append({"type": "user", "uuid": "int-x", "timestamp": "2026-07-28T11:09:45.000Z",
                 "sessionId": sid, "message": {"role": "user", "content": "[Request interrupted by user]"}})
    recs.append({"type": "user", "uuid": "meta-x", "isMeta": True, "timestamp": "2026-07-28T11:09:50.000Z",
                 "sessionId": sid, "message": {"role": "user", "content": "Interview me relentlessly about..."}})
    recs.append({"type": "user", "uuid": "wrap-x", "timestamp": "2026-07-28T11:09:55.000Z",
                 "sessionId": sid, "message": {"role": "user", "content":
                 "The user sent a new message while you were working:\n包裹层里的真实提问\n\nIMPORTANT: After completing your current task, you MUST address the user's message above. Do not ignore it."}})
    with (PROJ / f"{sid}.jsonl").open("a", encoding="utf-8") as fh:
        fh.write("\n" + "\n".join(json.dumps(r, ensure_ascii=False) for r in recs))


async def run_dialog() -> None:
    from sessiontree.app import DialogPane

    a, b, c = setup()
    long_text = "这是一条超长提问," + "细节" * 120
    append_turns(a, ["第二轮:关于chunking的问题", long_text, "第四轮 embedding 选型"])
    old = time.time() - 3600
    os.utime(PROJ / f"{a}.jsonl", (old, old))  # keep session a inactive
    Path("/tmp/sessiontree-test-args").write_text("")
    app = SessionTreeApp(project_dir=PROJ, state=State())
    async with app.run_test(size=(120, 40)) as pilot:
        tree = app.query_one("#tree", Tree)
        dialog = app.query_one("#dialog", DialogPane)
        preview = app.query_one("#preview")
        tree.move_cursor(find(tree.root, "主线RAG"))
        await pilot.pause()
        # Tab opens the pane, focuses it, hides the compact preview
        await pilot.press("tab")
        await pilot.pause()
        assert dialog.display and not preview.display, "Tab 应展开对话栏并隐藏预览"
        assert app.focused is dialog, "对话栏应获得焦点"
        assert len(dialog.children) == 5, f"轮次数错误: {len(dialog.children)}(杂质应被剔除,包裹层应解包)"
        assert dialog.index == 4, "应定位在最新一轮"
        texts_all = [item.query_one("Static").content.plain for item in dialog.children]
        assert texts_all[-1].endswith("包裹层里的真实提问"), "包裹层应解包出内部真实提问"
        bad = ("Goal still active", "interrupted", "Interview me", "sidechain")
        assert not any(b in t for t in texts_all for b in bad), f"杂质记录泄漏: {texts_all}"
        assert "(5条" in str(find(tree.root, "主线RAG").label), "树上消息计数应与轮次口径一致"
        # full text is rendered, not truncated
        from rich.text import Text as _T
        rendered = dialog.children[2].query_one("Static").content
        assert isinstance(rendered, _T) and long_text in rendered.plain, "超长提问应显示全文"
        assert "#3" in rendered.plain, "轮号头行缺失"
        # tree keys are inert while the pane is focused
        await pilot.press("h")
        await pilot.pause()
        assert not State().archived(a), "对话栏下 h 不应归档"
        # context-aware footer: tree-only keys hidden while dialog open, tab always shown
        assert app.check_action("rename", ()) is False, "对话栏下 rename 应从 footer 隐藏"
        assert app.check_action("toggle_dialog", ()) is True, "tab 应始终可见"
        # search jumps to the first match; n cycles
        await pilot.press("slash")
        for ch in "chunking":
            await pilot.press(ch)
        await pilot.press("enter")
        await pilot.pause()
        assert app.focused is dialog and dialog.index == 1, f"搜索应跳到命中轮: {dialog.index}"
        await pilot.press("n")
        await pilot.pause()
        assert dialog.index == 1, "唯一命中时 n 应停在原地"
        # enter resumes the session; pane auto-closes on return (fresh state)
        await pilot.press("enter")
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-test-args").read_text()
        assert f"--resume {a}" in args, "对话栏回车应进入 session"
        assert not dialog.display and preview.display, "返回后对话栏应自动收起"
        assert app.focused is app.query_one("#tree", Tree), "返回后焦点应回树"
        assert app.check_action("rename", ()) is True, "关闭对话栏后 rename 应恢复可见"
        # f inside the pane forks the session (decision 21-Q3)
        await pilot.press("tab")
        await pilot.pause()
        Path("/tmp/sessiontree-test-args").write_text("")
        await pilot.press("f")
        await pilot.pause()
        await pilot.press("enter")  # skip fork naming
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-test-args").read_text()
        assert f"--resume {a}" in args and "--fork-session" in args, "对话栏 f 应创建分支"
    # art clip mode keeps the pre-shrink grid
    png = "/tmp/sessiontree-test-art.png"
    make_art_png(png)
    write_config(f'[art]\nimage = "{png}"\nshrink = "clip"\n')
    app2 = SessionTreeApp(project_dir=PROJ, state=State())
    async with app2.run_test(size=(120, 40)) as pilot:
        tree2 = app2.query_one("#tree", Tree)
        await pilot.pause()
        h_before = tree2.size.height
        tree2.move_cursor(find(tree2.root, "主线RAG"))
        await pilot.press("tab")
        await pilot.pause()
        assert tree2.art_ref_height == h_before, "clip 模式应记录压缩前高度"
        assert tree2.size.height < h_before, "对话栏展开后树应变矮"
        assert tree2.art_field.size[1] >= h_before - 1, "clip 模式立绘网格不应按矮树重建"
        await pilot.press("tab")
        await pilot.pause()
        assert tree2.art_ref_height is None, "关闭后应恢复缩放模式"
    Path(os.environ["SESSIONTREE_DATA_DIR"], "config.toml").unlink()
    print("DIALOG TESTS PASSED")


async def run_gif() -> None:
    from PIL import Image as PILImage

    setup()
    gif = "/tmp/sessiontree-test-art.gif"
    f1 = PILImage.new("RGBA", (40, 80), (255, 0, 0, 255))
    f2 = PILImage.new("RGBA", (40, 80), (0, 255, 0, 255))
    f1.save(gif, save_all=True, append_images=[f2], duration=100, loop=0, disposal=2)
    write_config(f'[art]\nimage = "{gif}"\nfps = 5\n')
    app = SessionTreeApp(project_dir=PROJ, state=State())
    async with app.run_test(size=(120, 40)) as pilot:
        tree = app.query_one("#tree", Tree)
        field = tree.art_field
        assert field is not None and field.animated, "gif 应识别为动画"
        assert app._art_timer is not None, "动画应启动 timer"
        app._art_timer.stop()  # drive frames manually for determinism
        await pilot.pause()
        field.fit(tree.size.width, tree.size.height)
        assert len(field.grids) == 2, f"应有 2 帧网格: {len(field.grids)}"
        s0 = field.grids[0][sorted(field.grids[0])[5]][3][2]
        s1 = field.grids[1][sorted(field.grids[1])[5]][3][2]
        assert s0.color != s1.color, "两帧颜色应不同"
        idx = field.frame_idx
        app._tick_art()
        assert field.frame_idx == (idx + 1) % 2 and field.grid is field.grids[field.frame_idx], "帧未轮换"
        # modal pauses animation
        await pilot.press("s")
        await pilot.pause()
        frozen = field.frame_idx
        app._tick_art()
        assert field.frame_idx == frozen, "弹窗打开时动画应暂停"
        await pilot.press("escape")
        await pilot.pause()
        app._tick_art()
        assert field.frame_idx == (frozen + 1) % 2, "关闭弹窗后动画应恢复"
    Path(os.environ["SESSIONTREE_DATA_DIR"], "config.toml").unlink()
    print("GIF TESTS PASSED")


# ---------- Claude Code adapter + multi-harness ----------

CC_PROJ_ROOT = Path("/tmp/sessiontree-cc-proj")
CC_SLUG = str(Path("/tmp/sessiontree-cc-cwd").resolve()).replace("/", "-")  # mirrors cc_slug_for_cwd; macOS /tmp -> /private/tmp
CC_PROJ = CC_PROJ_ROOT / CC_SLUG
CC_CWD = Path("/tmp/sessiontree-cc-cwd")
FAKE_CC = Path("/tmp/sessiontree-test-bin/fakeclaude")


def _cc_noise(sid: str) -> list[dict]:
    # record types CC emits that are not user turns; the parser must ignore them
    return [
        {"type": "mode", "mode": "normal", "sessionId": sid},
        {"type": "permission-mode", "permissionMode": "default", "sessionId": sid},
        {"type": "file-history-snapshot", "messageId": "m1", "snapshot": {}, "isSnapshotUpdate": False},
        {"type": "attachment", "attachment": {"type": "agent_listing_delta", "addedTypes": ["x"]}},
        {"type": "last-prompt", "lastPrompt": "x", "sessionId": sid},
    ]


def make_cc_session(sid, prompts, *, forked=None, ai_title=None, cwd=None) -> None:
    CC_PROJ.mkdir(parents=True, exist_ok=True)
    recs: list[dict] = list(_cc_noise(sid))
    first = {
        "type": "user", "isSidechain": False, "uuid": f"{sid}-u0", "timestamp": "2026-07-28T10:00:00.000Z",
        "sessionId": sid, "message": {"role": "user", "content": prompts[0]}, "cwd": cwd or str(CC_CWD),
    }
    if forked:
        first["forkedFrom"] = {"sessionId": forked, "messageUuid": "mm"}
    recs.append(first)
    if ai_title:
        recs.append({"type": "ai-title", "sessionId": sid, "aiTitle": ai_title})
    for i, p in enumerate(prompts[1:], 1):
        recs.append({"type": "user", "isSidechain": False, "uuid": f"{sid}-u{i}",
                     "timestamp": f"2026-07-28T10:0{i}:00.000Z", "sessionId": sid,
                     "message": {"role": "user", "content": p}})
    # junk user records verified present in real CC data
    recs += [
        {"type": "user", "uuid": f"{sid}-tr", "timestamp": "2026-07-28T10:20:00.000Z", "sessionId": sid,
         "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "out"}]}},
        {"type": "user", "uuid": f"{sid}-cmd", "timestamp": "2026-07-28T10:21:00.000Z", "sessionId": sid,
         "message": {"role": "user", "content": "<command-name>/clear</command-name>"}},
        {"type": "user", "uuid": f"{sid}-loc", "timestamp": "2026-07-28T10:22:00.000Z", "sessionId": sid,
         "message": {"role": "user", "content": "<local-command-stdout>Bye!</local-command-stdout>"}},
        {"type": "user", "uuid": f"{sid}-tn", "timestamp": "2026-07-28T10:23:00.000Z", "sessionId": sid,
         "message": {"role": "user", "content": "<task-notification> <task-id>abc</task-id>"}},
        {"type": "user", "uuid": f"{sid}-int", "timestamp": "2026-07-28T10:24:00.000Z", "sessionId": sid,
         "message": {"role": "user", "content": "[Request interrupted by user for tool use]"}},
        {"type": "user", "isMeta": True, "uuid": f"{sid}-img", "timestamp": "2026-07-28T10:25:00.000Z",
         "sessionId": sid, "message": {"role": "user", "content": "[Image: source: C:\\x.png]"}},
    ]
    (CC_PROJ / f"{sid}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs))


def cc_setup() -> None:
    import shutil

    shutil.rmtree(CC_PROJ_ROOT, ignore_errors=True)
    CC_CWD.mkdir(parents=True, exist_ok=True)
    os.environ["SESSIONTREE_CLAUDE_PROJECTS"] = str(CC_PROJ_ROOT)
    FAKE_CC.write_text('#!/bin/sh\necho "$@" > /tmp/sessiontree-cc-args\necho "cwd=$(pwd)" >> /tmp/sessiontree-cc-args\n')
    FAKE_CC.chmod(0o755)
    os.environ["SESSIONTREE_CLAUDE_BIN"] = str(FAKE_CC)


def test_cc_normalize_and_slug() -> None:
    from sessiontree.adapters.claude_code import cc_normalize_cwd, cc_slug_for_cwd

    D = "Ubuntu-24.04"
    assert cc_normalize_cwd(r"C:\Users\alice", distro=D, on_windows=False) == "/mnt/c/Users/alice"
    assert cc_normalize_cwd(r"D:\claude-test1", distro=D, on_windows=False) == "/mnt/d/claude-test1"
    assert cc_normalize_cwd(r"\\wsl.localhost\Ubuntu-24.04\home\alice", distro=D, on_windows=False) == "/home/alice"
    assert cc_normalize_cwd("/home/alice/p", distro=D, on_windows=False) == "/home/alice/p", "POSIX 应直通"
    assert cc_normalize_cwd(r"\\wsl.localhost\Debian\home\x", distro=D, on_windows=False) is None, "异发行版应不可达"
    assert cc_normalize_cwd(r"C:\x", distro="D", on_windows=True) == r"C:\x", "原生 Windows 路径应直接可用"
    # slug reconstructs the recorded form, then slugifies (matches real CC dir names)
    assert cc_slug_for_cwd("/mnt/d/claude-test1", distro=D, on_windows=False) == "D--claude-test1"
    assert cc_slug_for_cwd("/home/alice", distro=D, on_windows=False) == "--wsl-localhost-Ubuntu-24-04-home-alice"
    assert cc_slug_for_cwd("/tmp/x", distro=None, on_windows=False) == "-tmp-x", "原生 POSIX 直接 slug"
    print("CC NORMALIZE/SLUG TESTS PASSED")


async def run_cc() -> None:
    from sessiontree.adapters import get_adapter
    from sessiontree.tree import build_forest

    cc_setup()
    os.environ.pop("WSL_DISTRO_NAME", None)  # native POSIX host: cwd passes through
    goal_line = 'Goal still active - model has not called update_goal(status="complete")'
    make_cc_session("cc-aaaa", ["CC第一问 RAG", "CC第二问 chunking", goal_line], ai_title="CC主线")
    make_cc_session("cc-bbbb", ["分支首问"], forked="cc-aaaa", ai_title="CC分支")
    old = time.time() - 3600
    for f in CC_PROJ.glob("*.jsonl"):
        os.utime(f, (old, old))  # keep sessions inactive so enter spawns without the confirm dialog
    adapter = get_adapter("claude")

    sessions = adapter.scan_project(CC_PROJ)
    assert len(sessions) == 2, f"应解析 2 个 CC 会话: {len(sessions)}"
    a = next(s for s in sessions if s.session_id == "cc-aaaa")
    # 3 real prompts (incl. the Goal line, which CC does NOT filter) — junk/tool_result/isMeta excluded
    assert a.message_count == 3, f"CC 轮次计数应为 3(杂质剔除,但 Goal 行保留): {a.message_count}"
    assert a.first_user_text == "CC第一问 RAG"
    turns = adapter.user_turns(a)
    assert [t.text for t in turns] == ["CC第一问 RAG", "CC第二问 chunking", goal_line]
    assert any("Goal still active" in t.text for t in turns), "CC 不该照搬 Qoder 的 Goal 过滤(证明未复制清单)"
    joined = " ".join(t.text for t in turns)
    for bad in ("tool_result", "<command-name>", "<local-command", "<task-notification>", "[Request interrupted", "[Image:"):
        assert bad not in joined, f"CC 杂质泄漏: {bad}"
    assert a.cwd == str(CC_CWD), f"POSIX cwd 应直通: {a.cwd}"
    # fork lineage
    roots = build_forest(sessions)
    assert len(roots) == 1 and roots[0].session_id == "cc-aaaa"
    assert any(c.session_id == "cc-bbbb" for c in roots[0].children), "分支应挂在父下"

    # spawn happy path through the app: enter resumes with --resume + real cwd
    Path("/tmp/sessiontree-cc-args").write_text("")
    app = SessionTreeApp(project_dir=CC_PROJ, state=State(), adapter=adapter, adapters=[adapter])
    async with app.run_test(size=(120, 40)) as pilot:
        assert "[Claude Code]" in app.sub_title, "树顶应标 Claude Code 来源"
        tree = app.query_one("#tree", Tree)
        tree.move_cursor(find(tree.root, "CC主线"))
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-cc-args").read_text()
        assert "--resume cc-aaaa" in args and _cwd_ok(args, CC_CWD), f"CC spawn 参数错误: {args!r}"

    # spawn refusal: unresolvable cwd -> no spawn (adapter level, input monkeypatched)
    import builtins
    from sessiontree.adapters.base import SessionMeta

    Path("/tmp/sessiontree-cc-args").write_text("")
    orig_input = builtins.input
    builtins.input = lambda *a, **k: ""
    try:
        meta = SessionMeta(session_id="cc-cccc", path=CC_PROJ / "cc-cccc.jsonl",
                           project_slug=CC_SLUG, cwd="/tmp/sessiontree-cc-does-not-exist")
        rc = adapter.run_session(meta, fork=False)
    finally:
        builtins.input = orig_input
    assert rc == 1, "不可达 cwd 应拒绝启动"
    assert Path("/tmp/sessiontree-cc-args").read_text() == "", "拒绝时不应调用 claude"
    print("CC ADAPTER TESTS PASSED")


async def run_multi() -> None:
    from sessiontree.adapters import available_adapters, get_adapter
    from sessiontree.app import ProjectScreen
    from sessiontree import cli

    a, b, c = setup()  # Qoder synthetic project at PROJ_ROOT, patches P.QODER_PROJECTS
    del a, b, c
    cc_setup()
    os.environ.pop("WSL_DISTRO_NAME", None)
    make_cc_session("cc-aaaa", ["CC问题"], ai_title="CC项目")

    # detection + whitelist
    names = [ad.name for ad in available_adapters([])]
    assert "qoder" in names and "claude" in names, f"空白名单应探测全部已适配家: {names}"
    assert [ad.name for ad in available_adapters(["qoder"])] == ["qoder"], "白名单应只留 qoder"
    assert [ad.name for ad in available_adapters(["claude"])] == ["claude"], "白名单应只留 claude"

    # choose_start picks the most recently active harness for the current dir
    qa, ca = get_adapter("qoder"), get_adapter("claude")
    # both harnesses have a project matching CC_CWD's slug; make CC the fresher one
    (PROJ_ROOT / CC_SLUG).mkdir(parents=True, exist_ok=True)
    qold = PROJ_ROOT / CC_SLUG / "q-old.jsonl"
    qold.write_text(json.dumps({"type": "user", "uuid": "q1", "timestamp": "2020-01-01T00:00:00.000Z",
                                "sessionId": "q-old", "message": {"role": "user", "content": "老"}, "cwd": str(CC_CWD)}))
    import os as _os
    old = time.time() - 9999
    _os.utime(qold, (old, old))
    cwd0 = _os.getcwd()
    try:
        _os.chdir(str(CC_CWD))
        chosen, _ = cli.choose_start([qa, ca], None)
        assert chosen.name == "claude", f"应选最近活跃的 harness: {chosen.name}"
    finally:
        _os.chdir(cwd0)

    # p selector: tab-paged by harness; Tab switches page; selecting switches the adapter
    app = SessionTreeApp(project_dir=PROJ, state=State(), adapter=qa, adapters=[qa, ca])
    async with app.run_test(size=(120, 40)) as pilot:
        assert "[Qoder]" in app.sub_title
        await pilot.press("p")
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, ProjectScreen)
        from textual.widgets import ListView as _LV
        head = screen.query_one("#proj-head")
        head_text = getattr(head.render(), "plain", str(head.render()))
        assert "Qoder" in head_text and "Claude Code" in head_text, f"tab 栏应列出两家: {head_text!r}"
        lv = screen.query_one(_LV)
        assert all(it.name.startswith("qoder\x1f") for it in lv.children if it.name), "初始页应只显示当前 harness(Qoder)的项目"
        # Tab switches to the next harness page (Claude Code)
        await pilot.press("tab")
        await pilot.pause()
        assert any(it.name and it.name.startswith("claude\x1f") for it in lv.children), "Tab 应切到 Claude Code 页"
        assert all(not it.name.startswith("qoder\x1f") for it in lv.children if it.name), "切页后不应再显示 Qoder 项目"
        cc_idx = next(i for i, it in enumerate(lv.children) if it.name and it.name.startswith("claude\x1f"))
        lv.index = cc_idx
        await pilot.press("enter")
        await pilot.pause()
        assert app.adapter.name == "claude", "选 CC 项目后应切换到 CC 适配器"
        assert "[Claude Code]" in app.sub_title, "切换后树顶来源应更新"
        assert find(app.query_one("#tree", Tree).root, "CC项目") is not None, "应显示 CC 项目内容"
    print("MULTI-HARNESS TESTS PASSED")


# ---------- OpenCode adapter (synthetic SQLite) ----------

import sqlite3  # noqa: E402

OC_DB = "/tmp/sessiontree-oc.db"
OC_CWD = Path("/tmp/sessiontree-oc-cwd").resolve()  # resolved: macOS /tmp -> /private/tmp, matches Path.cwd()
OC_CWD2 = Path("/tmp/sessiontree-oc-cwd2").resolve()
FAKE_OC = Path("/tmp/sessiontree-test-bin/fakeopencode")


def _oc_msg(cur, mid, sid, tc, role, texts, extra_parts=()):
    cur.execute("INSERT INTO message VALUES (?,?,?,?)", (mid, sid, tc, json.dumps({"role": role})))
    seq = 0
    for t in texts:
        cur.execute("INSERT INTO part VALUES (?,?,?,?)", (f"{mid}-p{seq}", mid, tc + seq,
                    json.dumps({"type": "text", "text": t})))
        seq += 1
    for typ in extra_parts:  # non-text parts (reasoning/tool) must never become turns
        cur.execute("INSERT INTO part VALUES (?,?,?,?)", (f"{mid}-p{seq}", mid, tc + seq,
                    json.dumps({"type": typ})))
        seq += 1


def make_oc_db() -> None:
    for p in (OC_DB, OC_DB + "-wal", OC_DB + "-shm"):
        try:
            os.remove(p)
        except OSError:
            pass
    OC_CWD.mkdir(parents=True, exist_ok=True)
    OC_CWD2.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(OC_DB)
    c = con.cursor()
    c.execute("CREATE TABLE session (id TEXT, parent_id TEXT, directory TEXT, title TEXT, time_updated INTEGER)")
    c.execute("CREATE TABLE message (id TEXT, session_id TEXT, time_created INTEGER, data TEXT)")
    c.execute("CREATE TABLE part (id TEXT, message_id TEXT, time_created INTEGER, data TEXT)")
    old = int((time.time() - 3600) * 1000)
    now = int(time.time() * 1000)
    # root (inactive so enter spawns without confirm)
    c.execute("INSERT INTO session VALUES (?,?,?,?,?)", ("oc-root", None, str(OC_CWD), "OC主线", old))
    _oc_msg(c, "m1", "oc-root", old + 1, "user", ["OC第一问"])
    _oc_msg(c, "m2", "oc-root", old + 2, "assistant", ["AI 回复不该算轮次"], extra_parts=("reasoning", "tool"))
    _oc_msg(c, "m3", "oc-root", old + 3, "user", ["OC第二问"])
    _oc_msg(c, "m4", "oc-root", old + 4, "user", [], extra_parts=("tool",))  # tool-only user msg -> not a turn
    # a real user fork (no subagent marker) -> kept as child
    c.execute("INSERT INTO session VALUES (?,?,?,?,?)", ("oc-fork", "oc-root", str(OC_CWD), "OC分支", old))
    _oc_msg(c, "m5", "oc-fork", old + 5, "user", ["分支提问"])
    # a subagent sub-session (title marker) -> filtered out
    c.execute("INSERT INTO session VALUES (?,?,?,?,?)", ("oc-sub", "oc-root", str(OC_CWD), "搜天气 (@general subagent)", old))
    _oc_msg(c, "m6", "oc-sub", old + 6, "user", ["内部子代理任务"])
    # an active session (recent time_updated) to prove is_active maps from time_updated
    c.execute("INSERT INTO session VALUES (?,?,?,?,?)", ("oc-active", None, str(OC_CWD), "OC活跃", now))
    _oc_msg(c, "m7", "oc-active", now, "user", ["活跃提问"])
    # a second project directory (for list_projects grouping)
    c.execute("INSERT INTO session VALUES (?,?,?,?,?)", ("oc-other", None, str(OC_CWD2), "别的项目", old))
    _oc_msg(c, "m8", "oc-other", old, "user", ["另一个目录的会话"])
    con.commit()
    con.close()


def oc_setup() -> None:
    make_oc_db()
    os.environ["SESSIONTREE_OPENCODE_DB"] = OC_DB
    FAKE_OC.write_text('#!/bin/sh\necho "$@" > /tmp/sessiontree-oc-args\necho "cwd=$(pwd)" >> /tmp/sessiontree-oc-args\n')
    FAKE_OC.chmod(0o755)
    os.environ["SESSIONTREE_OPENCODE_BIN"] = str(FAKE_OC)


async def run_opencode() -> None:
    from sessiontree.adapters import available_adapters, get_adapter
    from sessiontree.tree import build_forest

    oc_setup()
    adapter = get_adapter("opencode")

    # list_projects = distinct directories
    projs = {str(p) for p in adapter.list_projects()}
    assert projs == {str(OC_CWD), str(OC_CWD2)}, f"目录分组错误: {projs}"

    # scan filters subagent sub-sessions, keeps user sessions + user forks
    sessions = adapter.scan_project(OC_CWD)
    ids = {s.session_id for s in sessions}
    assert ids == {"oc-root", "oc-fork", "oc-active"}, f"子代理未过滤/会话缺失: {ids}"
    root = next(s for s in sessions if s.session_id == "oc-root")
    # turns: assistant + tool-only + empty excluded
    assert root.message_count == 2, f"轮次计数应为 2: {root.message_count}"
    assert root.first_user_text == "OC第一问"
    assert [t.text for t in adapter.user_turns(root)] == ["OC第一问", "OC第二问"]
    assert root.ai_title == "OC主线" and root.cwd == str(OC_CWD)
    assert adapter.preview_user_texts(root) == ["OC第一问", "OC第二问"]
    # is_active is derived from time_updated (interface-hardening: no per-session file)
    assert not root.is_active, "旧 time_updated 应判为不活跃"
    assert next(s for s in sessions if s.session_id == "oc-active").is_active, "近 time_updated 应判为活跃"

    # fork lineage: oc-fork hangs under oc-root
    roots = build_forest(sessions)
    root_node = next(r for r in roots if r.session_id == "oc-root")
    assert any(c.session_id == "oc-fork" for c in root_node.children), "用户 fork 应挂在父下"

    # resolve_project: directory match by full path and basename; miss elsewhere
    cwd0 = os.getcwd()
    try:
        os.chdir(str(OC_CWD))
        assert adapter.resolve_project(None) == OC_CWD, "当前目录应解析到对应项目"
    finally:
        os.chdir(cwd0)
    assert adapter.resolve_project(str(OC_CWD2)) == OC_CWD2
    assert adapter.resolve_project("sessiontree-oc-cwd2") == OC_CWD2, "应支持 basename 匹配"
    assert adapter.resolve_project("/no/such/dir") is None

    # detection + whitelist
    names = [a.name for a in available_adapters([])]
    assert "opencode" in names, f"探测应含 opencode: {names}"
    assert [a.name for a in available_adapters(["opencode"])] == ["opencode"]

    # spawn through the app: enter resumes with --session + real cwd; f forks
    Path("/tmp/sessiontree-oc-args").write_text("")
    app = SessionTreeApp(project_dir=OC_CWD, state=State(), adapter=adapter, adapters=[adapter])
    async with app.run_test(size=(120, 40)) as pilot:
        assert "[OpenCode]" in app.sub_title, "树顶应标 OpenCode 来源"
        tree = app.query_one("#tree", Tree)
        assert find(tree.root, "搜天气") is None, "子代理会话不应出现在树里"
        tree.move_cursor(find(tree.root, "OC主线"))
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-oc-args").read_text()
        assert "--session oc-root" in args and _cwd_ok(args, OC_CWD), f"OC spawn 参数错误: {args!r}"
        Path("/tmp/sessiontree-oc-args").write_text("")
        tree.move_cursor(find(tree.root, "OC主线"))
        await pilot.press("f")
        await pilot.pause()
        await pilot.press("enter")  # skip fork naming
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-oc-args").read_text()
        assert "--session oc-root" in args and "--fork" in args, f"OC fork 参数错误: {args!r}"
    print("OPENCODE TESTS PASSED")


# ---------- Mimocode adapter (OpenCode-family synthetic SQLite) ----------

MM_DB = "/tmp/sessiontree-mm.db"
MM_CWD = Path("/tmp/sessiontree-mm-cwd")
FAKE_MM = Path("/tmp/sessiontree-test-bin/fakemimo")


def make_mm_db() -> None:
    for p in (MM_DB, MM_DB + "-wal", MM_DB + "-shm"):
        try:
            os.remove(p)
        except OSError:
            pass
    MM_CWD.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(MM_DB)
    c = con.cursor()
    c.execute("CREATE TABLE session (id TEXT, parent_id TEXT, directory TEXT, title TEXT, time_updated INTEGER)")
    c.execute("CREATE TABLE message (id TEXT, session_id TEXT, time_created INTEGER, data TEXT)")
    c.execute("CREATE TABLE part (id TEXT, message_id TEXT, time_created INTEGER, data TEXT)")
    old = int((time.time() - 3600) * 1000)
    now = int(time.time() * 1000)

    def msg(mid, sid, tc, role, parts):
        c.execute("INSERT INTO message VALUES (?,?,?,?)", (mid, sid, tc, json.dumps({"role": role})))
        for seq, p in enumerate(parts):
            c.execute("INSERT INTO part VALUES (?,?,?,?)", (f"{mid}-p{seq}", mid, tc + seq, json.dumps(p)))

    # root: first user msg carries a synthetic skill-trigger part that must not pollute turns
    c.execute("INSERT INTO session VALUES (?,?,?,?,?)", ("mm-root", None, str(MM_CWD), "MM主线", old))
    msg("n1", "mm-root", old + 1, "user", [
        {"type": "text", "text": "MM第一问"},
        {"type": "text", "text": "<system-reminder>\nSkill search trigger", "synthetic": True},
    ])
    msg("n2", "mm-root", old + 2, "assistant", [{"type": "text", "text": "AI 回复不算轮次"}])
    msg("n3", "mm-root", old + 3, "user", [{"type": "text", "text": "MM第二问"}, {"type": "tool"}])
    # user fork (--fork): plain title -> kept as child
    c.execute("INSERT INTO session VALUES (?,?,?,?,?)", ("mm-fork", "mm-root", str(MM_CWD), "MM分支", old))
    msg("n4", "mm-fork", old + 4, "user", [{"type": "text", "text": "分支提问"}])
    # internal checkpoint sub-session -> filtered
    c.execute("INSERT INTO session VALUES (?,?,?,?,?)",
              ("mm-ckpt", "mm-root", str(MM_CWD), "checkpoint-writer: Previous checkpoint: ", old))
    msg("n5", "mm-ckpt", old + 5, "user", [{"type": "text", "text": "<system-reminder>\ncheckpoint-writer mode"}])
    # active session (recent time_updated)
    c.execute("INSERT INTO session VALUES (?,?,?,?,?)", ("mm-active", None, str(MM_CWD), "MM活跃", now))
    msg("n6", "mm-active", now, "user", [{"type": "text", "text": "活跃提问"}])
    con.commit()
    con.close()


async def run_mimocode() -> None:
    from sessiontree.adapters import available_adapters, get_adapter
    from sessiontree.tree import build_forest

    make_mm_db()
    os.environ["SESSIONTREE_MIMOCODE_DB"] = MM_DB
    FAKE_MM.write_text('#!/bin/sh\necho "$@" > /tmp/sessiontree-mm-args\necho "cwd=$(pwd)" >> /tmp/sessiontree-mm-args\n')
    FAKE_MM.chmod(0o755)
    os.environ["SESSIONTREE_MIMOCODE_BIN"] = str(FAKE_MM)
    adapter = get_adapter("mimocode")

    # scan: checkpoint sub-session filtered, user fork kept
    sessions = adapter.scan_project(MM_CWD)
    ids = {s.session_id for s in sessions}
    assert ids == {"mm-root", "mm-fork", "mm-active"}, f"checkpoint 未过滤/会话缺失: {ids}"
    root = next(s for s in sessions if s.session_id == "mm-root")
    # synthetic part excluded from first text; assistant/tool-only excluded from turns
    assert root.message_count == 2, f"轮次计数应为 2: {root.message_count}"
    assert root.first_user_text == "MM第一问", f"synthetic 注入混入首问: {root.first_user_text!r}"
    assert [t.text for t in adapter.user_turns(root)] == ["MM第一问", "MM第二问"]
    assert root.ai_title == "MM主线" and root.cwd == str(MM_CWD)
    assert not root.is_active and next(s for s in sessions if s.session_id == "mm-active").is_active

    # fork lineage
    roots = build_forest(sessions)
    root_node = next(r for r in roots if r.session_id == "mm-root")
    assert any(c.session_id == "mm-fork" for c in root_node.children), "用户 fork 应挂在父下"

    # detection + whitelist
    names = [a.name for a in available_adapters([])]
    assert "mimocode" in names, f"探测应含 mimocode: {names}"
    assert [a.name for a in available_adapters(["mimocode"])] == ["mimocode"]

    # spawn through the app: --session/--fork inherited from the OpenCode family
    Path("/tmp/sessiontree-mm-args").write_text("")
    app = SessionTreeApp(project_dir=MM_CWD, state=State(), adapter=adapter, adapters=[adapter])
    async with app.run_test(size=(120, 40)) as pilot:
        assert "[Mimocode]" in app.sub_title, "树顶应标 Mimocode 来源"
        tree = app.query_one("#tree", Tree)
        assert find(tree.root, "checkpoint-writer") is None, "checkpoint 子会话不应出现在树里"
        tree.move_cursor(find(tree.root, "MM主线"))
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-mm-args").read_text()
        assert "--session mm-root" in args and _cwd_ok(args, MM_CWD), f"MM spawn 参数错误: {args!r}"
        Path("/tmp/sessiontree-mm-args").write_text("")
        tree.move_cursor(find(tree.root, "MM主线"))
        await pilot.press("f")
        await pilot.pause()
        await pilot.press("enter")  # skip fork naming
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-mm-args").read_text()
        assert "--session mm-root" in args and "--fork" in args, f"MM fork 参数错误: {args!r}"
    print("MIMOCODE TESTS PASSED")


# ---------- Sidecar fork lineage (v2.2: OpenCode-family --fork stores no parent) ----------

FORKING_MM = Path("/tmp/sessiontree-test-bin/fakemimofork")


async def run_sidecar() -> None:
    from sessiontree.adapters import get_adapter
    from sessiontree.tree import build_forest
    from sessiontree.adapters.base import SessionMeta

    make_mm_db()
    os.environ["SESSIONTREE_MIMOCODE_DB"] = MM_DB
    # fake binary that mimics mimo --fork: inserts a new session with NO lineage
    FORKING_MM.write_text(
        "#!/bin/sh\n"
        f"python3 -c \"import sqlite3,time; con=sqlite3.connect('{MM_DB}');"
        "con.execute('INSERT INTO session VALUES (?,?,?,?,?)',"
        f"('mm-newfork', None, '{MM_CWD}', 'MM主线 (fork #1)', int((time.time()-3600)*1000)));"
        "con.commit()\"\n")
    FORKING_MM.chmod(0o755)
    os.environ["SESSIONTREE_MIMOCODE_BIN"] = str(FORKING_MM)
    adapter = get_adapter("mimocode")

    state = State()
    app = SessionTreeApp(project_dir=MM_CWD, state=state, adapter=adapter, adapters=[adapter])
    async with app.run_test(size=(120, 40)) as pilot:
        tree = app.query_one("#tree", Tree)
        tree.move_cursor(find(tree.root, "MM主线"))
        await pilot.pause()
        await pilot.press("f")
        await pilot.pause()
        await pilot.press("enter")  # skip fork naming
        await pilot.pause(0.3)
        # exactly one new session appeared -> edge recorded, tree nests it under the parent
        assert state.lineage("mm-newfork") == "mm-root", f"sidecar 边未记录: {state._data}"
        parent_node = find(tree.root, "MM主线")
        assert find(parent_node, "fork #1") is not None, "sidecar 分支应嵌套在父节点下"
        # fork again: binary re-inserts same id -> zero new sessions -> nothing recorded
        state.set_lineage("mm-newfork", "mm-root")  # keep known value
        tree.move_cursor(find(tree.root, "MM活跃"))
        await pilot.press("f")
        await pilot.pause()
        await pilot.press("enter")  # skip fork naming
        await pilot.pause(0.3)
        assert state.lineage("mm-newfork") == "mm-root", "零新增时不得改动已有边"

    # stale sidecar edge (parent gone) roots the node without the broken-link mark
    orphan_state = State()
    orphan_state.set_lineage("s-child", "s-gone")
    child = SessionMeta(session_id="s-child", path=Path("/tmp/x"), project_slug="p")
    roots = build_forest([child], orphan_state)
    assert roots == [child] and not child.orphan, "失效 sidecar 边应作根且不标断链"
    print("SIDECAR LINEAGE TESTS PASSED")


# ---------- Hermes adapter (synthetic sessions/messages SQLite) ----------

HZ_DB = "/tmp/sessiontree-hz.db"
HZ_CWD = Path("/tmp/sessiontree-hz-cwd")
FAKE_HZ = Path("/tmp/sessiontree-test-bin/fakehermes")


def make_hz_db() -> None:
    for p in (HZ_DB, HZ_DB + "-wal", HZ_DB + "-shm"):
        try:
            os.remove(p)
        except OSError:
            pass
    HZ_CWD.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(HZ_DB)
    c = con.cursor()
    c.execute("CREATE TABLE sessions (id TEXT, parent_session_id TEXT, cwd TEXT, title TEXT,"
              " display_name TEXT, started_at REAL, ended_at REAL)")
    c.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT,"
              " content TEXT, timestamp REAL)")
    old = time.time() - 3600
    now = time.time()

    def msg(sid, role, content, ts):
        c.execute("INSERT INTO messages (session_id, role, content, timestamp) VALUES (?,?,?,?)",
                  (sid, role, content, ts))

    c.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?)",
              ("hz-root", None, str(HZ_CWD), "HZ主线", None, old - 10, old))
    msg("hz-root", "user", "HZ第一问", old + 1)
    msg("hz-root", "assistant", "AI 回复不算轮次", old + 2)
    msg("hz-root", "tool", '{"success": true}', old + 3)
    msg("hz-root", "user", "HZ第二问", old + 4)
    msg("hz-root", "user", "", old + 5)  # empty user content -> not a turn
    # /branch child: native parent_session_id + user display_name
    c.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?)",
              ("hz-branch", "hz-root", str(HZ_CWD), "HZ主线 #2", "我的分支", old - 5, old))
    msg("hz-branch", "user", "分支提问", old + 6)
    # active session: recent ended_at
    c.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?)",
              ("hz-active", None, str(HZ_CWD), "HZ活跃", None, now - 10, now))
    msg("hz-active", "user", "活跃提问", now)
    con.commit()
    con.close()


async def run_hermes() -> None:
    from sessiontree.adapters import available_adapters, get_adapter
    from sessiontree.tree import build_forest, label_for

    make_hz_db()
    os.environ["SESSIONTREE_HERMES_DB"] = HZ_DB
    FAKE_HZ.write_text('#!/bin/sh\necho "$@" > /tmp/sessiontree-hz-args\necho "cwd=$(pwd)" >> /tmp/sessiontree-hz-args\n')
    FAKE_HZ.chmod(0o755)
    os.environ["SESSIONTREE_HERMES_BIN"] = str(FAKE_HZ)
    adapter = get_adapter("hermes")
    assert adapter.supports_fork is False

    sessions = adapter.scan_project(HZ_CWD)
    assert {s.session_id for s in sessions} == {"hz-root", "hz-branch", "hz-active"}
    root = next(s for s in sessions if s.session_id == "hz-root")
    assert root.message_count == 2 and root.first_user_text == "HZ第一问"
    assert [t.text for t in adapter.user_turns(root)] == ["HZ第一问", "HZ第二问"]
    assert root.ai_title == "HZ主线" and root.cwd == str(HZ_CWD)
    assert not root.is_active and next(s for s in sessions if s.session_id == "hz-active").is_active
    branch = next(s for s in sessions if s.session_id == "hz-branch")
    assert branch.custom_title == "我的分支", "display_name 应映射 custom_title"
    state = State()
    assert label_for(branch, state) == "我的分支", "用户命名应优先于 title"

    # native /branch lineage nests
    roots = build_forest(sessions, state)
    root_node = next(r for r in roots if r.session_id == "hz-root")
    assert any(c.session_id == "hz-branch" for c in root_node.children), "/branch 子会话应挂在父下"

    # detection + whitelist + project resolve
    names = [a.name for a in available_adapters([])]
    assert "hermes" in names, f"探测应含 hermes: {names}"
    assert [a.name for a in available_adapters(["hermes"])] == ["hermes"]
    assert adapter.resolve_project("sessiontree-hz-cwd") == HZ_CWD

    # enter spawns --resume; f is intercepted (no external fork command)
    Path("/tmp/sessiontree-hz-args").write_text("")
    app = SessionTreeApp(project_dir=HZ_CWD, state=state, adapter=adapter, adapters=[adapter])
    async with app.run_test(size=(120, 40)) as pilot:
        assert "[Hermes]" in app.sub_title
        tree = app.query_one("#tree", Tree)
        tree.move_cursor(find(tree.root, "HZ主线"))
        await pilot.pause()
        await pilot.press("f")
        await pilot.pause(0.3)
        assert Path("/tmp/sessiontree-hz-args").read_text() == "", "f 应被拦截,不得 spawn"
        await pilot.press("enter")
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-hz-args").read_text()
        assert "--resume hz-root" in args and _cwd_ok(args, HZ_CWD), f"HZ spawn 参数错误: {args!r}"

    # legacy schema without display_name (Termux report) must still scan:
    # the old SELECT failed, the error was swallowed, and users saw an empty tree
    legacy_db = "/tmp/sessiontree-hz-legacy.db"
    for p in (legacy_db, legacy_db + "-wal", legacy_db + "-shm"):
        try:
            os.remove(p)
        except OSError:
            pass
    con = sqlite3.connect(legacy_db)
    con.execute("CREATE TABLE sessions (id TEXT, parent_session_id TEXT, cwd TEXT,"
                " title TEXT, started_at REAL, ended_at REAL)")
    con.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?)",
                ("hz-legacy", None, str(HZ_CWD), "旧schema", 1.0, 2.0))
    con.commit()
    con.close()
    old_db = os.environ.get("SESSIONTREE_HERMES_DB")
    os.environ["SESSIONTREE_HERMES_DB"] = legacy_db
    try:
        legacy = adapter.scan_project(HZ_CWD)
        assert {s.session_id for s in legacy} == {"hz-legacy"}, \
            f"旧 schema 应可扫描: {[s.session_id for s in legacy]}"
        lroot = legacy[0]
        assert lroot.custom_title is None and lroot.ai_title == "旧schema"
    finally:
        if old_db is None:
            os.environ.pop("SESSIONTREE_HERMES_DB", None)
        else:
            os.environ["SESSIONTREE_HERMES_DB"] = old_db
    print("HERMES TESTS PASSED")


# ---------- CodeBuddy adapter (Qoder/CC-family JSONL with divergent record shape) ----------

CB_ROOT = Path("/tmp/sessiontree-cb-proj")
CB_PROJ = CB_ROOT / "home-alice-cb"
CB_CWD = Path("/home/alice/codebuddy-test1")  # matches slug home-alice-codebuddy-test1
FAKE_CB = Path("/tmp/sessiontree-test-bin/fakecodebuddy")


def _cb_msg(sid, mid, role, text, ms, kind="input_text"):
    return {"type": "message", "id": mid, "role": role, "sessionId": sid,
            "cwd": str(CB_CWD), "timestamp": ms,
            "content": [{"type": kind, "text": text}]}


def make_cb() -> None:
    import shutil
    shutil.rmtree(CB_ROOT, ignore_errors=True)
    CB_PROJ.mkdir(parents=True)
    old = int((time.time() - 3600) * 1000)

    def write(sid, recs):
        (CB_PROJ / f"{sid}.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in recs), encoding="utf-8")

    # root: junk-tagged user records must be dropped; real prompts kept in order
    write("cb-root", [
        _cb_msg("cb-root", "u1", "user", "<command-name>/resume</command-name>", old + 1),
        _cb_msg("cb-root", "u2", "user", "CB第一问", old + 2),
        _cb_msg("cb-root", "a1", "assistant", "回复不算轮次", old + 3, kind="output_text"),
        _cb_msg("cb-root", "u3", "user", "<system-reminder data-role=\"x\">噪音</system-reminder>", old + 4),
        _cb_msg("cb-root", "u4", "user", "CB第二问", old + 5),
        {"type": "ai-title", "sessionId": "cb-root", "aiTitle": "CB主线"},
    ])
    # a branch that DOES carry forkedFrom (future-proofing: family parser picks it up)
    write("cb-branch", [
        {"type": "message", "id": "b1", "role": "user", "sessionId": "cb-branch",
         "cwd": str(CB_CWD), "timestamp": old + 6, "content": [{"type": "input_text", "text": "分支提问"}],
         "forkedFrom": {"sessionId": "cb-root", "messageUuid": "u2"}},
        {"type": "custom-title", "sessionId": "cb-branch", "customTitle": "我命名的分支"},
    ])
    os.utime(CB_PROJ / "cb-root.jsonl", (time.time() - 3600, time.time() - 3600))
    os.utime(CB_PROJ / "cb-branch.jsonl", (time.time() - 3600, time.time() - 3600))


async def run_codebuddy() -> None:
    from sessiontree.adapters import available_adapters, get_adapter
    from sessiontree.tree import build_forest, label_for

    make_cb()
    os.environ["SESSIONTREE_CODEBUDDY_PROJECTS"] = str(CB_ROOT)
    FAKE_CB.write_text('#!/bin/sh\necho "$@" > /tmp/sessiontree-cb-args\necho "cwd=$(pwd)" >> /tmp/sessiontree-cb-args\n')
    FAKE_CB.chmod(0o755)
    os.environ["SESSIONTREE_CODEBUDDY_BIN"] = str(FAKE_CB)
    adapter = get_adapter("codebuddy")

    # slug rule (leading slash dropped, non-alnum -> '-')
    assert adapter.slug_for_cwd(Path("/home/alice/codebuddy-test1")) == "home-alice-codebuddy-test1"

    sessions = adapter.scan_project(CB_PROJ)
    root = next(s for s in sessions if s.session_id == "cb-root")
    # junk user records dropped, output_text/assistant not a turn
    assert root.message_count == 2, f"轮次应为 2(杂质须滤除): {root.message_count}"
    assert root.first_user_text == "CB第一问", f"杂质混入首问: {root.first_user_text!r}"
    assert [t.text for t in adapter.user_turns(root)] == ["CB第一问", "CB第二问"]
    assert root.ai_title == "CB主线" and root.cwd == str(CB_CWD)
    assert adapter.preview_user_texts(root) == ["CB第一问", "CB第二问"]
    # epoch-ms timestamp parsed (not None)
    assert root.last_timestamp is not None, "epoch-ms 时间戳应被解析"

    branch = next(s for s in sessions if s.session_id == "cb-branch")
    assert branch.custom_title == "我命名的分支"
    state = State()
    assert label_for(branch, state) == "我命名的分支"
    # native forkedFrom lineage nests (future-proof path)
    roots = build_forest(sessions, state)
    root_node = next(r for r in roots if r.session_id == "cb-root")
    assert any(c.session_id == "cb-branch" for c in root_node.children), "forkedFrom 子会话应挂在父下"

    # detection + whitelist
    names = [a.name for a in available_adapters([])]
    assert "codebuddy" in names, f"探测应含 codebuddy: {names}"
    assert [a.name for a in available_adapters(["codebuddy"])] == ["codebuddy"]

    # spawn: enter --resume, f --fork-session (CC-family convention)
    Path("/tmp/sessiontree-cb-args").write_text("")
    app = SessionTreeApp(project_dir=CB_PROJ, state=state, adapter=adapter, adapters=[adapter])
    async with app.run_test(size=(120, 40)) as pilot:
        assert "[CodeBuddy]" in app.sub_title
        tree = app.query_one("#tree", Tree)
        tree.move_cursor(find(tree.root, "CB主线"))
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-cb-args").read_text()
        assert "--resume cb-root" in args, f"CB spawn 参数错误: {args!r}"
        Path("/tmp/sessiontree-cb-args").write_text("")
        tree.move_cursor(find(tree.root, "CB主线"))
        await pilot.press("f")
        await pilot.pause()
        await pilot.press("enter")  # skip fork naming
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-cb-args").read_text()
        assert "--resume cb-root" in args and "--fork-session" in args, f"CB fork 参数错误: {args!r}"
    print("CODEBUDDY TESTS PASSED")


# ---------- pi adapter (bespoke JSONL: header + session_info + nested message) ----------

PI_ROOT = Path("/tmp/sessiontree-pi-sessions")
PI_CWD = Path("/tmp/sessiontree-pi-cwd/pi-test1")  # must be creatable: spawn resolves the recorded cwd
PI_PROJ = PI_ROOT / "--tmp-sessiontree-pi-cwd-pi-test1--"
FAKE_PI = Path("/tmp/sessiontree-test-bin/fakepi")


def _pi_hdr(sid, cwd, parent=None):
    h = {"type": "session", "version": 3, "id": sid, "timestamp": "2026-07-23T14:00:00.000Z", "cwd": str(cwd)}
    if parent:
        h["parentSession"] = parent
    return h


def _pi_msg(mid, role, text, ts, block="text"):
    return {"type": "message", "id": mid, "parentId": None, "timestamp": ts,
            "message": {"role": role, "content": [{"type": block, "text": text}]}}


def make_pi() -> None:
    import shutil
    shutil.rmtree(PI_ROOT, ignore_errors=True)
    PI_PROJ.mkdir(parents=True)

    def write(fname, recs):
        (PI_PROJ / fname).write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in recs), encoding="utf-8")

    # root: session_id must come from the header id (not the filename stem)
    write("2026-07-23T14-00-00-000Z_pi-root.jsonl", [
        _pi_hdr("pi-root", PI_CWD),
        _pi_msg("m1", "user", "PI第一问", "2026-07-23T14:00:01.000Z"),
        _pi_msg("m2", "assistant", "AI 回复不算轮次", "2026-07-23T14:00:02.000Z", block="thinking"),
        _pi_msg("m3", "toolResult", "工具结果不算轮次", "2026-07-23T14:00:03.000Z"),
        _pi_msg("m4", "user", "PI第二问", "2026-07-23T14:00:04.000Z"),
        {"type": "session_info", "id": "si1", "name": "我给pi起的名"},
    ])
    # branch: header.parentSession is the parent's FILE PATH (pi's real format),
    # not a bare id — the adapter must resolve it back to the parent session id.
    parent_path = str(PI_PROJ / "2026-07-23T14-00-00-000Z_pi-root.jsonl")
    write("2026-07-24T09-00-00-000Z_pi-branch.jsonl", [
        _pi_hdr("pi-branch", PI_CWD, parent=parent_path),
        _pi_msg("b1", "user", "分支提问", "2026-07-24T09:00:01.000Z"),
    ])
    old = time.time() - 3600  # rewind mtime so sessions aren't flagged active (no enter-confirm)
    for f in PI_PROJ.glob("*.jsonl"):
        os.utime(f, (old, old))


async def run_pi() -> None:
    from sessiontree.adapters import available_adapters, get_adapter
    from sessiontree.tree import build_forest, label_for

    make_pi()
    PI_CWD.mkdir(parents=True, exist_ok=True)  # spawn resolves the recorded cwd; keep the fixture hermetic
    os.environ["SESSIONTREE_PI_SESSIONS"] = str(PI_ROOT)
    FAKE_PI.write_text('#!/bin/sh\necho "$@" > /tmp/sessiontree-pi-args\necho "cwd=$(pwd)" >> /tmp/sessiontree-pi-args\n')
    FAKE_PI.chmod(0o755)
    os.environ["SESSIONTREE_PI_BIN"] = str(FAKE_PI)
    adapter = get_adapter("pi")

    assert adapter.slug_for_cwd(Path("/home/alice/pi-test1")) == "--home-alice-pi-test1--", "真实用户路径形态"
    assert adapter.slug_for_cwd(PI_CWD) == "--tmp-sessiontree-pi-cwd-pi-test1--"

    sessions = adapter.scan_project(PI_PROJ)
    ids = {s.session_id for s in sessions}
    assert ids == {"pi-root", "pi-branch"}, f"session_id 应取自 header.id: {ids}"
    root = next(s for s in sessions if s.session_id == "pi-root")
    # assistant(thinking) and toolResult are not user turns
    assert root.message_count == 2 and root.first_user_text == "PI第一问"
    assert [t.text for t in adapter.user_turns(root)] == ["PI第一问", "PI第二问"]
    assert root.cwd == str(PI_CWD)
    assert root.custom_title == "我给pi起的名", "session_info.name 应映射 custom_title"
    state = State()
    assert label_for(root, state) == "我给pi起的名", "用户命名应优先"
    assert adapter.preview_user_texts(root) == ["PI第一问", "PI第二问"]

    # native parentSession lineage nests
    roots = build_forest(sessions, state)
    root_node = next(r for r in roots if r.session_id == "pi-root")
    assert any(c.session_id == "pi-branch" for c in root_node.children), "parentSession 子会话应挂在父下"

    # regression: parent file whose header has NO id -> both the parent's own id
    # and the child's resolved parent id must fall back to the full filename stem
    # (mismatched fallback previously broke the link and flattened the fork).
    reg = PI_ROOT / "--reg--"
    reg.mkdir(parents=True, exist_ok=True)
    pf = reg / "2026-07-23T14-00-00-000Z_noheaderid.jsonl"
    pf.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in [
        {"type": "session", "version": 3, "cwd": "/x"},  # header without id
        _pi_msg("pm1", "user", "父问", "2026-07-23T14:00:01.000Z"),
    ]), encoding="utf-8")
    (reg / "2026-07-24T09-00-00-000Z_child.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in [
        _pi_hdr("reg-child", "/x", parent=str(pf)),
        _pi_msg("cm1", "user", "子问", "2026-07-24T09:00:01.000Z"),
    ]), encoding="utf-8")
    old = time.time() - 3600
    for f in reg.glob("*.jsonl"):
        os.utime(f, (old, old))
    reg_sessions = adapter.scan_project(reg)
    parent = next(s for s in reg_sessions if s.session_id.endswith("noheaderid"))
    child = next(s for s in reg_sessions if s.session_id == "reg-child")
    assert child.forked_from_session == parent.session_id, \
        f"无 header id 时回退口径不一致: {child.forked_from_session!r} != {parent.session_id!r}"
    reg_roots = build_forest(reg_sessions, State())
    reg_parent = next(r for r in reg_roots if r.session_id == parent.session_id)
    assert any(c.session_id == "reg-child" for c in reg_parent.children), "回退 id 后子会话仍应嵌套"

    # regression: a record with message=null / non-dict must not crash the scan
    (reg / "2026-07-25T09-00-00-000Z_bad.jsonl").write_text("\n".join(json.dumps(r) for r in [
        _pi_hdr("reg-bad", "/x"),
        {"type": "message", "id": "x1", "message": None},
        {"type": "message", "id": "x2", "message": "not-a-dict"},
        _pi_msg("g1", "user", "正常问", "2026-07-25T09:00:01.000Z"),
    ]), encoding="utf-8")
    os.utime(reg / "2026-07-25T09-00-00-000Z_bad.jsonl", (old, old))
    bad = next(s for s in adapter.scan_project(reg) if s.session_id == "reg-bad")
    assert [t.text for t in adapter.user_turns(bad)] == ["正常问"], "坏 message 记录应被跳过而非崩溃"

    names = [a.name for a in available_adapters([])]
    assert "pi" in names, f"探测应含 pi: {names}"
    assert [a.name for a in available_adapters(["pi"])] == ["pi"]

    # spawn: enter --session, f --fork (pi convention, not --resume/--fork-session)
    Path("/tmp/sessiontree-pi-args").write_text("")
    app = SessionTreeApp(project_dir=PI_PROJ, state=state, adapter=adapter, adapters=[adapter])
    async with app.run_test(size=(120, 40)) as pilot:
        assert "[pi]" in app.sub_title
        tree = app.query_one("#tree", Tree)
        tree.move_cursor(find(tree.root, "我给pi起的名"))
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-pi-args").read_text()
        assert "--session pi-root" in args and _cwd_ok(args, PI_CWD), f"pi spawn 参数错误: {args!r}"
        Path("/tmp/sessiontree-pi-args").write_text("")
        tree.move_cursor(find(tree.root, "我给pi起的名"))
        await pilot.press("f")
        await pilot.pause()
        await pilot.press("enter")  # skip fork naming
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-pi-args").read_text()
        assert "--fork pi-root" in args, f"pi fork 参数错误: {args!r}"
    print("PI TESTS PASSED")


# ---------- v2.6 external rename (driver state machine + hermes direct + tmux smoke) ----------


class FakeRunner:
    """Same surface as rename.TmuxRunner; scripted for the state machine."""

    def __init__(self, on_start=None):
        self.calls = []
        self.on_start = on_start
        self._alive = False

    def start(self, cmd, cwd):
        self.calls.append(("start", cmd, cwd))
        self._alive = True
        if self.on_start:
            self.on_start()
        return True

    def send_line(self, text):
        self.calls.append(("send", text))
        self._alive = False  # harness quits promptly after /quit

    def alive(self):
        return self._alive

    def kill(self):
        self.calls.append(("kill",))
        self._alive = False


async def run_rename() -> None:
    import shutil as _shutil

    from textual.widgets import Input

    import sessiontree.rename as R
    from sessiontree.adapters import get_adapter
    from sessiontree.app import RenameScreen

    # capability matrix (REQUIREMENTS §27.1)
    caps = {n: get_adapter(n).supports_rename for n in
            ("qoder", "claude", "pi", "hermes", "opencode", "mimocode", "codebuddy", "codex")}
    assert caps == {"qoder": True, "claude": True, "pi": True, "hermes": True,
                    "opencode": False, "mimocode": False, "codebuddy": False, "codex": False}, caps

    a, b, c = setup()
    old = time.time() - 3600
    d, e = "dddddddd-d", "eeeeeeee-e"
    for sid, title in ((d, "D线"), (e, "E线")):
        make_session(sid, title=title)
        os.utime(PROJ / f"{sid}.jsonl", (old, old))
    adapter = get_adapter("qoder")
    sessions = adapter.scan_project(PROJ)
    meta = {s.session_id: s for s in sessions}

    # 1) driver success: fake harness writes the title record on start
    def write_title():
        with (PROJ / f"{a}.jsonl").open("a", encoding="utf-8") as fh:
            fh.write("\n" + json.dumps(
                {"type": "custom-title", "sessionId": a, "customTitle": "真名甲"}, ensure_ascii=False))

    fr = FakeRunner(on_start=write_title)
    assert R.rename_session(adapter, meta[a], "真名甲", runner=fr, timeout=3, grace=3) == "ok"
    start = next(cl for cl in fr.calls if cl[0] == "start")
    assert start[1][1:] == ["--resume", a, "-n", "真名甲"], f"spawn 命令错误: {start[1]}"
    assert ("send", "/quit") in fr.calls, "成功后应发 /quit"
    assert not any(cl[0] == "kill" for cl in fr.calls), "正常退出不应 kill"
    assert adapter.rename_applied(meta[a], "真名甲")

    # 2) driver timeout: nothing lands -> kill, never quits, storage untouched
    fr2 = FakeRunner()
    assert R.rename_session(adapter, meta[c], "不会成功", runner=fr2, timeout=0.7, grace=0.5) == "timeout"
    assert ("kill",) in fr2.calls and not any(cl[0] == "send" for cl in fr2.calls)
    assert not adapter.rename_applied(meta[c], "不会成功")

    # 3) UI flow with stubbed rename_session
    real_rename, real_tmux = R.rename_session, R.tmux_available
    ui_calls = []

    def stub_ok(ad, m, value, **kw):
        ui_calls.append((ad.name, m.session_id, value))
        return "ok"

    R.rename_session = stub_ok
    R.tmux_available = lambda: True
    try:
        state = State()
        state.set_alias(d, "旧别名")
        app = SessionTreeApp(project_dir=PROJ, state=state)
        async with app.run_test(size=(120, 40)) as pilot:
            tree = app.query_one("#tree", Tree)
            tree.move_cursor(find(tree.root, "旧别名"))
            await pilot.pause()
            await pilot.press("r")
            await pilot.pause()
            scr = app.screen
            assert isinstance(scr, RenameScreen) and scr.real_reason is None and scr.mode == "alias"
            await pilot.press("up")
            assert scr.mode == "real", "↑ 应切到真名模式"
            scr.query_one(Input).value = ""
            await pilot.press("enter")
            await pilot.pause()
            assert app.screen is scr, "真名空值不应提交"
            scr.query_one(Input).value = "真名丁"
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, ConfirmScreen), "真名提交应弹知情确认"
            await pilot.press("y")
            await pilot.pause(0.8)
            assert ui_calls == [("qoder", d, "真名丁")], ui_calls
            assert state.alias(d) is None, "成功后应清别名"

        # failure keeps the alias
        R.rename_session = lambda ad, m, value, **kw: "timeout"
        state.set_alias(e, "别名戊")
        app = SessionTreeApp(project_dir=PROJ, state=state)
        async with app.run_test(size=(120, 40)) as pilot:
            tree = app.query_one("#tree", Tree)
            tree.move_cursor(find(tree.root, "别名戊"))
            await pilot.pause()
            await pilot.press("r")
            await pilot.pause()
            scr = app.screen
            await pilot.press("up")
            scr.query_one(Input).value = "真名戊"
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("y")
            await pilot.pause(0.8)
            assert state.alias(e) == "别名戊", "失败不得清别名"

        # no tmux -> the real-mode row is dimmed and locked to alias
        R.tmux_available = lambda: False
        app = SessionTreeApp(project_dir=PROJ, state=state)
        async with app.run_test(size=(120, 40)) as pilot:
            tree = app.query_one("#tree", Tree)
            tree.move_cursor(find(tree.root, "别名戊"))
            await pilot.pause()
            await pilot.press("r")
            await pilot.pause()
            scr = app.screen
            assert isinstance(scr, RenameScreen) and scr.real_reason and "tmux" in scr.real_reason
            await pilot.press("up")
            assert scr.mode == "alias", "无 tmux 时不得切到真名模式"
            await pilot.press("escape")
            await pilot.pause()
    finally:
        R.rename_session, R.tmux_available = real_rename, real_tmux

    # 4) hermes direct route: native rename command + storage recheck
    make_hz_db()
    os.environ["SESSIONTREE_HERMES_DB"] = HZ_DB
    FAKE_HZR = Path("/tmp/sessiontree-test-bin/fakehermes-rename")
    FAKE_HZR.write_text(f'''#!/usr/bin/env python3
import sys, sqlite3
args = sys.argv[1:]
open("/tmp/sessiontree-hzr-args", "w").write(" ".join(args))
con = sqlite3.connect({HZ_DB!r})
con.execute("UPDATE sessions SET display_name=? WHERE id=?", (args[3], args[2]))
con.commit()
''')
    FAKE_HZR.chmod(0o755)
    prev_hz_bin = os.environ.get("SESSIONTREE_HERMES_BIN")
    os.environ["SESSIONTREE_HERMES_BIN"] = str(FAKE_HZR)
    try:
        hz = get_adapter("hermes")
        hmeta = next(s for s in hz.scan_project(HZ_CWD) if s.session_id == "hz-root")
        assert R.rename_session(hz, hmeta, "HZ新真名") == "ok"
        assert Path("/tmp/sessiontree-hzr-args").read_text() == "sessions rename hz-root HZ新真名"
        again = next(s for s in hz.scan_project(HZ_CWD) if s.session_id == "hz-root")
        assert again.custom_title == "HZ新真名"
    finally:
        if prev_hz_bin is not None:
            os.environ["SESSIONTREE_HERMES_BIN"] = prev_hz_bin

    # 5) modal keys must not leak to app bindings (v2.6 acceptance bug:
    #    Esc closing the rename modal also popped the project history)
    state3 = State()
    app = SessionTreeApp(project_dir=PROJ, state=state3)
    async with app.run_test(size=(120, 40)) as pilot:
        app._project_history.append((app.adapter, PROJ))  # simulate arriving via p
        tree = app.query_one("#tree", Tree)
        tree.move_cursor(find(tree.root, "真名甲"))
        await pilot.pause()
        await pilot.press("r")
        await pilot.pause()
        assert isinstance(app.screen, RenameScreen)
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, RenameScreen), "Esc 应关闭改名弹窗"
        assert app._project_history, "Esc 关弹窗不得弹项目历史"
        assert app.project_dir == PROJ, "Esc 关弹窗不得切换项目"
        Path("/tmp/sessiontree-test-args").write_text("")
        await pilot.press("p")
        await pilot.pause()
        await pilot.press("f")
        await pilot.pause(0.3)
        assert Path("/tmp/sessiontree-test-args").read_text() == "", "模态下 f 不得漏到 spawn"
        await pilot.press("escape")
        await pilot.pause()
        assert app._project_history, "项目选择器 Esc 同样不得弹历史"

    # 6) real tmux smoke: fake harness driven end-to-end
    if _shutil.which("tmux") is None:
        print("RENAME TESTS PASSED (tmux smoke SKIPPED: no tmux)")
        return
    smoke = Path("/tmp/sessiontree-test-bin/smokeqoder")
    smoke.write_text(f'''#!/bin/sh
sid="$2"; name="$4"
sleep 0.3
printf '\\n{{"type":"custom-title","sessionId":"%s","customTitle":"%s"}}\\n' "$sid" "$name" >> "{PROJ}/$sid.jsonl"
while read line; do [ "$line" = "/quit" ] && exit 0; done
''')
    smoke.chmod(0o755)
    prev_bin = P.QODER_BIN
    P.QODER_BIN = str(smoke)
    try:
        res = R.rename_session(adapter, meta[c], "冒烟真名", timeout=15, grace=8)
        assert res == "ok", f"tmux 冒烟失败: {res}"
        assert adapter.rename_applied(meta[c], "冒烟真名")
    finally:
        P.QODER_BIN = prev_bin
    print("RENAME TESTS PASSED")


# ---------- v2.7 UX batch: help screen, esc-close dialog, picker spacing, fork naming ----------


async def run_ux27() -> None:
    from sessiontree.app import HelpScreen, RenameScreen, SettingsScreen

    a, b, c = setup()
    state = State()
    app = SessionTreeApp(project_dir=PROJ, state=state)
    async with app.run_test(size=(120, 40)) as pilot:
        tree = app.query_one("#tree", Tree)
        # 1) ? opens help; esc closes it without leaking to app bindings
        app._project_history.append((app.adapter, PROJ))
        await pilot.press("question_mark")
        await pilot.pause()
        assert isinstance(app.screen, HelpScreen), "? 应打开帮助弹窗"
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, HelpScreen), "Esc 应关闭帮助弹窗"
        assert app._project_history, "帮助窗 Esc 不得弹项目历史"
        # 2) footer slimmed: hidden keys still functional; s and / always visible
        shows = {bd.key: bd.show for bd in app.BINDINGS}
        assert shows["question_mark"] and shows["f"] and shows["tab"] and shows["q"]
        assert shows["r"] and shows["p"], "r/p 属常用键应外显"
        assert shows["slash"] and shows["s"], "s 设置与 / 过滤应常显"
        assert not shows["h"] and not shows["u"] and not shows["v"], shows
        await pilot.press("s")
        await pilot.pause()
        assert isinstance(app.screen, SettingsScreen), "隐藏的 s 键应仍然可用"
        assert app.screen.query_one("#opt-help") is not None, "设置菜单应有帮助行"
        await pilot.press("escape")
        await pilot.pause()
        # 3) Esc closes the turn browser (Tab still works)
        tree.move_cursor(find(tree.root, "主线RAG"))
        await pilot.pause()
        await pilot.press("tab")
        await pilot.pause()
        assert app._dialog_open(), "Tab 应展开对话栏"
        await pilot.press("escape")
        await pilot.pause()
        assert not app._dialog_open(), "Esc 应关闭对话栏"
        # 4) project picker: gap between harness header and list
        await pilot.press("p")
        await pilot.pause()
        assert app.screen.query_one("#proj-head").styles.margin.bottom == 1, "harness 行与列表应有间距"
        await pilot.press("escape")
        await pilot.pause()
        # 4b) status line mirrors context (REQUIREMENTS §33)
        from sessiontree.i18n import tr as _tr
        from textual.widgets import Static as _Static
        st = app.query_one("#status", _Static)
        stext = str(st.render())
        assert "Qoder" in stext and _tr("status.sessions", n=3) in stext, f"状态行应含 harness 与计数: {stext!r}"
        # 状态行还显示完整路径与切换计数(mount 时 history 为空 → 第 1 个项目,§34.7)
        assert str(PROJ) in stext, f"状态行应含完整路径: {stext!r}"
        assert _tr("status.project", n=1) in stext, f"状态行应含项目序号: {stext!r}"
        await pilot.press("slash")
        await pilot.pause()
        for ch in "主线":
            await pilot.press(ch)
        await pilot.press("enter")
        await pilot.pause()
        stext = str(app.query_one("#status", _Static).render())
        assert _tr("status.filter", f="主线") in stext, f"状态行应显示过滤词: {stext!r}"
        await pilot.press("escape")
        await pilot.pause()
        # 4c) filter box renders fully above the footer (no overlap)
        from textual.widgets import Footer as _Footer
        await pilot.press("slash")
        await pilot.pause()
        assert app.query_one("#filter").region.bottom <= app.query_one(_Footer).region.y, \
            "过滤框不得被 footer 遮挡"
        await pilot.press("escape")
        await pilot.pause()

    # 5) fork soft-naming happens BEFORE the spawn; empty/Esc still forks, unnamed
    forkmaker = Path("/tmp/sessiontree-test-bin/forkmaker")

    def write_forkmaker(sid: str) -> None:
        forkmaker.write_text(
            "#!/bin/sh\n"
            f"python3 -c \"import json,uuid; open('{PROJ}/{sid}.jsonl','w').write(json.dumps("
            "{'type':'user','uuid':str(uuid.uuid4()),'timestamp':'2026-07-31T10:00:00.000Z',"
            f"'sessionId':'{sid}','message':{{'role':'user','content':'fork子第一问'}},"
            f"'cwd':'{CWD}'}}))\"\n")
        forkmaker.chmod(0o755)

    prev_bin = P.QODER_BIN
    P.QODER_BIN = str(forkmaker)
    try:
        write_forkmaker("ffffffff-f")
        state = State()
        app = SessionTreeApp(project_dir=PROJ, state=state)
        async with app.run_test(size=(120, 40)) as pilot:
            tree = app.query_one("#tree", Tree)
            tree.move_cursor(find(tree.root, "主线RAG"))
            await pilot.pause()
            await pilot.press("f")
            await pilot.pause()
            scr = app.screen
            assert isinstance(scr, RenameScreen), "f 应先弹命名窗再进分支"
            assert tr_probe(scr), "命名窗应用 fork 专属标题"
            assert not (PROJ / "ffffffff-f.jsonl").exists(), "取名阶段不得已 spawn"
            from textual.widgets import Input as _Input
            scr.query_one(_Input).value = "侧枝新名"
            await pilot.press("enter")
            await pilot.pause(0.3)
            assert state.alias("ffffffff-f") == "侧枝新名", "预取名应套到新分支别名"
            assert state.lineage("ffffffff-f") == a, "sidecar 边应照记"
            # ? must still work right after the fork-naming flow (v2.7 acceptance bug)
            await pilot.press("question_mark")
            await pilot.pause()
            assert isinstance(app.screen, HelpScreen), "fork 取名流程后 ? 应仍可用"
            await pilot.press("escape")
            await pilot.pause()
            # zero new sessions -> name silently dropped, nothing recorded
            tree.move_cursor(find(tree.root, "主线RAG"))
            await pilot.pause()
            await pilot.press("f")
            await pilot.pause()
            app.screen.query_one(_Input).value = "不会生效"
            await pilot.press("enter")
            await pilot.pause(0.3)
            assert state.alias("ffffffff-f") == "侧枝新名", "零新增不得改动既有别名"
            # Esc still forks, unnamed
            write_forkmaker("gggggggg-g")
            tree.move_cursor(find(tree.root, "主线RAG"))
            await pilot.pause()
            await pilot.press("f")
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause(0.3)
            assert (PROJ / "gggggggg-g.jsonl").exists(), "Esc 应跳过取名但照常 fork"
            assert state.alias("gggggggg-g") is None and state.lineage("gggggggg-g") == a
            # ? after r-rename flow too
            tree.move_cursor(find(tree.root, "主线RAG"))
            await pilot.pause()
            await pilot.press("r")
            await pilot.pause()
            app.screen.query_one(_Input).value = "临时别名"
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("question_mark")
            await pilot.pause()
            assert isinstance(app.screen, HelpScreen), "改名流程后 ? 应仍可用"
            await pilot.press("escape")
            await pilot.pause()
            # 6) p 切换项目 → 路径与序号更新(§34.7;放块末尾,避免影响上文基于 PROJ 的断言)
            from textual.widgets import ListView as _LV
            PROJ2 = PROJ_ROOT / "-tmp-demo2"
            PROJ2.mkdir(parents=True, exist_ok=True)
            (PROJ2 / "p2-1.jsonl").write_text("\n".join(json.dumps(r) for r in [
                {"type": "user", "uuid": "p2-u1", "timestamp": "2026-07-28T09:00:00.000Z",
                 "sessionId": "p2-1", "message": {"role": "user", "content": "第二项目提问"},
                 "cwd": str(PROJ2)},
                {"type": "ai-title", "sessionId": "p2-1", "aiTitle": "第二项目"},
            ]), encoding="utf-8")
            await pilot.press("p")
            await pilot.pause()
            lv = app.screen.query_one(_LV)
            idx = next(i for i, it in enumerate(lv.children)
                       if it.name and it.name == f"qoder\x1f{PROJ2}")
            lv.index = idx
            await pilot.press("enter")
            await pilot.pause()
            stext = str(app.query_one("#status", _Static).render())
            assert str(PROJ2) in stext, f"切换后状态行应显示新路径: {stext!r}"
            assert _tr("status.project", n=2) in stext, f"切换后序号应 +1: {stext!r}"
    finally:
        P.QODER_BIN = prev_bin
    print("UX27 TESTS PASSED")


async def run_search() -> None:
    import shutil

    from textual.widgets import Input as _Input
    from sessiontree.adapters import get_adapter
    from sessiontree.app import SearchScreen
    from sessiontree.i18n import tr as _tr
    from sessiontree.search import PromptIndex

    SR = Path("/tmp/sessiontree-search-proj")
    shutil.rmtree(SR, ignore_errors=True)
    (SR / "proj-a").mkdir(parents=True)
    (SR / "proj-b").mkdir(parents=True)

    def w(proj, sid, ts, title, text, forked=None) -> None:
        recs = []
        user = {"type": "user", "uuid": str(uuid.uuid4()), "timestamp": ts, "sessionId": sid,
                "message": {"role": "user", "content": text}, "cwd": str(SR / proj)}
        if forked:
            user["forkedFrom"] = {"sessionId": forked, "messageUuid": str(uuid.uuid4())}
        recs.append(user)
        if title:
            recs.append({"type": "ai-title", "sessionId": sid, "aiTitle": title})
        (SR / proj / f"{sid}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs),
                                                encoding="utf-8")

    w("proj-a", "aaaaaaaa-aa", "2026-07-28T09:00:00.000Z", "RAG知识库", "讨论了RAG分块策略与向量检索")
    w("proj-b", "bbbbbbbb-bb", "2026-07-28T08:00:00.000Z", "对话记录", "分块大小对检索质量影响很大")
    w("proj-a", "cccccccc-cc", "2026-07-28T10:00:00.000Z", "向量检索", "RAG embedding 参数怎么调")
    w("proj-b", "dddddddd-dd", "2026-07-28T11:00:00.000Z", "闲聊", "今天天气不错")
    many_recs = []
    for i in range(1, 36):
        many_recs.append({"type": "user", "uuid": str(uuid.uuid4()),
                          "timestamp": f"2026-07-28T13:{i:02d}:00.000Z", "sessionId": "eeeeeeee-ee",
                          "message": {"role": "user", "content": f"压力测试第{i}条讨论"},
                          "cwd": str(SR / "proj-b")})
    (SR / "proj-b" / "eeeeeeee-ee.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in many_recs), encoding="utf-8")
    long_text = "\n".join(f"第{i}行:长文内容讨论" for i in range(1, 81))
    w("proj-a", "ffffffff-ff", "2026-07-28T14:00:00.000Z", "长文会话", long_text)
    old = time.time() - 3600  # not active: no enter-confirm on resume
    for f in SR.rglob("*.jsonl"):
        os.utime(f, (old, old))
    os.environ["SESSIONTREE_QODER_PROJECTS"] = str(SR)

    state = State()
    adapter = get_adapter("qoder")
    # scope: the index covers only the current workspace (single project)
    idx = PromptIndex(adapter)
    idx.build(state, SR / "proj-a")
    assert idx.built
    hits = idx.search("分块", state)
    assert len(hits) == 1 and hits[0].session.session_id == "aaaaaaaa-aa", "搜索应限于当前工作区(proj-a)"
    assert idx.search("压力", state) == [], "其他项目的会话不应命中"
    hits = idx.search("RAG", state)
    assert len(hits) == 2 and [h.session.session_id for h in hits] == ["cccccccc-cc", "aaaaaaaa-aa"], "同项目内按时间倒序"
    h0 = idx.search("分块", state)[0]
    assert h0.project_name == "proj-a" and "分块" in h0.text[h0.start:], "命中位置应指向匹配词"

    idx_b = PromptIndex(adapter)
    idx_b.build(state, SR / "proj-b")
    hits = idx_b.search("分块", state)
    assert len(hits) == 1 and hits[0].session.session_id == "bbbbbbbb-bb", "proj-b 视角应命中 bb"
    assert idx_b.search("长文", state) == [], "proj-b 不应命中 proj-a 的会话"
    assert idx_b.search("zzz", state) == [] and idx_b.search("   ", state) == [], "无命中/空词应返回空"

    # mtime incremental: appending a message re-indexes only that file
    bb_path = SR / "proj-b" / "bbbbbbbb-bb.jsonl"
    bb_path.write_text(bb_path.read_text(encoding="utf-8") + "\n" + json.dumps(
        {"type": "user", "uuid": str(uuid.uuid4()), "timestamp": "2026-07-28T12:00:00.000Z",
         "sessionId": "bbbbbbbb-bb", "message": {"role": "user", "content": "新增了缓存机制讨论"},
         "cwd": str(SR / "proj-b")}), encoding="utf-8")
    os.utime(bb_path, (old, old))  # keep the appended session non-active (snapshot size still differs)
    idx_b.build(state, SR / "proj-b")
    hits = idx_b.search("缓存", state)
    assert len(hits) == 1 and hits[0].session.session_id == "bbbbbbbb-bb", "增量重扫应命中新消息"

    app = SessionTreeApp(project_dir=SR / "proj-a", state=state)
    async with app.run_test(size=(120, 40)) as pilot:
        for _ in range(100):
            if app._search_index.built:
                break
            await pilot.pause(0.05)
        assert app._search_index.built, "启动预热应完成索引"
        Path("/tmp/sessiontree-test-args").write_text("")
        # 分块: single hit in the current workspace; Enter resumes it
        await pilot.press("g")
        await pilot.pause()
        assert isinstance(app.screen, SearchScreen), "g 应打开搜索弹窗"
        app.screen.query_one(_Input).value = "分块"
        await pilot.pause()
        lv = app.screen.query_one("#search-results")
        assert len(list(lv.children)) == 1, "当前工作区(proj-a)应只有 1 条命中"
        assert app.screen._hits[0].label == "RAG知识库"
        assert "RAG分块策略" in str(app.screen.query_one("#search-preview-body").render()), "预览应显示首条全文"
        await pilot.press("enter")
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-test-args").read_text()
        assert "--resume aaaaaaaa-aa" in args, f"Enter 应恢复高亮命中: {args!r}"
        # 压力 exists only in proj-b: workspace scope visible in the UI
        await pilot.press("g")
        await pilot.pause()
        app.screen.query_one(_Input).value = "压力"
        await pilot.pause()
        lv = app.screen.query_one("#search-results")
        assert len(list(lv.children)) == 0, "其他项目的会话不应命中"
        assert _tr("search.empty") in str(app.screen.query_one("#search-status").render()), "空态提示"
        await pilot.press("escape")
        await pilot.pause()
        # RAG: two hits inside proj-a; cursor + preview follow
        await pilot.press("g")
        await pilot.pause()
        app.screen.query_one(_Input).value = "RAG"
        await pilot.pause()
        lv = app.screen.query_one("#search-results")
        assert len(list(lv.children)) == 2, "同项目两处命中"
        assert lv.index == 0 and app.screen._hits[0].label == "向量检索", "较新命中在前"
        await pilot.press("down")
        await pilot.pause()
        assert lv.index == 1, "↓ 应在结果间移动"
        assert "讨论了RAG分块策略" in str(app.screen.query_one("#search-preview-body").render()), "预览应跟随光标"
        await pilot.press("escape")
        await pilot.pause()
        # 长文: Tab focuses the preview; long text scrolls; Enter resumes (no leak)
        await pilot.press("g")
        await pilot.pause()
        app.screen.query_one(_Input).value = "长文"
        await pilot.pause()
        pv = app.screen.query_one("#search-preview")
        assert pv.scroll_offset.y == 0, "新命中预览应从顶部开始"
        await pilot.press("tab")
        await pilot.pause()
        await pilot.press("tab")
        await pilot.pause()
        assert app.screen.focused is pv, "Tab 应能聚焦到预览区"
        for _ in range(30):
            await pilot.press("down")
            await pilot.pause()
        assert pv.scroll_offset.y > 0, "预览长文应可下滚"
        y1 = pv.scroll_offset.y
        await pilot.press("page_down")
        await pilot.pause()
        y2 = pv.scroll_offset.y
        assert y2 > y1, "PgDn 应继续下滚"
        await pilot.press("page_up")
        await pilot.pause()
        assert pv.scroll_offset.y < y2, "PgUp 应回滚"
        Path("/tmp/sessiontree-test-args").write_text("")
        await pilot.press("enter")
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-test-args").read_text()
        assert "--resume ffffffff-ff" in args, "预览聚焦时 Enter 应恢复高亮命中(且不得泄漏到树选中项)"
        # empty state + Esc close without leaking to app bindings
        await pilot.press("g")
        await pilot.pause()
        app.screen.query_one(_Input).value = "zzz"
        await pilot.pause()
        assert _tr("search.empty") in str(app.screen.query_one("#search-status").render()), "空态提示"
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, SearchScreen), "Esc 应关闭搜索弹窗"

    # second workspace (proj-b): many-hit scroll stress + bb resume
    app = SessionTreeApp(project_dir=SR / "proj-b", state=State())
    async with app.run_test(size=(120, 40)) as pilot:
        for _ in range(100):
            if app._search_index.built:
                break
            await pilot.pause(0.05)
        assert app._search_index.built, "启动预热应完成索引"
        await pilot.press("g")
        await pilot.pause()
        app.screen.query_one(_Input).value = "压力"
        await pilot.pause()
        lv = app.screen.query_one("#search-results")
        assert len(list(lv.children)) == 35, "应命中全部 35 条"
        for _ in range(30):
            await pilot.press("down")
            await pilot.pause()
        assert lv.index == 30, "↓ 应连续移动光标"
        assert lv.scroll_offset.y > 0, "列表应内部滚动(而非撑大弹窗)"
        assert "压力测试第5条讨论" in str(app.screen.query_one("#search-preview-body").render()), "预览应跟随滚动后的光标"
        await pilot.press("escape")
        await pilot.pause()
        Path("/tmp/sessiontree-test-args").write_text("")
        await pilot.press("g")
        await pilot.pause()
        app.screen.query_one(_Input).value = "分块"
        await pilot.pause()
        assert len(list(app.screen.query_one("#search-results").children)) == 1, "proj-b 视角 1 条命中"
        await pilot.press("enter")
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-test-args").read_text()
        assert "--resume bbbbbbbb-bb" in args, f"proj-b Enter 应恢复 bb: {args!r}"
    print("SEARCH TESTS PASSED")


def make_codex_session(root: Path, sid: str, cwd: Path, ts: str, turns: list[str],
                       parent: str | None = None, extra: dict | None = None) -> None:
    """Synthetic codex rollout file (type/timestamp/payload wrapper, §31)."""
    d = root / "sessions" / "2026" / "08" / "01"
    d.mkdir(parents=True, exist_ok=True)
    meta = {"session_id": sid, "cwd": str(cwd), "id": f"id-{sid}", "source": "cli",
            "thread_source": "user", "originator": "codex-tui", "cli_version": "0.146.0",
            "model_provider": "openai", "context_window": 200000, "history_mode": "auto"}
    if parent:
        meta["parent_session_id"] = parent  # legacy field, still honoured
    if extra:
        meta.update(extra)
    recs = [{"type": "session_meta", "timestamp": ts, "payload": meta}]
    for i, t in enumerate(turns):
        recs += [
            {"type": "event_msg", "timestamp": ts, "payload": {"type": "task_started", "cwd": str(cwd)}},
            {"type": "event_msg", "timestamp": ts, "payload": {"type": "user_message", "message": t,
                                                               "text_elements": [], "audio": None,
                                                               "images": None, "local_audio": None,
                                                               "local_images": None}},
            {"type": "response_item", "timestamp": ts, "payload": {"type": "message", "role": "developer",
                                                                   "content": [{"type": "input_text", "text": f"答复{i}"}]}},
            {"type": "response_item", "timestamp": ts, "payload": {"type": "reasoning", "summary": [{"text": "想"}]}},
            {"type": "response_item", "timestamp": ts, "payload": {"type": "function_call", "name": "shell"}},
            {"type": "response_item", "timestamp": ts, "payload": {"type": "function_call_output", "output": "ok"}},
            {"type": "event_msg", "timestamp": ts, "payload": {"type": "token_count", "input_tokens": 1, "output_tokens": 1}},
            {"type": "event_msg", "timestamp": ts, "payload": {"type": "task_complete", "cwd": str(cwd)}},
        ]
    recs += [{"type": "world_state", "timestamp": ts, "payload": {"cwd": str(cwd)}},
             {"type": "turn_context", "timestamp": ts, "payload": {"context_window": 200000}}]
    (d / f"rollout-{ts[:19].replace(':', '-')}-{sid}.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in recs), encoding="utf-8")


async def run_codex() -> None:
    import shutil as _shutil

    from sessiontree.adapters import available_adapters, get_adapter
    from sessiontree.tree import build_forest

    CX = Path("/tmp/sessiontree-codex-root")
    _shutil.rmtree(CX, ignore_errors=True)
    CX.mkdir(parents=True)
    cwd_a = Path("/tmp/sessiontree-codex-proj-a").resolve()  # resolved: macOS /tmp -> /private/tmp, matches Path.cwd()
    cwd_b = Path("/tmp/sessiontree-codex-proj-b").resolve()
    cwd_a.mkdir(exist_ok=True)
    cwd_b.mkdir(exist_ok=True)
    make_codex_session(CX, "cx-root-1", cwd_a, "2026-08-01T10:00:00.000Z", ["Codex第一问", "Codex第二问"])
    make_codex_session(CX, "cx-b-1", cwd_b, "2026-08-01T11:00:00.000Z", ["B项目提问"])
    make_codex_session(CX, "cx-branch-1", cwd_a, "2026-08-01T12:00:00.000Z", ["子分支提问"],
                       parent="cx-root-1")
    # noise-only session: no user turns -> dropped
    (CX / "sessions" / "2026" / "08" / "01" / "rollout-2026-08-01T09-00-00-cx-empty-1.jsonl").write_text(
        "\n".join([
            json.dumps({"type": "session_meta", "timestamp": "2026-08-01T09:00:00.000Z",
                        "payload": {"session_id": "cx-empty-1", "cwd": str(cwd_a), "id": "i1",
                                    "source": "cli", "thread_source": "user"}}),
            json.dumps({"type": "event_msg", "timestamp": "2026-08-01T09:00:00.000Z",
                        "payload": {"type": "token_count", "input_tokens": 1, "output_tokens": 1}}),
        ]), encoding="utf-8")
    os.environ["SESSIONTREE_CODEX_SESSIONS"] = str(CX)
    old = time.time() - 3600  # not active: no enter-confirm on resume
    for f in CX.rglob("*.jsonl"):
        os.utime(f, (old, old))
    FAKE_CX = Path("/tmp/sessiontree-test-bin/fakecodex")
    FAKE_CX.write_text('#!/bin/sh\necho "$@" > /tmp/sessiontree-codex-args\necho "cwd=$(pwd)" >> /tmp/sessiontree-codex-args\n')
    FAKE_CX.chmod(0o755)
    os.environ["SESSIONTREE_CODEX_BIN"] = str(FAKE_CX)
    adapter = get_adapter("codex")

    # projects grouped by cwd
    assert adapter.list_projects() == [cwd_a, cwd_b], f"按 cwd 分组: {adapter.list_projects()}"
    sa = adapter.scan_project(cwd_a)
    sb = adapter.scan_project(cwd_b)
    assert [s.session_id for s in sa] == ["cx-root-1", "cx-branch-1"], "cwd-a 视角两个会话"
    assert [s.session_id for s in sb] == ["cx-b-1"], "cwd-b 视角一个会话"

    root = next(s for s in sa if s.session_id == "cx-root-1")
    assert root.cwd == str(cwd_a) and root.session_id == "cx-root-1"
    assert root.message_count == 2, f"噪音记录不应计轮次: {root.message_count}"
    assert root.first_user_text == "Codex第一问"
    assert [t.text for t in adapter.user_turns(root)] == ["Codex第一问", "Codex第二问"]
    assert adapter.preview_user_texts(root) == ["Codex第一问", "Codex第二问"]
    assert root.last_timestamp is not None, "wrapper timestamp 应被解析"
    assert root.ai_title is None and root.custom_title is None, "Codex 无标题字段"
    assert root.forked_from_session is None

    branch = next(s for s in sa if s.session_id == "cx-branch-1")
    assert branch.forked_from_session == "cx-root-1", "防御性 parent_session_id 解析"
    roots = build_forest(sa + sb, State())
    rn = next(r for r in roots if r.session_id == "cx-root-1")
    assert any(c.session_id == "cx-branch-1" for c in rn.children), "未来谱系字段免费成树"

    # detection + whitelist
    names = [a.name for a in available_adapters([])]
    assert "codex" in names, f"探测应含 codex: {names}"
    assert [a.name for a in available_adapters(["codex"])] == ["codex"]

    # resolve_project: full path or basename; cwd exact match
    assert adapter.resolve_project("sessiontree-codex-proj-a") == cwd_a, "按 basename 匹配"
    assert adapter.resolve_project(str(cwd_b)) == cwd_b, "按全路径匹配"
    assert adapter.resolve_project("no-such-project") is None
    old_cwd = os.getcwd()
    try:
        os.chdir(cwd_b)
        assert adapter.resolve_project(None) == cwd_b, "无参按当前目录精确匹配"
    finally:
        os.chdir(old_cwd)

    # spawn: codex resume <id> / codex fork <id> (subcommand style, §31)
    Path("/tmp/sessiontree-codex-args").write_text("")
    app = SessionTreeApp(project_dir=cwd_a, state=State(), adapter=adapter, adapters=[adapter])
    async with app.run_test(size=(120, 40)) as pilot:
        assert "[Codex]" in app.sub_title
        tree = app.query_one("#tree", Tree)
        tree.move_cursor(find(tree.root, "Codex第一问"))
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-codex-args").read_text()
        assert "resume cx-root-1" in args, f"Codex resume 参数错误: {args!r}"
        Path("/tmp/sessiontree-codex-args").write_text("")
        tree.move_cursor(find(tree.root, "Codex第一问"))
        await pilot.press("f")
        await pilot.pause()
        await pilot.press("enter")  # skip fork naming
        await pilot.pause(0.3)
        args = Path("/tmp/sessiontree-codex-args").read_text()
        assert "fork cx-root-1" in args, f"Codex fork 参数错误: {args!r}"
    print("CODEX TESTS PASSED")


def make_codex_item_session(root: Path, sid: str, cwd: Path, ts: str, turns: list[str]) -> None:
    """Rollout in the newer shape: prompts are event_msg/item_completed UserMessage items, no user_message."""
    d = root / "sessions" / "2026" / "12" / "01"
    d.mkdir(parents=True, exist_ok=True)
    recs = [{"type": "session_meta", "timestamp": ts, "payload": {
        "session_id": sid, "id": sid, "cwd": str(cwd), "source": "cli", "thread_source": "user"}},
        {"type": "response_item", "timestamp": ts, "payload": {
            "type": "message", "role": "user",
            "content": [{"type": "input_text", "text": "# AGENTS.md instructions 不算轮次"}]}}]
    for i, t in enumerate(turns):
        recs += [
            {"type": "event_msg", "timestamp": ts, "payload": {"type": "item_completed", "item": {
                "type": "UserMessage", "id": f"u{i}", "content": [{"type": "text", "text": t}]}}},
            {"type": "event_msg", "timestamp": ts, "payload": {"type": "item_completed", "item": {
                "type": "AgentMessage", "id": f"a{i}", "content": [{"type": "Text", "text": f"答复{i}"}]}}},
            {"type": "event_msg", "timestamp": ts, "payload": {"type": "item_completed", "item": {
                "type": "CommandExecution", "id": f"c{i}", "command": ["ls"]}}},
        ]
    (d / f"rollout-{ts[:19].replace(':', '-')}-{sid}.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in recs), encoding="utf-8")


async def run_codex_items() -> None:
    import shutil as _shutil

    from sessiontree.adapters import get_adapter

    CX = Path("/tmp/sessiontree-codex-items-root")
    _shutil.rmtree(CX, ignore_errors=True)
    CX.mkdir(parents=True)
    cwd = Path("/tmp/sessiontree-codex-items-proj").resolve()
    cwd.mkdir(exist_ok=True)
    make_codex_item_session(CX, "cx-item-1", cwd, "2026-12-01T10:00:00.000Z", ["Item第一问", "Item第二问"])
    saved = os.environ.get("SESSIONTREE_CODEX_SESSIONS")
    os.environ["SESSIONTREE_CODEX_SESSIONS"] = str(CX)
    try:
        adapter = get_adapter("codex")
        assert adapter.list_projects() == [cwd], f"UserMessage 会话应被识别: {adapter.list_projects()}"
        (s,) = adapter.scan_project(cwd)
        assert s.message_count == 2, f"仅 UserMessage 计轮次: {s.message_count}"
        assert s.first_user_text == "Item第一问"
        assert [t.text for t in adapter.user_turns(s)] == ["Item第一问", "Item第二问"]
        assert adapter.preview_user_texts(s) == ["Item第一问", "Item第二问"]
    finally:
        if saved is None:
            os.environ.pop("SESSIONTREE_CODEX_SESSIONS", None)
        else:
            os.environ["SESSIONTREE_CODEX_SESSIONS"] = saved
    print("CODEX ITEM TESTS PASSED")


async def run_codex_forks() -> None:
    import shutil as _shutil

    from sessiontree.adapters import get_adapter
    from sessiontree.tree import build_forest

    CX = Path("/tmp/sessiontree-codex-forks-root")
    _shutil.rmtree(CX, ignore_errors=True)
    CX.mkdir(parents=True)
    cwd = Path("/tmp/sessiontree-codex-forks-proj").resolve()
    cwd.mkdir(exist_ok=True)
    make_codex_session(CX, "cx-f-root", cwd, "2026-08-01T10:00:00.000Z", ["主线提问"])
    make_codex_session(CX, "cx-f-side", cwd, "2026-08-01T11:00:00.000Z", ["侧聊提问"],
                       extra={"forked_from_id": "cx-f-root", "forked_from_ordinal_exclusive": 12,
                              "thread_source": "tui_side_chat"})
    make_codex_session(CX, "cx-f-grand", cwd, "2026-08-01T12:00:00.000Z", ["孙分支提问"],
                       extra={"forked_from_id": "cx-f-side", "forked_from_ordinal_exclusive": 20})
    # subagent threads reuse the parent's session_id and are internal: they must not show up
    make_codex_session(CX, "cx-f-root", cwd, "2026-08-01T10:30:00.000Z", ["子代理任务"],
                       extra={"id": "cx-f-sub", "forked_from_id": "cx-f-root", "parent_thread_id": "cx-f-root",
                              "thread_source": "subagent"})
    saved = os.environ.get("SESSIONTREE_CODEX_SESSIONS")
    os.environ["SESSIONTREE_CODEX_SESSIONS"] = str(CX)
    try:
        adapter = get_adapter("codex")
        sessions = adapter.scan_project(cwd)
        assert sorted(s.session_id for s in sessions) == ["cx-f-grand", "cx-f-root", "cx-f-side"], \
            f"子代理线程应被过滤: {[s.session_id for s in sessions]}"
        by_id = {s.session_id: s for s in sessions}
        assert by_id["cx-f-root"].forked_from_session is None
        assert by_id["cx-f-side"].forked_from_session == "cx-f-root", "forked_from_id 应成为谱系父"
        assert by_id["cx-f-grand"].forked_from_session == "cx-f-side"
        assert by_id["cx-f-root"].message_count == 1, "子代理的提问不应计入主线"
        roots = build_forest(sessions, State())
        assert [r.session_id for r in roots] == ["cx-f-root"], "只有主线是根"
        side = roots[0].children
        assert [c.session_id for c in side] == ["cx-f-side"] and not side[0].orphan
        assert [c.session_id for c in side[0].children] == ["cx-f-grand"], "三层嵌套应成树"
    finally:
        if saved is None:
            os.environ.pop("SESSIONTREE_CODEX_SESSIONS", None)
        else:
            os.environ["SESSIONTREE_CODEX_SESSIONS"] = saved
    print("CODEX FORK TESTS PASSED")


async def run_analyze() -> None:
    import shutil as _shutil

    from textual.widgets import Static as _Static

    from sessiontree.adapters import get_adapter
    from sessiontree.state import State
    import sessiontree.adapters.qoder as PQ

    os.environ["SESSIONTREE_SUMMARIES"] = "1"  # this group tests the summary
    AX = Path("/tmp/sessiontree-analyze-proj")
    _shutil.rmtree(AX, ignore_errors=True)
    AX.mkdir(parents=True)
    _shutil.rmtree(os.environ["SESSIONTREE_DATA_DIR"], ignore_errors=True)  # fresh cache

    # aa = mainline root; bb = fork whose file carries aa's copied prefix
    # (real Qoder fork shape: the copy keeps record uuids / assistant message
    # ids, so the uuid-intersection rule must cut it, §34.4 Q3).
    U_MAIN = "u-main"
    M_MAIN = "m-main"

    def user_rec(sid, uuid_, text, forked=None):
        r = {"type": "user", "uuid": uuid_, "timestamp": "2026-07-28T09:00:00.000Z",
             "sessionId": sid, "message": {"role": "user", "content": text}, "cwd": str(AX)}
        if forked:
            r["forkedFrom"] = {"sessionId": "aa-1", "messageUuid": forked}
        return r

    def asst_rec(sid, mid, text):
        return {"type": "assistant", "uuid": f"u-{mid}", "timestamp": "2026-07-28T09:01:00.000Z",
                "sessionId": sid, "message": {"id": mid, "role": "assistant",
                                              "content": [{"type": "text", "text": text}]}}

    (AX / "aa-1.jsonl").write_text("\n".join(json.dumps(r) for r in [
        user_rec("aa-1", U_MAIN, "主线提问"),
        asst_rec("aa-1", M_MAIN, "主线回复"),
        {"type": "ai-title", "sessionId": "aa-1", "aiTitle": "分析主线"},
    ]), encoding="utf-8")
    (AX / "bb-1.jsonl").write_text("\n".join(json.dumps(r) for r in [
        user_rec("bb-1", U_MAIN, "主线提问", forked=U_MAIN),  # fork marker + copied user rec
        asst_rec("bb-1", M_MAIN, "主线回复"),                  # copied assistant rec
        user_rec("bb-1", "u-own", "分支自有提问"),
        asst_rec("bb-1", "m-own", "分支自有回复"),
        {"type": "ai-title", "sessionId": "bb-1", "aiTitle": "分析分支"},
    ]), encoding="utf-8")
    old = time.time() - 3600
    for f in AX.glob("*.jsonl"):
        os.utime(f, (old, old))
    os.environ["SESSIONTREE_QODER_PROJECTS"] = str(AX)

    LOG = Path("/tmp/sessiontree-ask-log.txt")
    LOG.write_text("")
    FAKE = Path("/tmp/sessiontree-test-bin/fakeask")
    FAKE.write_text('#!/bin/sh\n'
                    'echo "=== CALL ===" >> /tmp/sessiontree-ask-log.txt\n'
                    'echo "$@" >> /tmp/sessiontree-ask-log.txt\n'
                    'sleep 0.15\n'
                    'echo "ONE-LINE-摘要:修了bug"\n')
    FAKE.chmod(0o755)
    old_bin = PQ.QODER_BIN
    PQ.QODER_BIN = str(FAKE)

    def calls() -> list[str]:
        return LOG.read_text(encoding="utf-8").split("=== CALL ===")[1:]

    # data-level truncation: bb's own content excludes the copied prefix
    adapter = get_adapter("qoder")
    aa_meta = adapter.parse_session_file(AX / "aa-1.jsonl")
    bb_meta = adapter.parse_session_file(AX / "bb-1.jsonl")
    own = adapter.conversation_turns(bb_meta, exclude_ids=adapter.conversation_ids(aa_meta.path))
    assert [t.text for t in own] == ["分支自有提问", "分支自有回复"], f"截断后应只剩自有内容: {own}"

    try:
        # 两级开关(v3.4):全局默认开(config enabled=true),每会话默认关(x 开启)
        shows = {bd.key: bd.show for bd in SessionTreeApp.BINDINGS}
        assert shows.get("x") is True, "x 键应显示在 footer"
        app = SessionTreeApp(project_dir=AX, state=State())
        async with app.run_test(size=(120, 40)) as pilot:
            tree = app.query_one("#tree", Tree)
            preview = app.query_one("#preview", _Static)
            await pilot.pause(0.2)
            await pilot.pause(0.8)  # 防抖窗口内也不得生成(会话默认关)
            assert len(calls()) == 0, "默认(未 x 开启)不应生成"
            assert "摘要已关闭" in str(preview.render()), "未开启会话应在预览区提示"

            # x 开启当前会话 → 防抖 0.4s → 懒生成 → 预览区出现一行摘要
            await pilot.press("x")
            await pilot.pause(0.2)
            for _ in range(50):
                await pilot.pause(0.1)
                if "ONE-LINE-摘要" in str(preview.render()):
                    break
            pv = str(preview.render())
            assert "ONE-LINE-摘要" in pv, f"x 开启后应生成摘要: {pv!r}"
            assert "✎" in pv and "aa-1" in pv, "摘要行应带标记与 session id"
            assert "主线提问" in pv, "原有首尾消息应保留"
            cs = calls()
            assert len(cs) == 1, f"只应生成当前节点: {len(cs)}"
            assert "一句话" in cs[0], "prompt 应要求一句话总结"

            # 移到分支(未 x 开启)→ 不生成,预览提示
            tree.move_cursor(find(tree.root, "分析分支"))
            await pilot.pause(0.6)
            assert len(calls()) == 1, "未 x 开启的会话不应生成"
            assert "摘要已关闭" in str(preview.render()), "未开启分支应提示"

            # x 开启分支 → 生成,拷贝前缀剔除
            await pilot.press("x")
            await pilot.pause(0.2)
            for _ in range(50):
                await pilot.pause(0.1)
                if "bb-1" in str(preview.render()) and "ONE-LINE-摘要" in str(preview.render()):
                    break
            cs = calls()
            assert len(cs) == 2, f"分支 x 开启后也应生成: {len(cs)}"
            assert "主线提问" not in cs[1] and "分支自有提问" in cs[1], \
                f"支线 prompt 应剔除拷贝前缀: {cs[1][:160]}"

            # 缓存命中:移回 aa 不再调用
            tree.move_cursor(find(tree.root, "分析主线"))
            await pilot.pause(0.6)
            assert len(calls()) == 2, "缓存命中不应再调用 CLI"
            assert "ONE-LINE-摘要" in str(preview.render()), "缓存摘要应秒显"

            # 防抖:快速上下移动只生成最终停留的节点(都已缓存 → 零新增)
            n0 = len(calls())
            for _ in range(5):
                tree.move_cursor(find(tree.root, "分析分支"))
                await pilot.pause(0.05)
                tree.move_cursor(find(tree.root, "分析主线"))
                await pilot.pause(0.05)
            await pilot.pause(1.0)
            assert len(calls()) == n0, f"快速移动不应逐个生成: {len(calls()) - n0}"

            # 失败态:坏 fake + bb 过期(x 仍开)→ 预览显示失败提示
            FAKE.write_text('#!/bin/sh\necho "boom" >&2\nexit 1\n')
            FAKE.chmod(0o755)
            with (AX / "bb-1.jsonl").open("a", encoding="utf-8") as fh:
                fh.write("\n" + json.dumps(user_rec("bb-1", "u-new", "新增提问")))
            tree.move_cursor(find(tree.root, "分析分支"))
            await pilot.pause(0.2)
            for _ in range(50):
                await pilot.pause(0.1)
                if "生成失败" in str(preview.render()):
                    break
            assert "生成失败" in str(preview.render()), "生成失败应在预览区提示"

            # 旧面板键已移除:a 键无任何反应(不弹窗不崩)
            await pilot.press("a")
            await pilot.pause(0.2)
            assert len(app.screen_stack) == 1, "a 键应无效果"

            # x 键:关闭 aa 摘要 → 提示;再开 → 缓存秒开不重新生成
            tree.move_cursor(find(tree.root, "分析主线"))
            await pilot.pause(0.3)
            assert "ONE-LINE-摘要" in str(preview.render()), "前置:aa 有缓存摘要"
            await pilot.press("x")
            await pilot.pause()
            assert "摘要已关闭" in str(preview.render()), "x 应关闭本会话摘要并提示"
            assert "ONE-LINE-摘要" not in str(preview.render()), "关闭后不应显示摘要"
            await pilot.press("x")
            await pilot.pause()
            assert "ONE-LINE-摘要" in str(preview.render()), "再按 x 应恢复显示缓存摘要"
            assert len(calls()) == 2, "恢复显示不应重新生成(坏 fake 不记日志,2 = aa+bb 正常调用)"

            # 全拷贝 fork 会话(自有 turns 为空):x 开启 → 跳过生成、不显示摘要
            cc = "cc-1"
            (AX / f"{cc}.jsonl").write_text("\n".join(json.dumps(r) for r in [
                user_rec(cc, U_MAIN, "主线提问", forked=U_MAIN),  # 只有主线拷贝
                asst_rec(cc, M_MAIN, "主线回复"),
                {"type": "ai-title", "sessionId": cc, "aiTitle": "空壳会话"},
            ]), encoding="utf-8")
            os.utime(AX / f"{cc}.jsonl", (old, old))
            app.reload()
            await pilot.pause(0.2)
            n0 = len(calls())
            tree.move_cursor(find(tree.root, "空壳会话"))
            await pilot.pause(0.3)
            assert "摘要已关闭" in str(preview.render()), "空壳会话未 x 开启应提示"
            await pilot.press("x")
            await pilot.pause(1.0)
            assert len(calls()) == n0, "无自有内容不应触发生成调用"
            assert "ONE-LINE-摘要" not in str(preview.render()), "空会话不应显示摘要"

            # 全局关:预览显示全局提示,不显示已有缓存
            app.state.set_summary("off")
            tree.move_cursor(find(tree.root, "分析主线"))
            await pilot.pause(0.3)
            assert "摘要已关闭" in str(preview.render()), "全局关应显示提示"
            assert "ONE-LINE-摘要" not in str(preview.render()), "全局关不应显示摘要"
            app.state.set_summary("on")
            tree.move_cursor(find(tree.root, "分析分支"))  # 先移走再移回,触发高亮
            await pilot.pause(0.2)
            tree.move_cursor(find(tree.root, "分析主线"))
            await pilot.pause(0.3)
            assert "ONE-LINE-摘要" in str(preview.render()), "恢复全局开后摘要应回来"
    finally:
        PQ.QODER_BIN = old_bin
    print("ANALYZE TESTS PASSED")


def tr_probe(scr) -> bool:
    from sessiontree.i18n import tr as _tr
    return scr.title_text == _tr("fork.name.title")


async def run_deepseek() -> None:
    import shutil
    import zstandard

    from sessiontree.adapters import get_adapter
    from sessiontree.tree import build_forest

    DSH = Path("/tmp/sessiontree-test-dsh")
    PROJ_DSH = Path("/tmp/sessiontree-dsh-proj")
    shutil.rmtree(DSH, ignore_errors=True)
    slug = "-tmp-sessiontree-dsh-proj-"
    for sid in ("session-aaaa", "session-bbbb", "session-cccc", "session-dddd"):
        (DSH / "sessions" / slug / sid).mkdir(parents=True)
    (DSH / "storages").mkdir(parents=True)
    (DSH / "storages" / "workspace.json").write_text(json.dumps({
        "tables": {"workspaces": {"w1": {
            "path": str(PROJ_DSH), "title": "dsh-proj",
            "sessionIds": ["session-aaaa", "session-bbbb", "session-cccc", "session-dddd"],
            "archivedSessionIds": [],
        }}},
    }))
    old_home = os.environ.get("SESSIONTREE_DEEPSEEK_HOME")
    os.environ["SESSIONTREE_DEEPSEEK_HOME"] = str(DSH)

    def write_session(sid, parent=None, title=None, subagent=False):
        header = {"type": "session", "version": 0, "id": sid, "createdAt": 1,
                  "cwd": str(PROJ_DSH)}
        if parent:
            header["parentSession"] = parent
        if subagent:
            header["origin"] = "subagent"
        recs = [header,
                {"type": "agent/inbox/spliced", "seq": 0, "time": 1000,
                 "data": {"inserted": [{"role": "user",
                                        "content": [{"type": "text", "text": f"{sid} 的问题"}],
                                        "source": {"kind": "user"}}]}},
                {"type": "user/message", "seq": 1, "time": 1500,
                 "data": {"content": [{"type": "text", "text": f"{sid} 第二条"}]}}]
        if title:
            recs.append({"type": "session/title", "seq": 2, "time": 2000,
                         "data": {"title": title}})
        raw = "\n".join(json.dumps(r) for r in recs).encode()
        comp = zstandard.ZstdCompressor()
        with (DSH / "sessions" / slug / sid / "session.jsonl.zstd").open("wb") as f:
            f.write(comp.compress(raw))
            f.write(comp.compress(b""))  # dsh appends frames; multi-frame must decode

    write_session("session-aaaa", title="主线标题")
    write_session("session-bbbb", parent="session-aaaa", title="分支标题")
    write_session("session-cccc", title="另一主线")
    write_session("session-dddd", title="子agent", subagent=True)

    d = get_adapter("deepseek")
    try:
        assert d.is_available()
        projs = d.list_projects()
        assert projs == [PROJ_DSH], f"项目列表错误: {projs}"
        sessions = d.scan_project(PROJ_DSH)
        by_id = {s.session_id: s for s in sessions}
        assert len(sessions) == 3, f"subagent 应被过滤,实际 {len(sessions)}"
        assert by_id["session-aaaa"].ai_title == "主线标题"
        assert by_id["session-bbbb"].forked_from_session == "session-aaaa", "parentSession 应还原 fork"
        assert by_id["session-bbbb"].message_count == 2
        turns = d.user_turns(by_id["session-aaaa"])
        assert len(turns) == 2 and turns[0].text == "session-aaaa 的问题", turns
        forest = build_forest(sessions, State())
        assert len(forest) == 2, "应 2 根(主+分支挂主线)"
        ids = {s.session_id: s for s in forest}
        assert "session-bbbb" in {c.session_id for c in ids["session-aaaa"].children}, "分支应挂主线下"
    finally:
        if old_home is None:
            os.environ.pop("SESSIONTREE_DEEPSEEK_HOME", None)
        else:
            os.environ["SESSIONTREE_DEEPSEEK_HOME"] = old_home
    print("DEEPSEEK TESTS PASSED")


async def run_home() -> None:
    from sessiontree.app import HomeScreen

    a, b, c = setup()
    os.environ["SESSIONTREE_QODER_PROJECTS"] = str(PROJ_ROOT)  # earlier groups pollute this
    app = SessionTreeApp(project_dir=PROJ, state=State(), open_home=True)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert isinstance(app.screen, HomeScreen), "open_home=True 应进入主界面"
        home = app.screen
        # 预扫描完成后最近项目列表就绪
        await pilot.pause(0.5)
        assert home._scan_done, "预扫描应完成"
        assert len(home._projects) == 1, "应有 1 个项目"
        assert len(home._visible_projects()) == 1, "全部模式应显示该项目"
        # Tab 循环 harness 选择器(全部 → qoder → 全部)
        await pilot.press("tab")
        await pilot.pause()
        assert home._hsel == 1, "Tab 应切到 qoder"
        assert len(home._visible_projects()) == 1, "qoder 模式下应有 1 个项目"
        await pilot.press("tab")
        await pilot.pause()
        assert home._hsel == 0, "Tab 应循环回全部"
        # 移动 + Enter 进入项目:回主界面,树可用
        await pilot.press("down")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()
        assert not isinstance(app.screen, HomeScreen), "Enter 应离开主界面"
        tree = app.query_one("#tree", Tree)
        assert len(tree.root.children) == 2, "树应已构建"
    print("HOME TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(run_all())
    asyncio.run(run_petals())
    asyncio.run(run_art())
    asyncio.run(run_dialog())
    asyncio.run(run_gif())
    test_cc_normalize_and_slug()
    asyncio.run(run_cc())
    asyncio.run(run_multi())
    asyncio.run(run_opencode())
    asyncio.run(run_mimocode())
    asyncio.run(run_sidecar())
    asyncio.run(run_hermes())
    asyncio.run(run_codebuddy())
    asyncio.run(run_pi())
    asyncio.run(run_rename())
    asyncio.run(run_ux27())
    asyncio.run(run_search())
    asyncio.run(run_codex())
    asyncio.run(run_codex_items())
    asyncio.run(run_codex_forks())
    asyncio.run(run_analyze())
    asyncio.run(run_deepseek())
    asyncio.run(run_home())
