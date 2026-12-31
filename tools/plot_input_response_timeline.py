"""Draw the input response timeline (Figure 2) shared by both manuscripts."""
from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

import plotstyle as ps


def draw():
    ps.apply(lang="en", base_fontsize=8.2, grid=False)
    width = ps.TEXT_WIDTH * 25.4  # 179.07 mm
    height = 86.0
    fig = plt.figure(figsize=(ps.TEXT_WIDTH, height / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, width), ylim=(86.0, 0))
    ax.axis("off")

    ink, grey = ps.INK, ps.DARK_GREY
    blue, blue_dark = ps.BLUE, ps.BLUE_DARK
    amber, amber_dark = ps.AMBER, ps.AMBER_DARK
    verm, verm_dark = ps.VERMILION, ps.VERMILION_DARK

    def label(x, y, s, *, size=8.0, align="center", color=ink, bold=False, style="normal"):
        return ax.text(
            x, y, s, ha=align, va="center", color=color, fontsize=size,
            fontweight="bold" if bold else "normal", fontstyle=style,
            linespacing=1.08, zorder=7,
        )

    def rule(x1, y1, x2, y2, *, color=grey, lw=0.65, style="-", z=2):
        ax.plot([x1, x2], [y1, y2], color=color, lw=lw, ls=style, zorder=z,
                solid_capstyle="butt", dash_capstyle="butt")

    def guide(x, top, bottom, *, color=ps.MID_GREY):
        rule(x, top, x, bottom, color=color, lw=0.55, style=(0, (2.0, 1.7)), z=4)

    def span(x1, x2, y, text, *, size=8.0, color=ink, bold=False, pad=1.8, bg=ps.WHITE):
        rule(x1, y, x2, y, color=color, lw=0.72)
        for x in (x1, x2):
            rule(x, y - 1.0, x, y + 1.0, color=color, lw=0.72)
        node = label((x1 + x2) / 2, y, text, size=size, color=color, bold=bold)
        node.set_bbox(dict(facecolor=bg, edgecolor="none", pad=pad))

    def box(x1, x2, y1, y2, face, edge, text="", *, size=7.8, color=ink,
            bold=False, lw=0.75, style="-", z=3):
        ax.add_patch(Rectangle(
            (x1, y1), x2 - x1, y2 - y1, facecolor=face, edgecolor=edge,
            linewidth=lw, linestyle=style, zorder=z,
        ))
        if text:
            label((x1 + x2) / 2, (y1 + y2) / 2, text, size=size, color=color, bold=bold)

    def frame_group(x1, x2, y1, y2):
        box(x1, x2, y1, y2, ps.TINT["blue_soft"], blue, lw=0.75)
        cell = (x2 - x1) * 0.21
        for x in (x1 + cell, x1 + 2 * cell, x2 - cell):
            rule(x, y1, x, y2, color=blue, lw=0.55, z=5)
        label((x1 + 2 * cell + x2 - cell) / 2, (y1 + y2) / 2 - 0.15, r"$\cdots$", size=9.8, color=blue_dark)

    def mark(x, y, *, filled=True, color=ink):
        ax.plot(
            x, y, marker="o" if filled else "s", ms=3.8,
            mfc=color if filled else ps.WHITE, mec=color, mew=0.85, zorder=8,
        )

    # ==================================================================
    # Main two-thread timeline on shared host monotonic clock
    # ==================================================================
    lane_x0, lane_x1 = 23.0, 177.0
    ready, fixed, enqueued = 28.0, 44.0, 52.5
    first, released, next_fixed = 68.0, 94.0, 108.0
    next_first, target, submitted, entry_free = 123.5, 143.5, 159.0, 165.5

    # Overall bound span above axis
    span(ready, submitted, 4.2, r"Input response time $\leq \Delta$", size=8.2, color=ink, bold=True)

    # Shared monotonic wall-clock axis
    axis_y = 12.6
    ax.annotate("", xy=(lane_x1, axis_y), xytext=(lane_x0, axis_y),
                arrowprops=dict(arrowstyle="-|>", lw=0.75, color=ink, mutation_scale=7.5))
    for x, txt, col in (
        (ready, r"Kernel ready ($t_0$)", amber_dark),
        (enqueued, "Target written", amber_dark),
        (submitted, "Entry event submitted", ink),
    ):
        mark(x, axis_y, filled=True, color=col)
        label(x, axis_y - 3.6, txt, size=7.6, color=col, bold=(col == ink))
    label(submitted - 4.0, axis_y + 2.7, "Host monotonic clock", size=7.0, color=grey, align="right", style="italic")

    # Swimlane 1: I/O thread (AMBER)
    io_y1, io_y2 = 17.4, 24.8
    ax.add_patch(FancyBboxPatch(
        (lane_x0, io_y1 - 1.0), lane_x1 - lane_x0, (io_y2 - io_y1) + 2.0,
        boxstyle="round,pad=0,rounding_size=1.2",
        facecolor=ps.TINT["amber_pale"], edgecolor="none", zorder=0,
    ))
    label(21.2, (io_y1 + io_y2) / 2, "I/O\nthread", align="right", bold=True, size=7.8, color=amber_dark)
    box(ready, enqueued, io_y1, io_y2, ps.TINT["amber_soft"], amber,
        "Read & write\n" + r"($\leq \tau_{io}$)", size=7.1, color=amber_dark, bold=True, lw=0.85)

    # Swimlane 2: Simulation thread (BLUE)
    sim_y1, sim_y2 = 32.0, 40.1
    ax.add_patch(FancyBboxPatch(
        (lane_x0, sim_y1 - 1.2), lane_x1 - lane_x0, (sim_y2 - sim_y1) + 2.4,
        boxstyle="round,pad=0,rounding_size=1.2",
        facecolor=ps.TINT["blue_pale"], edgecolor="none", zorder=0,
    ))
    label(21.2, (sim_y1 + sim_y2) / 2, "Simulation\nthread", align="right", bold=True, size=7.8, color=blue_dark)

    # Guides linking milestones to swimlanes
    guide(ready, axis_y + 0.9, io_y1, color=amber)
    guide(enqueued, axis_y + 0.9, 45.6, color=amber)
    guide(submitted, axis_y + 0.9, sim_y1, color=ink)

    # Top markers on Simulation thread lane
    label(fixed - 0.6, 28.5, "Current batch fixed", size=7.3, align="right", color=grey)
    rule(fixed, 28.9, fixed, sim_y1, color=grey, lw=0.65)
    label((first + released) / 2, 28.7, "Current batch", size=7.5, color=blue_dark)
    label(next_fixed, 28.0, "Next batch fixed", size=7.3, color=grey)
    rule(next_fixed, 29.0, next_fixed, sim_y1, color=grey, lw=0.65)
    label((next_first + target) / 2, 28.7, "Ahead of target", size=7.5, color=blue_dark)

    # Simulation thread sequence boxes
    box(fixed, first, sim_y1, sim_y2, ps.TINT["grey_soft"], grey)
    label((enqueued + first) / 2, (sim_y1 + sim_y2) / 2, "Prepare\nbatch", size=7.3, color=ink)
    frame_group(first, released, sim_y1, sim_y2)
    box(released, next_fixed, sim_y1, sim_y2, ps.TINT["grey_soft"], grey, "Event\nexec.", size=7.2)
    box(next_fixed, next_first, sim_y1, sim_y2, ps.TINT["grey_soft"], grey, "Prepare\nnext", size=7.2)
    frame_group(next_first, target, sim_y1, sim_y2)

    # Target frame: submission segment (BLUE_MID) + buffer-entry release segment (VERMILION_SOFT)
    box(target, submitted, sim_y1, sim_y2, ps.TINT["blue_mid"], blue_dark, "Target",
        size=7.8, color=ink, bold=True, lw=0.9)
    box(submitted, entry_free, sim_y1, sim_y2, ps.TINT["vermilion_soft"], verm, lw=0.85)
    mark(submitted, sim_y1, filled=True, color=ink)
    mark(entry_free, sim_y2, filled=False, color=verm_dark)

    # Dashed continuation for later frames
    rule(entry_free + 0.6, (sim_y1 + sim_y2) / 2, lane_x1 - 1.2, (sim_y1 + sim_y2) / 2,
         color=grey, lw=0.8, style=(0, (2.4, 1.8)), z=4)

    # H, G, and target-handoff callout brackets below Simulation thread
    for x in (first, released, next_first, target, entry_free):
        guide(x, sim_y2 + 0.4, 45.6)
    span(enqueued, first, 45.4, r"$\leq H$", size=7.8, color=ink)
    span(released, next_first, 45.4, r"$\leq G$", size=7.8, color=ink)
    span(target, entry_free, 45.4, r"$\leq C_{\mathrm{handoff}}$", size=7.3, color=blue_dark, pad=1.2)

    # ==================================================================
    # Zoom-callout connector + expanded single-frame handoff card
    # ==================================================================
    card_x0, card_x1 = lane_x0, lane_x1
    card_y1, card_y2 = 52.0, 77.6
    stem_x = (target + entry_free) / 2

    ax.annotate(
        "", xy=(stem_x, card_y1), xytext=(stem_x, 47.4),
        arrowprops=dict(arrowstyle="-|>", lw=0.85, ls=(0, (2.2, 1.6)), color=blue_dark, mutation_scale=7.5),
        zorder=6,
    )
    label(stem_x - 2.0, 49.6, "expand", align="right", size=7.0, color=blue_dark, style="italic")

    ax.add_patch(FancyBboxPatch(
        (card_x0, card_y1), card_x1 - card_x0, card_y2 - card_y1,
        boxstyle="round,pad=0,rounding_size=1.4",
        facecolor=ps.TINT["grey_pale"], edgecolor=blue, linewidth=0.75, linestyle="--", zorder=1,
    ))
    label(card_x0 + 3.0, card_y1 + 3.4, "Expanded single-frame handoff (target frame)",
          align="left", bold=True, size=7.8, color=blue_dark)

    left, copied, inserted, freed = card_x0 + 4.5, card_x0 + 73.5, card_x0 + 116.5, card_x1 - 4.5
    b_y1, b_y2 = card_y1 + 9.2, card_y1 + 16.8

    label(inserted - 0.5, b_y1 - 4.1, "Submission complete", size=7.5, color=ink, bold=True)
    label(freed + 0.5, b_y1 - 4.1, "Entry released", size=7.5, align="right", color=verm_dark, bold=True)
    rule(inserted, b_y1 - 2.4, inserted, b_y1, color=ink, lw=0.65)
    rule(freed, b_y1 - 2.4, freed, b_y1, color=verm_dark, lw=0.65)

    box(left, copied, b_y1, b_y2, ps.TINT["blue_soft"], blue,
        "Check capacity and copy frame into entry event", size=7.7, color=ink, lw=0.85)
    box(copied, inserted, b_y1, b_y2, ps.TINT["blue_mid"], blue_dark,
        "Insert entry event into FES", size=7.7, color=ink, bold=True, lw=0.9)
    box(inserted, freed, b_y1, b_y2, ps.TINT["vermilion_soft"], verm,
        "Release buffer entry", size=7.7, color=verm_dark, bold=True, lw=0.9)

    mark(inserted, b_y1, filled=True, color=ink)
    mark(freed, b_y1, filled=False, color=verm_dark)

    for x in (left, freed):
        guide(x, b_y2 + 0.4, card_y2 - 3.0)
    span(left, freed, card_y2 - 3.0, r"Complete handoff $\leq C_{\mathrm{handoff}}$",
         size=7.9, color=ink, bold=True, bg=ps.TINT["grey_pale"])

    # Bottom synthesis strip
    ax.add_patch(FancyBboxPatch(
        (lane_x0, 79.8), lane_x1 - lane_x0, 4.6,
        boxstyle="round,pad=0,rounding_size=0.9",
        facecolor=ps.TINT["blue_pale"], edgecolor=ps.LIGHT_GREY, linewidth=0.6, zorder=1,
    ))
    label((lane_x0 + lane_x1) / 2, 82.1,
          r"Handoffs through the target span at most $B$ frames across both batches ($\leq B\,C_{\mathrm{handoff}}$), giving $\Delta = \tau_{io} + H + G + B\,C_{\mathrm{handoff}}$.",
          size=7.45, color=ink)

    return fig


if __name__ == "__main__":
    fig = draw()
    with mpl.rc_context({"savefig.bbox": None, "savefig.pad_inches": 0}):
        output = Path(__file__).resolve().parents[1] / "paper" / "figures"
        ps.save(fig, output, "input_response_timeline", "en")
    plt.close(fig)
