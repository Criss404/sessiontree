"""Falling-petal background effect rendered into blank tree cells."""
from __future__ import annotations

import random
from dataclasses import dataclass

from rich.cells import cell_len
from rich.segment import Segment
from rich.style import Style
from textual.strip import Strip

DRIFT_PER_SECOND = 1.2  # expected sideways moves per petal per second, fps-independent


def paint_blank_cell(strip: Strip, source: Strip, x: int, width: int, char: str, style: Style) -> Strip:
    """Paint char at cell x only if the probed window in `source` is blank.

    The probe widens 1 cell each side: a CJK wide char split at the crop
    edge is silently replaced by a space, which would fool a narrow check.
    """
    length = strip.cell_length
    end = x + width
    if x < 0 or end > length:
        return strip
    if source.crop(max(0, x - 1), min(length, end + 1)).text.strip():
        return strip
    return Strip(
        list(strip.crop(0, x)) + [Segment(char, style)] + list(strip.crop(end, length)),
        length,
    )


@dataclass
class Petal:
    x: int
    y: float
    char: str
    width: int
    mult: float  # per-petal fall speed multiplier


class PetalField:
    """Fixed-size particle field; petals fall, drift, and respawn at the top."""

    def __init__(
        self,
        chars: list[str],
        color: str,
        density: float,
        fps: float = 15.0,
        fall_speed: float = 4.0,
        drift: float = DRIFT_PER_SECOND,
        rng: random.Random | None = None,
    ):
        self.chars = [c for c in chars if c] or ["·"]
        # Earlier entries fall more often (documented in config template).
        self.weights = [len(self.chars) - i for i in range(len(self.chars))]
        self.density = max(0.0, float(density))
        self.fps = max(1.0, float(fps))
        self.fall_speed = max(0.1, float(fall_speed))
        self.drift = max(0.0, float(drift))
        self.rng = rng or random.Random()
        try:
            self.style = Style(color=color)
        except Exception:
            self.style = Style(color="white")
        self.width = 0
        self.height = 0
        self.frame = 0
        self.petals: list[Petal] = []

    def _spawn(self, at_top: bool) -> Petal:
        char = self.rng.choices(self.chars, weights=self.weights)[0]
        return Petal(
            x=self.rng.randrange(max(1, self.width)),
            y=0.0 if at_top else float(self.rng.randrange(max(1, self.height))),
            char=char,
            width=max(1, cell_len(char)),
            mult=self.rng.choice((1.0, 1.0, 0.6)),
        )

    def resize(self, width: int, height: int) -> None:
        if (width, height) == (self.width, self.height):
            return
        self.width, self.height = width, height
        target = int(width * height * self.density) if width > 0 and height > 0 else 0
        self.petals = [p for p in self.petals if p.x < width and p.y < height][:target]
        while len(self.petals) < target:
            self.petals.append(self._spawn(at_top=False))

    def tick(self) -> None:
        self.frame += 1
        step = self.fall_speed / self.fps
        drift_chance = min(1.0, self.drift / self.fps)
        for i, p in enumerate(self.petals):
            p.y += step * p.mult
            if self.rng.random() < drift_chance:
                p.x = min(max(0, p.x + self.rng.choice((-1, 1))), max(0, self.width - 1))
            if p.y >= self.height:
                self.petals[i] = self._spawn(at_top=True)

    def row_petals(self, y: int) -> list[Petal]:
        return [p for p in self.petals if int(p.y) == y]

    def overlay(self, strip: Strip, y: int, base_style: Style) -> Strip:
        """Paint this row's petals into blank cells only; never cover text."""
        petals = self.row_petals(y)
        if not petals:
            return strip
        style = base_style + self.style
        for p in sorted(petals, key=lambda p: p.x):
            strip = paint_blank_cell(strip, strip, p.x, p.width, p.char, style)
        return strip

    def overlay_window(self, strip: Strip, y: int, base_style: Style, x0: int, x1: int) -> Strip:
        """Petals whose x falls in [x0, x1), drawn into strip columns [0, x1-x0)."""
        petals = self.row_petals(y)
        if not petals:
            return strip
        style = base_style + self.style
        for p in sorted(petals, key=lambda p: p.x):
            if x0 <= p.x < x1:
                strip = paint_blank_cell(strip, strip, p.x - x0, p.width, p.char, style)
        return strip
