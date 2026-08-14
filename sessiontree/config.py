"""User configuration: config.toml loading with defaults and error fallback."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .i18n import tr
from .state import data_dir

DEFAULTS: dict = {
    "icons": {"active": "●", "orphan": "⚡断链", "archived": "📦"},
    "colors": {"active": "red", "orphan": "yellow", "archived": "dim", "meta": "dim"},
    "ui": {"preview_lines": 3, "label_max": 60, "active_window": 120, "transparent": False, "skin": "default", "dialog_height": 0.6},
    "format": {"node": ""},
    "effects": {"enabled": "auto", "fps": 15, "fall_speed": 4, "density": 0.008, "chars": ["·", "✻"], "color": "grey62", "drift": 1.2},
    "art": {"image": "", "max_width": 0.6, "dim": 1.0, "crop": "full", "fps": 10, "anchor": "bottom-right", "margin": 1, "alpha_min": 40, "shrink": "scale"},
    "agent": {"enabled": True, "prompt_template": "", "timeout": 120},
    "harness": {"enabled": []},
}

# 皮肤 = icons + colors + effects 素材预设包;用户 config.toml 中显式写的键永远优先于皮肤。
SKINS: dict[str, dict] = {
    "default": {"theme": "textual-dark"},
    "sakura": {
        "theme": "rose-pine",
        "effects_auto": True,
        "icons": {"active": "❀", "orphan": "🥀断链", "archived": "🍂"},
        "colors": {
            "active": "hot_pink",
            "orphan": "medium_purple",
            "archived": "grey58",
            "meta": "plum4",
        },
        "effects": {"chars": ["、", "·", "❀", "✿"], "color": "pink1"},
    },
    "penguin": {
        "theme": "nord",
        "effects_auto": True,
        "icons": {"active": "❄", "orphan": "🧊断链", "archived": "🐧"},
        "colors": {
            "active": "#88c0d0",
            "orphan": "#81a1c1",
            "archived": "grey58",
            "meta": "#7b88a1",
        },
        "effects": {"chars": ["·", "❄", "❆", "✻"], "color": "#d8dee9"},
    },
    # 开源实例皮肤:唯一自带立绘的内置皮肤(作者 AI 生成原创角色,随 MIT 分发)
    "sailor": {
        "theme": "tokyo-night",
        "effects_auto": True,
        "icons": {"active": "✎", "orphan": "⚓断链", "archived": "📚"},
        "colors": {
            "active": "#f7768e",
            "orphan": "#e0af68",
            "archived": "grey58",
            "meta": "#565f89",
        },
        "effects": {"chars": ["·", "✦", "✧", "˚"], "color": "#c0caf5"},
        "art": {"image": str(Path(__file__).parent / "assets" / "sailor.png"), "margin": 8},
    },
    # 青色皮肤:与启动主页的品牌青色一致(主题 sessiontree-cyan 在 app.py 注册)
    "cyan": {
        "theme": "sessiontree-cyan",
        "effects_auto": True,
        "icons": {"active": "❋", "orphan": "✧断链", "archived": "✎"},
        "colors": {
            "active": "#00c8e8",
            "orphan": "#7fd0e8",
            "archived": "grey58",
            "meta": "#5c9aa8",
        },
        "effects": {"chars": ["·", "✧", "˚", "❋"], "color": "#7fe8ff"},
    },
}

SKIN_ORDER = list(SKINS)


def skin_theme(name: str) -> str:
    return SKINS.get(name, {}).get("theme", "textual-dark")

CONFIG_TEMPLATE = """\
# sessiontree 界面配置(删除任意行即回落默认值;语法错误整体回退默认并在界面提示)
# 生效方式:启动时读取;TUI 内按 Ctrl+R 重载,按 s 打开设置(切皮肤/语言)。
# 优先级:你在此显式写的键 > 皮肤预设 > 内置默认。icons/colors 默认注释,取消注释即覆盖皮肤。

[icons]
# active = "●"        # 活跃 session 标记(近 active_window 秒内有写入)
# orphan = "⚡断链"    # 父 session 文件缺失
# archived = "📦"     # 已归档标记(前置图标,v 显示归档时可见)

[colors]
# 可用值:Textual/rich 颜色名或十六进制,如 "red" "#ff79c6" "bold magenta"
# active = "red"
# orphan = "yellow"
# archived = "dim"
# meta = "dim"         # 消息数/时间等元信息

[ui]
skin = "default"     # 皮肤:default / sakura / penguin / sailor;TUI 内按 s → 设置里切换(切换结果记在 state.json,优先于此处)
preview_lines = 3    # 预览面板首/尾各显示几条用户消息
label_max = 60       # 节点标签截断长度
active_window = 120  # 活跃判定窗口(秒)
transparent = false  # true = ANSI 透明模式,终端背景图(如动漫壁纸)透出
                     # 需在终端模拟器里设置背景图,如 Windows Terminal 的 backgroundImage
dialog_height = 0.6  # Tab 展开对话记录栏时占屏高比例(0.2-0.9)

[format]
# 节点行模板,可用字段:{label} {marks} {count} {age},可自由排列增删(注释状态时跟随界面语言)
# node = "{label}{marks} ({count}条, {age})"

[effects]
# 树区域背景动效(花瓣只落在空白格,不遮挡文字)
# enabled = "auto"    # auto = 跟随皮肤(sakura 樱花 / penguin 雪花 / sailor 星屑 开,default 关);"on"/"off" 强制开关
                      # TUI 内:s 设置菜单可切 auto/on/off(记 state.json,优先于此处)
# fps = 15            # 刷新帧率,只影响平滑度(SSH/老终端卡顿时调低)
# fall_speed = 4      # 下落速度(行/秒),与帧率无关
# density = 0.008     # 花瓣密度:数量 ≈ 树区域格数 × density
# chars = ["、", "·", "❀", "✿"]   # 花瓣字符,靠前的出现频率更高
# color = "pink1"     # 花瓣颜色
# drift = 1.2         # 横向漂移频率(次/秒),0 = 垂直下落

[art]
# 皮肤立绘:把透明底 PNG/GIF 转成四分块字符画,融合渲染进树区空白格(文字永远在上层)
# GIF/APNG 多帧图自动逐帧播放;皮肤级绑定写 [art.<皮肤名>] 子表,优先于此处全局值
# 制作:推荐 rembg 抠图(pip install rembg; rembg i -m isnet-anime in.jpg out.png)
# image = "~/Pictures/mychar.png"   # 立绘图片路径;不填 = 功能关闭
# max_width = 0.6     # 立绘最多占树区宽度比例
# dim = 1.0           # 亮度系数,调低变暗纹水印(如 0.5)
# crop = "full"       # full = 全身;head = 自动裁头肩(小窗口更耐看)
# fps = 10            # 动图播放帧率(静态图无效),上限 30
# anchor = "bottom-right"   # 立绘锚点:bottom-right / bottom-left
# margin = 1          # 立绘距锚定边(左/右)的格数,调大即向中间移
# alpha_min = 40      # 像素可见的 alpha 阈值(1-255),调大边缘更硬、噪点更少
# shrink = "scale"    # 对话栏展开压矮树时:scale = 立绘等比缩小;clip = 保持原大、下半身被遮挡
#
# [art.sakura]
# image = "~/Pictures/miku.png"     # 该皮肤专属立绘,切皮肤自动跟随

[harness]
# 多 harness 支持:留空或删除本节 = 自动探测所有已适配且本机存在数据的 harness
# (已适配:claude / codex / opencode / pi / qoder / mimocode / hermes / codebuddy)。
# 只想看其中几家时列出白名单,如:
# enabled = ["claude", "codex"]
# 命令行位置参数 `sessiontree <harness>` 可临时限定单家,不受此白名单约束。

[agent]
# 预览区会话一行摘要:enabled = 全局总开关(默认开);每个会话默认不生成,在树里选中会话按 x 开启后才生成(结果按会话缓存)。
# prompt_template 留空 = 内置一句话模板(跟随界面语言);自定义时写在这里。
# timeout = 单次摘要超时秒数(超时自动取消)
# enabled = true
# prompt_template = ""
# timeout = 120
"""

TCSS_TEMPLATE = """\
/* sessiontree 自定义样式(TCSS,Textual 的 CSS 方言)。存在即自动加载,覆盖内置样式。
   参考:https://textual.textualize.io/guide/CSS/  调试:改完按 Ctrl+R 重载 */

/* 预览面板:高度与边框 */
#preview {
    height: 9;
    border-top: solid $accent;
}

/* 树区域内边距 */
/* Tree { padding: 0 2; } */

/* 选中行高亮示例(取消注释生效)
Tree > .tree--cursor { background: #44475a; }
*/
"""


@dataclass
class Config:
    data: dict = field(default_factory=lambda: {k: dict(v) for k, v in DEFAULTS.items()})
    error: str | None = None
    skin: str = "default"

    def icon(self, name: str) -> str:
        return str(self.data["icons"].get(name, DEFAULTS["icons"][name]))

    def color(self, name: str) -> str:
        return str(self.data["colors"].get(name, DEFAULTS["colors"][name]))

    def ui(self, name: str):
        return self.data["ui"].get(name, DEFAULTS["ui"][name])

    def node_format(self) -> str:
        fmt = str(self.data["format"].get("node") or "")
        return fmt if "{label}" in fmt else tr("fmt.node")

    def effect(self, name: str):
        return self.data["effects"].get(name, DEFAULTS["effects"][name])

    def art(self, name: str):
        return self.data["art"].get(name, DEFAULTS["art"][name])

    def agent(self, name: str):
        return self.data["agent"].get(name, DEFAULTS["agent"][name])

    def harness_enabled(self) -> list[str]:
        val = self.data.get("harness", {}).get("enabled", [])
        return [str(x) for x in val] if isinstance(val, list) else []

    def effects_enabled(self, override: str | None = None) -> bool:
        mode = str(override or self.effect("enabled")).lower()
        if mode == "on":
            return True
        if mode == "off":
            return False
        return bool(SKINS.get(self.skin, {}).get("effects_auto", False))


def config_path() -> Path:
    return data_dir() / "config.toml"


def tcss_path() -> Path:
    return data_dir() / "theme.tcss"


def _coerce_numeric(section: str, merged: dict, bad: list[str]) -> None:
    """Numeric keys (per DEFAULTS) get cast to the default's type; a value
    that won't cast falls back to the default instead of crashing later."""
    for key, default in DEFAULTS[section].items():
        if isinstance(default, bool) or not isinstance(default, (int, float)):
            continue
        val = merged.get(key, default)
        if isinstance(val, bool):
            merged[key] = default
            bad.append(f"{section}.{key}")
            continue
        try:
            merged[key] = type(default)(val)
        except (TypeError, ValueError):
            merged[key] = default
            bad.append(f"{section}.{key}")


def load_config(skin: str | None = None) -> Config:
    """Three-layer merge: DEFAULTS < skin preset < user config.toml.

    `skin` (e.g. remembered choice from state.json) overrides [ui].skin.
    """
    cfg = Config()
    path = config_path()
    raw: dict = {}
    if path.is_file():
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            cfg.error = f"config.toml 解析失败,已回退默认: {exc}"
            raw = {}
    skin_name = skin or str(raw.get("ui", {}).get("skin", DEFAULTS["ui"]["skin"]) if isinstance(raw.get("ui"), dict) else DEFAULTS["ui"]["skin"])
    if skin_name not in SKINS:
        cfg.error = cfg.error or f"未知皮肤 '{skin_name}',已回退 default"
        skin_name = "default"
    cfg.skin = skin_name
    bad_keys: list[str] = []
    for section, defaults in DEFAULTS.items():
        merged = dict(defaults)
        merged.update(SKINS[skin_name].get(section, {}))
        user = raw.get(section)
        if isinstance(user, dict):
            if section == "art":
                # [art] scalars first, then the per-skin [art.<skin>] table wins
                merged.update({k: v for k, v in user.items() if not isinstance(v, dict)})
                skin_user = user.get(skin_name)
                if isinstance(skin_user, dict):
                    merged.update({k: v for k, v in skin_user.items() if not isinstance(v, dict)})
            else:
                merged.update(user)
        _coerce_numeric(section, merged, bad_keys)
        cfg.data[section] = merged
    if bad_keys:
        msg = f"config.toml 无效数值已回退默认: {', '.join(bad_keys)}"
        cfg.error = f"{cfg.error}; {msg}" if cfg.error else msg
    cfg.data["ui"]["skin"] = skin_name
    return cfg


def init_config_files() -> list[str]:
    """Write commented templates; never overwrite. Returns messages."""
    messages = []
    data_dir().mkdir(parents=True, exist_ok=True)
    for path, template in ((config_path(), CONFIG_TEMPLATE), (tcss_path(), TCSS_TEMPLATE)):
        if path.exists():
            messages.append(f"已存在,跳过: {path}")
        else:
            path.write_text(template, encoding="utf-8")
            messages.append(f"已生成: {path}")
    return messages
