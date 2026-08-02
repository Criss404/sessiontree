"""Character art: quadrant-block rendering of a skin image into blank tree cells.

Each terminal cell shows one of 16 Unicode quadrant chars with fg/bg
colors, giving 2x2 subpixels per cell (chafa-family technique). The art
is rebuilt on size change (height-fit, anchored bottom-right) and painted
only into blank cells, so tree text always stays on top. Multi-frame
images (GIF/APNG) become frame-cycled animations driven by an app timer.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image as PILImage, ImageSequence
from rich.style import Style
from textual.strip import Strip

from .effects import paint_blank_cell

ALPHA_MIN = 40
MAX_FRAMES = 60
# bit order: 1=top-left, 2=top-right, 4=bottom-left, 8=bottom-right
QUAD = {
    0: " ", 1: "▘", 2: "▝", 3: "▀", 4: "▖", 5: "▌", 6: "▞", 7: "▛",
    8: "▗", 9: "▚", 10: "▐", 11: "▜", 12: "▄", 13: "▙", 14: "▟", 15: "█",
}


def _head_box(img: PILImage.Image) -> tuple[int, int, int, int] | None:
    """Head/shoulders crop box from the alpha bounding box (top third)."""
    alpha = img.getchannel("A")
    bbox = alpha.getbbox()
    if not bbox:
        return None
    x0, y0, x1, y1 = bbox
    band_bottom = y0 + int((y1 - y0) * 0.34)
    cols = alpha.crop((x0, y0, x1, band_bottom)).getbbox()
    if not cols:
        return None
    cx0, cx1 = x0 + cols[0], x0 + cols[2]
    pad = int((cx1 - cx0) * 0.12)
    return (max(0, cx0 - pad), max(0, y0 - pad), min(img.width, cx1 + pad), band_bottom)


def load_art_image(path: str, crop: str = "full") -> list[PILImage.Image] | None:
    """Load frames (1+ for animations), aligned on a shared crop box; None if unreadable."""
    try:
        src = PILImage.open(Path(path).expanduser())
        frames = [f.convert("RGBA") for f in ImageSequence.Iterator(src)][:MAX_FRAMES]
    except Exception:
        return None
    boxes = [f.getchannel("A").getbbox() for f in frames]
    boxes = [b for b in boxes if b]
    if not boxes:
        return None  # fully transparent image carries no art
    # union bbox keeps animation frames aligned to one another
    union = (
        min(b[0] for b in boxes), min(b[1] for b in boxes),
        max(b[2] for b in boxes), max(b[3] for b in boxes),
    )
    frames = [f.crop(union) for f in frames]
    if crop == "head":
        box = _head_box(frames[0])
        if box:
            frames = [f.crop(box) for f in frames]
    return frames


class ArtField:
    """Static or frame-cycled quadrant-art layer, rebuilt on demand per size."""

    def __init__(
        self,
        frames: list[PILImage.Image] | PILImage.Image,
        max_width: float = 0.6,
        dim: float = 1.0,
        margin: int = 1,
        anchor: str = "bottom-right",
        alpha_min: int = ALPHA_MIN,
    ):
        self.frames = frames if isinstance(frames, list) else [frames]
        self.max_width = min(1.0, max(0.05, float(max_width)))
        self.dim = min(1.0, max(0.0, float(dim)))
        self.margin = max(0, int(margin))
        self.anchor = "bottom-left" if str(anchor) == "bottom-left" else "bottom-right"
        self.alpha_min = min(255, max(1, int(alpha_min)))
        self.size = (0, 0)
        self.grids: list[dict[int, list[tuple[int, str, Style]]]] = []
        self.grid: dict[int, list[tuple[int, str, Style]]] = {}
        self.frame_idx = 0
        self.cols = 0
        self.rows = 0
        self.top = 0

    @property
    def animated(self) -> bool:
        return len(self.frames) > 1

    def advance(self) -> None:
        if not self.grids:
            return
        self.frame_idx = (self.frame_idx + 1) % len(self.grids)
        self.grid = self.grids[self.frame_idx]

    def _style(self, fg, bg=None) -> Style:
        d = self.dim
        fg = tuple(int(c * d) for c in fg)
        spec = f"#{fg[0]:02x}{fg[1]:02x}{fg[2]:02x}"
        if bg is not None:
            bg = tuple(int(c * d) for c in bg)
            spec += f" on #{bg[0]:02x}{bg[1]:02x}{bg[2]:02x}"
        return Style.parse(spec)

    def fit(self, width: int, height: int) -> None:
        """Rebuild all frame grids if the widget size changed."""
        if (width, height) == self.size or width <= 4 or height <= 4:
            return
        self.size = (width, height)
        W, H = self.frames[0].size
        rows = height - 1
        # cell aspect is 1:2 -> display aspect C/(2R) must equal W/H
        cols = max(2, int(rows * 2 * W / H))
        max_cols = max(2, int(width * self.max_width))
        if cols > max_cols:
            cols = max_cols
            rows = max(1, int(cols * H / (2 * W)))
        self.cols, self.rows = cols, rows
        self.top = height - rows  # anchor bottom
        self.grids = [self._build_grid(f, cols, rows) for f in self.frames]
        self.frame_idx = self.frame_idx % len(self.grids)
        self.grid = self.grids[self.frame_idx]

    def _build_grid(self, frame: PILImage.Image, cols: int, rows: int) -> dict[int, list[tuple[int, str, Style]]]:
        img = frame.resize((cols * 2, rows * 2), PILImage.LANCZOS)
        px = img.load()
        grid: dict[int, list[tuple[int, str, Style]]] = {}
        for row in range(rows):
            cells = []
            for col in range(cols):
                pts = [(col * 2, row * 2), (col * 2 + 1, row * 2), (col * 2, row * 2 + 1), (col * 2 + 1, row * 2 + 1)]
                vis = []
                for i, (x, y) in enumerate(pts):
                    r, g, b, a = px[x, y]
                    if a >= self.alpha_min:
                        vis.append((i, (r, g, b)))
                if not vis:
                    continue
                if len(vis) == 4:
                    # split subpixels into fg/bg pairs by luminance for contrast
                    lums = sorted(vis, key=lambda v: 0.299 * v[1][0] + 0.587 * v[1][1] + 0.114 * v[1][2])
                    bg_set, fg_set = lums[:2], lums[2:]
                    mask = sum(1 << i for i, _ in fg_set)
                    fg = tuple(sum(c[j] for _, c in fg_set) // 2 for j in range(3))
                    bgc = tuple(sum(c[j] for _, c in bg_set) // 2 for j in range(3))
                    style = self._style(fg, bgc)
                else:
                    mask = sum(1 << i for i, _ in vis)
                    fg = tuple(sum(c[j] for _, c in vis) // len(vis) for j in range(3))
                    style = self._style(fg)
                cells.append((col, QUAD[mask], style))
            if cells:
                grid[row] = cells
        return grid

    def overlay(self, strip: Strip, y: int, base_style: Style) -> Strip:
        cells = self.grid.get(y - self.top)
        if not cells:
            return strip
        if self.anchor == "bottom-left":
            offset = self.margin
        else:
            offset = strip.cell_length - self.cols - self.margin
        if offset < 0 or offset + self.cols > strip.cell_length:
            return strip
        source = strip  # probe against pre-existing content only
        for col, char, style in cells:
            strip = paint_blank_cell(strip, source, offset + col, 1, char, base_style + style)
        return strip

    def overlay_window(self, strip: Strip, y: int, base_style: Style,
                       src_width: int, x0: int, x1: int) -> Strip:
        """Overlay the art's cells whose *tree* x falls in [x0, x1), drawn into
        strip columns [0, x1-x0) — the agent panel's translucent mask shows the
        same art the tree draws, dimmed, so the picture stays continuous."""
        cells = self.grid.get(y - self.top)
        if not cells:
            return strip
        if self.anchor == "bottom-left":
            offset = self.margin
        else:
            offset = src_width - self.cols - self.margin
        source = strip
        for col, char, style in cells:
            tx = offset + col
            if x0 <= tx < x1:
                strip = paint_blank_cell(strip, source, tx - x0, 1, char, base_style + style)
        return strip
