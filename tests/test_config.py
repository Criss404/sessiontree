import asyncio, json, os, shutil, pathlib, uuid
from datetime import datetime, timezone
DATA='/tmp/st-cfg-test'
shutil.rmtree(DATA, ignore_errors=True)
os.environ['SESSIONTREE_DATA_DIR']=DATA
os.makedirs(DATA)

# synthetic Qoder store: TUI checks must not depend on the developer's real sessions
QODER_ROOT = pathlib.Path(DATA) / 'qoder-projects'
QODER_PROJ = QODER_ROOT / 'st-config-test'
QODER_PROJ.mkdir(parents=True)
SID = 'st-cfg-session'
ts = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')
(QODER_PROJ / f'{SID}.jsonl').write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in [
    {'type': 'user', 'uuid': str(uuid.uuid4()), 'timestamp': ts, 'sessionId': SID,
     'message': {'role': 'user', 'content': '配置测试问题'}, 'cwd': str(QODER_PROJ)},
    {'type': 'ai-title', 'sessionId': SID, 'aiTitle': '配置测试会话'},
]), encoding='utf-8')
os.environ['SESSIONTREE_QODER_PROJECTS'] = str(QODER_ROOT)

# 1. init-config generates templates, idempotent
from sessiontree.cli import main
assert main(['--init-config'])==0
assert pathlib.Path(DATA,'config.toml').is_file() and pathlib.Path(DATA,'theme.tcss').is_file()
assert main(['--init-config'])==0  # no overwrite
print('init-config OK')

# 2. custom config applied
pathlib.Path(DATA,'config.toml').write_text('''
[icons]
active = "🔥"
[colors]
active = "magenta"
[ui]
preview_lines = 1
label_max = 10
[format]
node = "{count}|{label}{marks}"
''', encoding='utf-8')
pathlib.Path(DATA,'theme.tcss').write_text('#preview { height: 5; }', encoding='utf-8')

import importlib, sessiontree.config as C
importlib.reload(C)
cfg = C.load_config()
assert cfg.error is None and cfg.icon('active')=='🔥' and cfg.ui('label_max')==10
print('config load OK')

# 3. app renders with custom template/icon
from sessiontree.app import SessionTreeApp
from sessiontree.state import State
from textual.widgets import Tree
PROJ = QODER_PROJ

async def t():
    app = SessionTreeApp(project_dir=PROJ, state=State())
    async with app.run_test(size=(100,30)) as pilot:
        tree = app.query_one('#tree', Tree)
        lbl = str(tree.root.children[0].label)
        print('node label:', repr(lbl))
        assert lbl.split('|')[0].isdigit(), '模板 {count}| 前缀未生效'
        assert '🔥' in lbl, '自定义活跃图标未生效'
        assert app.css_path and 'theme.tcss' in str(app.css_path[0]), 'tcss 未加载'
        # Ctrl+R reload
        await pilot.press('ctrl+r'); await pilot.pause()
        print('ctrl+r OK')
asyncio.run(t())

# 4. broken config falls back
pathlib.Path(DATA,'config.toml').write_text('[[[broken', encoding='utf-8')
importlib.reload(C)
cfg = C.load_config()
assert cfg.error and cfg.icon('active')=='●'
print('broken-config fallback OK')

# 4b. invalid numeric values fall back per-key (valid TOML, wrong type)
pathlib.Path(DATA,'config.toml').write_text('''
[ui]
active_window = "abc"
dialog_height = 0.4
[effects]
fps = "fast"
''', encoding='utf-8')
cfg = C.load_config()
assert cfg.error and 'ui.active_window' in cfg.error and 'effects.fps' in cfg.error, cfg.error
assert cfg.ui('active_window') == 120 and cfg.effect('fps') == 15, '坏值应回落默认'
assert cfg.ui('dialog_height') == 0.4, '同节合法值不应被牵连'
print('numeric fallback OK')

# 4c. invalid --project errors out instead of silently opening another project
assert main(['qoder','--project','zzz-no-such-project'])==1
assert main(['qoder','--print','--project','zzz-no-such-project'])==1
print('invalid --project OK')

# 4d. dash-leading slugs parse (real Qoder/CC form, /home/x -> -home-x; argparse
# would otherwise read them as flags and die before our error path)
assert main(['qoder','--project','-home-user-some-proj','--print'])==1
print('dash-leading --project OK')
print('ALL CONFIG TESTS PASSED')

# 5. skin system
import importlib, pathlib, asyncio
import sessiontree.config as C2
pathlib.Path(DATA,'config.toml').unlink()
importlib.reload(C2)
cfg = C2.load_config()
assert cfg.skin=='default' and cfg.icon('active')=='●'
cfg = C2.load_config(skin='sakura')
assert cfg.icon('active')=='❀' and cfg.color('active')=='hot_pink', '皮肤未生效'
cfg = C2.load_config(skin='nonexist')
assert cfg.skin=='default' and cfg.error, '未知皮肤应回退并报错'
# user override beats skin
pathlib.Path(DATA,'config.toml').write_text('[icons]\nactive = "★"\n', encoding='utf-8')
cfg = C2.load_config(skin='sakura')
assert cfg.icon('active')=='★' and cfg.color('active')=='hot_pink', '用户覆盖优先级错误'
pathlib.Path(DATA,'config.toml').unlink()
print('skin merge OK')

# 6. t key cycles skin in TUI and persists to state
from sessiontree.app import SessionTreeApp as _App
from sessiontree.state import State as _State
from textual.widgets import Tree as _Tree
_PROJ = QODER_PROJ

async def t_skin():
    app = _App(project_dir=_PROJ, state=_State())
    async with app.run_test(size=(100,30)) as pilot:
        tree = app.query_one('#tree', _Tree)
        assert '●' in str(tree.root.children[0].label)
        # settings menu → skin row, right cycles live, Esc closes
        await pilot.press('s'); await pilot.pause()
        await pilot.press('right'); await pilot.pause()
        lbl = str(tree.root.children[0].label)
        assert '❀' in lbl, f'sakura 活跃图标未生效: {lbl!r}'
        assert 'sakura' in app.sub_title
        assert _State().skin()=='sakura', '皮肤未持久化'
        # left cycles back
        await pilot.press('left'); await pilot.pause()
        assert '●' in str(tree.root.children[0].label), '左键循环回 default 失败'
        await pilot.press('escape'); await pilot.pause()
asyncio.run(t_skin())
print('skin cycle OK')

# 7. language: right = pending only; Enter applies (+reopen settings after restart)
from sessiontree import i18n as _i18n
async def t_lang():
    _i18n.set_lang('zh')
    app = _App(project_dir=_PROJ, state=_State())
    async with app.run_test(size=(100,30)) as pilot:
        await pilot.press('s'); await pilot.pause()
        await pilot.press('down'); await pilot.press('right'); await pilot.pause()
        assert not app.restart, '右键只应改待定值,不应立即重启'
        await pilot.press('enter'); await pilot.pause()
    assert app.restart, '回车应应用语言并请求重启'
    assert app.reopen_settings, '重启后应重新打开设置窗口'
    assert _State().lang()=='en', '语言未持久化'
    # rebuilt class in en has English binding description
    from sessiontree.app import build_app_class
    _i18n.set_lang('en')
    AppEn = build_app_class()
    descs = [b.description for b in AppEn.BINDINGS]
    assert 'Fork' in descs, descs
    assert _i18n.tr('fmt.node') == '{label}{marks} ({count} msgs, {age})'
    _i18n.set_lang('zh')
asyncio.run(t_lang())
print('language switch OK')
print('ALL SKIN TESTS PASSED')

# 8. effects merge & enabled resolution
cfg = C2.load_config()
assert cfg.effect('enabled') == 'auto' and not cfg.effects_enabled(), 'default auto 应关闭'
cfg = C2.load_config(skin='sakura')
assert cfg.effects_enabled(), 'sakura auto 应开启'
assert '❀' in cfg.effect('chars') and cfg.effect('color') == 'pink1', '皮肤动效素材未生效'
pathlib.Path(DATA,'config.toml').write_text('[effects]\nenabled = "off"\n', encoding='utf-8')
cfg = C2.load_config(skin='sakura')
assert not cfg.effects_enabled(), '用户 off 应覆盖皮肤 auto'
pathlib.Path(DATA,'config.toml').write_text('[effects]\nenabled = "on"\nchars = ["★"]\nfps = 3\n', encoding='utf-8')
cfg = C2.load_config()
assert cfg.effects_enabled() and cfg.effect('chars') == ['★'] and cfg.effect('fps') == 3, '用户显式 effects 未生效'
pathlib.Path(DATA,'config.toml').unlink()
cfg = C2.load_config()
assert cfg.effect('fps') == 15 and cfg.effect('fall_speed') == 4, 'fps/fall_speed 默认值错误'
assert cfg.effects_enabled(override='on'), 'override on 应强制开启'
assert not C2.load_config(skin='sakura').effects_enabled(override='off'), 'override off 应强制关闭'
print('effects config OK')

# 9. art section merge
cfg = C2.load_config()
assert cfg.art('image') == '' and cfg.art('max_width') == 0.6 and cfg.art('dim') == 1.0 and cfg.art('crop') == 'full' and cfg.art('fps') == 10, 'art 默认值错误'
assert cfg.art('margin') == 1 and cfg.art('anchor') == 'bottom-right' and cfg.art('alpha_min') == 40, 'art 位置/阈值默认值错误'
assert cfg.effect('drift') == 1.2, 'effects drift 默认值错误'
pathlib.Path(DATA,'config.toml').write_text('[art]\nimage = "/tmp/x.png"\ndim = 0.3\ncrop = "head"\n', encoding='utf-8')
cfg = C2.load_config()
assert cfg.art('image') == '/tmp/x.png' and cfg.art('dim') == 0.3 and cfg.art('crop') == 'head', '用户 art 配置未生效'
pathlib.Path(DATA,'config.toml').unlink()
# per-skin art binding: [art.<skin>] overrides [art] under that skin only
pathlib.Path(DATA,'config.toml').write_text('[art]\nimage = "/tmp/global.png"\n\n[art.sakura]\nimage = "/tmp/miku.png"\ndim = 0.8\n', encoding='utf-8')
cfg = C2.load_config()
assert cfg.art('image') == '/tmp/global.png', '默认皮肤应用全局 art'
assert not any(isinstance(v, dict) for v in cfg.data['art'].values()), '嵌套皮肤表不应泄漏进值'
cfg = C2.load_config(skin='sakura')
assert cfg.art('image') == '/tmp/miku.png' and cfg.art('dim') == 0.8, 'sakura 皮肤级 art 未生效'
pathlib.Path(DATA,'config.toml').unlink()
print('art config OK')

# 10. penguin skin
cfg = C2.load_config(skin='penguin')
assert cfg.icon('active') == '❄' and cfg.color('active') == '#88c0d0', 'penguin 图标/配色未生效'
assert cfg.effects_enabled() and '❄' in cfg.effect('chars'), 'penguin 雪花动效未生效'
from sessiontree.config import skin_theme
assert skin_theme('penguin') == 'nord', 'penguin 主题映射错误'
print('penguin skin OK')

# 11. sailor skin: bundled example art ships with the package
cfg = C2.load_config(skin='sailor')
assert cfg.icon('active') == '✎' and cfg.color('active') == '#f7768e', 'sailor 图标/配色未生效'
assert cfg.effects_enabled() and '✦' in cfg.effect('chars'), 'sailor 星屑动效未生效'
assert skin_theme('sailor') == 'tokyo-night', 'sailor 主题映射错误'
art_path = pathlib.Path(cfg.art('image'))
assert art_path.name == 'sailor.png' and art_path.is_file(), f'内置立绘缺失: {art_path}'
assert cfg.art('margin') == 8, 'sailor 预设 margin 未生效'
# user overrides still beat the packaged preset
pathlib.Path(DATA,'config.toml').write_text('[art]\nimage = "/tmp/global.png"\n\n[art.sailor]\nimage = "/tmp/mine.png"\n', encoding='utf-8')
cfg = C2.load_config(skin='sailor')
assert cfg.art('image') == '/tmp/mine.png', '[art.sailor] 应覆盖内置立绘'
pathlib.Path(DATA,'config.toml').write_text('[art]\nimage = "/tmp/global.png"\n', encoding='utf-8')
cfg = C2.load_config(skin='sailor')
assert cfg.art('image') == '/tmp/global.png', '用户全局 [art] 应覆盖内置立绘'
pathlib.Path(DATA,'config.toml').unlink()
cfg = C2.load_config(skin='default')
assert cfg.art('image') == '', 'sailor 立绘不应泄漏到其他皮肤'
print('sailor skin OK')

# 12. command palette: off by default; toggling on in settings opens it via Ctrl+P
from textual.command import CommandPalette
async def t_pal():
    _i18n.set_lang('zh')
    app = _App(project_dir=_PROJ, state=_State())
    async with app.run_test(size=(100,30)) as pilot:
        assert not app.use_command_palette, '默认应禁用命令面板'
        await pilot.press('ctrl+p'); await pilot.pause()
        assert not isinstance(app.screen, CommandPalette), '禁用时 ctrl+p 不应打开'
        await pilot.press('s'); await pilot.pause()
        for _ in range(4):
            await pilot.press('down'); await pilot.pause()
        await pilot.press('right'); await pilot.pause()
        assert _State().palette() == 'on', '开启未持久化'
        assert app.use_command_palette, '开启应立即生效'
        await pilot.press('right'); await pilot.pause()
        assert _State().palette() == 'off', '开关应循环:再按一次应回关'
        await pilot.press('right'); await pilot.pause()
        assert _State().palette() == 'on', '开关应循环:第三次应回开'
        await pilot.press('escape'); await pilot.pause()
        await pilot.press('ctrl+p'); await pilot.pause()
        assert isinstance(app.screen, CommandPalette), '开启后 ctrl+p 应打开命令面板'
        await pilot.press('escape'); await pilot.pause()
asyncio.run(t_pal())
print('palette toggle OK')
print('ALL PALETTE TESTS PASSED')
