"""Color themes. Add one by adding an entry to THEMES.

Colors are RGB tuples in 0..1; colors with a 4th value carry their own alpha.
`bg_alpha` scales the user's opacity setting (Glass is see-through by design).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    name: str
    bg: tuple
    border: tuple
    text: tuple
    dim: tuple
    track: tuple
    cpu: tuple
    gpu: tuple
    ram: tuple
    vram: tuple
    down: tuple
    up: tuple
    audio: tuple
    vu: tuple = ((0.0, (0.30, 0.85, 0.45)), (0.70, (0.95, 0.85, 0.30)),
                 (1.0, (0.95, 0.30, 0.25)))
    font: str = "Sans"
    radius: float = 12
    bg_alpha: float = 1.0
    shadow: bool = False   # dark halo behind text, for see-through themes
    glow: bool = False     # soft glow under graph lines and bars
    fill_alpha: float = 0.25
    gradient_bg: tuple = None  # optional second bg color (top -> bottom)


THEMES = {
    "midnight": Theme(
        name="Midnight",
        bg=(0.07, 0.08, 0.11), border=(1, 1, 1, 0.07),
        text=(0.92, 0.93, 0.95), dim=(0.60, 0.64, 0.72), track=(1, 1, 1, 0.08),
        cpu=(0.36, 0.69, 0.97), gpu=(0.49, 0.88, 0.51), ram=(0.78, 0.57, 0.92),
        vram=(0.40, 0.80, 0.60), down=(0.35, 0.82, 0.79), up=(0.97, 0.65, 0.35),
        audio=(0.95, 0.80, 0.35),
    ),
    "light": Theme(
        name="Light",
        bg=(0.97, 0.97, 0.98), border=(0, 0, 0, 0.12),
        text=(0.13, 0.14, 0.17), dim=(0.42, 0.45, 0.52), track=(0, 0, 0, 0.08),
        cpu=(0.10, 0.45, 0.85), gpu=(0.15, 0.60, 0.25), ram=(0.55, 0.30, 0.75),
        vram=(0.10, 0.55, 0.45), down=(0.05, 0.55, 0.60), up=(0.85, 0.45, 0.10),
        audio=(0.75, 0.55, 0.05),
        vu=((0.0, (0.15, 0.65, 0.30)), (0.70, (0.85, 0.65, 0.05)),
            (1.0, (0.85, 0.15, 0.15))),
    ),
    "glass": Theme(
        name="Glass",
        bg=(0.85, 0.90, 1.0), border=(1, 1, 1, 0.35),
        text=(1, 1, 1), dim=(0.88, 0.90, 0.95), track=(1, 1, 1, 0.18),
        cpu=(0.55, 0.82, 1.0), gpu=(0.60, 1.0, 0.65), ram=(0.88, 0.72, 1.0),
        vram=(0.55, 0.95, 0.78), down=(0.55, 0.95, 0.92), up=(1.0, 0.80, 0.55),
        audio=(1.0, 0.90, 0.55),
        bg_alpha=0.25, shadow=True, radius=16, fill_alpha=0.30,
    ),
    "neon": Theme(
        name="Neon",
        bg=(0.04, 0.01, 0.08), border=(0.95, 0.20, 0.85, 0.55),
        text=(0.95, 0.92, 1.0), dim=(0.65, 0.55, 0.80), track=(0.6, 0.3, 1.0, 0.12),
        cpu=(0.0, 0.95, 1.0), gpu=(1.0, 0.20, 0.80), ram=(0.65, 0.40, 1.0),
        vram=(1.0, 0.40, 0.60), down=(0.0, 1.0, 0.70), up=(1.0, 0.85, 0.0),
        audio=(1.0, 0.85, 0.0),
        vu=((0.0, (0.0, 0.95, 1.0)), (0.65, (1.0, 0.20, 0.80)), (1.0, (1.0, 0.95, 0.2))),
        glow=True, fill_alpha=0.18, gradient_bg=(0.10, 0.01, 0.16),
    ),
    "phosphor": Theme(
        name="Phosphor",
        bg=(0.01, 0.05, 0.02), border=(0.2, 1.0, 0.4, 0.30),
        text=(0.60, 1.0, 0.65), dim=(0.30, 0.62, 0.35), track=(0.2, 1.0, 0.4, 0.10),
        cpu=(0.40, 1.0, 0.50), gpu=(0.40, 1.0, 0.50), ram=(0.40, 1.0, 0.50),
        vram=(0.40, 1.0, 0.50), down=(0.40, 1.0, 0.50), up=(0.85, 1.0, 0.45),
        audio=(0.40, 1.0, 0.50),
        vu=((0.0, (0.15, 0.55, 0.20)), (0.75, (0.40, 1.0, 0.50)),
            (1.0, (0.85, 1.0, 0.45))),
        font="Monospace", radius=3, glow=True, fill_alpha=0.15,
    ),
    "sunset": Theme(
        name="Sunset",
        bg=(0.17, 0.07, 0.20), border=(1.0, 0.6, 0.5, 0.20),
        text=(1.0, 0.94, 0.90), dim=(0.85, 0.68, 0.72), track=(1, 0.8, 0.8, 0.10),
        cpu=(1.0, 0.55, 0.35), gpu=(1.0, 0.35, 0.50), ram=(0.98, 0.78, 0.35),
        vram=(0.78, 0.50, 1.0), down=(1.0, 0.80, 0.50), up=(0.95, 0.40, 0.65),
        audio=(0.98, 0.78, 0.35),
        vu=((0.0, (0.98, 0.78, 0.35)), (0.65, (1.0, 0.50, 0.35)),
            (1.0, (0.95, 0.20, 0.45))),
        gradient_bg=(0.30, 0.10, 0.18),
    ),
}

DEFAULT = "midnight"


def get(key):
    return THEMES.get(key) or THEMES[DEFAULT]
