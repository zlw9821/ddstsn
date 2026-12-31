"""Single-source visual system for every active RT-DoTS paper figure.

The dimensions below are the *final LaTeX dimensions*: 3.40 in for one column
and 7.05 in for two columns. Scripts draw at one of these widths instead of
relying on LaTeX to shrink oversized artwork.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib as mpl

# Paul Tol muted colours, with one restrained vermilion for violations. Colour
# is never the only carrier: active scripts also use marker/line/hatch changes.
BLUE = "#4477AA"
BLUE_DARK = "#2B547E"
AMBER = "#CC8844"
AMBER_DARK = "#8C5820"
GREEN = "#228833"
GREEN_DARK = "#1B5E2E"
VERMILION = "#CC6677"
VERMILION_DARK = "#8C2D3D"
PURPLE = "#AA3377"
INK = "#25313C"
DARK_GREY = "#66717C"
MID_GREY = "#9AA3AC"
LIGHT_GREY = "#D9DEE3"
PALE_GREY = "#F4F6F8"
WHITE = "#FFFFFF"

PALETTE = [BLUE, AMBER, GREEN, VERMILION, PURPLE, MID_GREY]
MODE = {"s1_p100": AMBER, "s2_full": BLUE}
STATUS = {
    "valid": BLUE,
    "open": GREEN,
    "closed": VERMILION,
    "overflow": VERMILION,
    "reference": MID_GREY,
}

# Unified semantic tints shared by all schematics and data plots. Saturated
# colour is reserved for outlines, arrows, and primary data; fills stay calm.
TINT = {
    "blue_pale": "#F0F5FA",
    "blue_soft": "#DCE9F4",
    "blue_mid": "#A6C4DF",
    "amber_pale": "#FCF6EC",
    "amber_soft": "#F4E1C6",
    "green_pale": "#E8F4EA",
    "green_mid": "#B8DEC2",
    "vermilion_pale": "#FBECEF",
    "vermilion_soft": "#F6D5DC",
    "vermilion_mid": "#E8A0A8",
    "grey_pale": "#F4F6F8",
    "grey_soft": "#E5E9EE",
}

FILL = {
    "dds": TINT["green_pale"],
    "runtime": TINT["grey_pale"],
    "io": TINT["amber_pale"],
    "sim": TINT["blue_pale"],
    "ring": TINT["vermilion_pale"],
    "tsn": TINT["grey_pale"],
    "endpoint": TINT["grey_pale"],
}

COL_WIDTH = 3.40
TEXT_WIDTH = 7.05
FIG_1COL = (COL_WIDTH, 2.35)
FIG_1COL_SHORT = (COL_WIDTH, 2.05)
FIG_2COL = (TEXT_WIDTH, 2.55)
FIG_ARCH = (TEXT_WIDTH, 2.72)

_SERIF_EN = [
    "Times New Roman",
    "TeX Gyre Termes",
    "Nimbus Roman",
    "DejaVu Serif",
]
_SERIF_ZH = [
    "STSong",
    "Songti SC",
    "Noto Serif CJK SC",
    "Arial Unicode MS",
]


def apply(*, lang: str = "en", base_fontsize: float = 8.2, grid: bool = True) -> None:
    """Apply the paper style before constructing a figure."""
    mpl.rcdefaults()
    mpl.rcParams.update({
        "font.family": "serif",
        "font.serif": _SERIF_ZH if lang == "zh" else _SERIF_EN,
        "mathtext.fontset": "stix",
        "font.size": base_fontsize,
        "axes.titlesize": base_fontsize,
        "axes.labelsize": base_fontsize,
        "xtick.labelsize": base_fontsize - 0.5,
        "ytick.labelsize": base_fontsize - 0.5,
        "legend.fontsize": base_fontsize - 0.7,
        "axes.prop_cycle": mpl.cycler(color=PALETTE),
        "axes.unicode_minus": lang != "zh",
        "axes.grid": grid,
        "grid.color": LIGHT_GREY,
        "grid.linestyle": ":",
        "grid.linewidth": 0.55,
        "grid.alpha": 1.0,
        "axes.axisbelow": True,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.linewidth": 0.7,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.major.width": 0.7,
        "ytick.major.width": 0.7,
        "xtick.major.size": 3.0,
        "ytick.major.size": 3.0,
        "lines.linewidth": 1.55,
        "lines.markersize": 4.6,
        "patch.linewidth": 0.75,
        "legend.frameon": False,
        "legend.handlelength": 1.7,
        "legend.borderaxespad": 0.2,
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.015,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        # Stable element IDs keep regenerated SVGs byte-for-byte comparable.
        "svg.hashsalt": "rt-dots-paper",
    })


def tr(lang: str, en: str, zh: str) -> str:
    return zh if lang == "zh" else en


def output_stem(directory: Path, stem: str, lang: str) -> Path:
    return directory / (f"{stem}_zh" if lang == "zh" else stem)


def save(fig, directory: Path, stem: str, lang: str) -> None:
    """Export editable vector PDF/SVG and a 300 dpi review PNG."""
    directory.mkdir(parents=True, exist_ok=True)
    target = output_stem(directory, stem, lang)
    fig.savefig(
        target.with_suffix(".pdf"),
        metadata={
            "Creator": "RT-DoTS artifact pipeline",
            "Producer": "Matplotlib",
            "CreationDate": None,
            "ModDate": None,
        },
    )
    fig.savefig(
        target.with_suffix(".svg"),
        metadata={"Creator": "RT-DoTS artifact pipeline", "Date": None},
    )
    # Matplotlib wraps SVG path data with trailing spaces. Removing them does
    # not alter the image and keeps repository-wide whitespace checks useful.
    svg = target.with_suffix(".svg")
    svg.write_text(
        "\n".join(line.rstrip() for line in svg.read_text(encoding="utf-8").splitlines()) + "\n",
        encoding="utf-8",
    )
    fig.savefig(
        target.with_suffix(".png"),
        dpi=300,
        metadata={"Software": "RT-DoTS artifact pipeline"},
    )


def panel_label(ax, label: str) -> None:
    """Place panel letters consistently at the upper-left inside each axes."""
    ax.text(
        0.015,
        0.985,
        label,
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=8.2,
        fontweight="bold",
        color=INK,
    )
