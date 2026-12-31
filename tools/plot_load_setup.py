"""Draw §5.1 single-column test topology and Q0/Q7 TAS gate timing schematic."""
from __future__ import annotations

from math import hypot
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon, Rectangle

import plotstyle as st

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "paper" / "figures"


def _flow_arrow(ax, start, end, color, ls, lw, offset=0.0):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = hypot(dx, dy)
    ux, uy = dx / length, dy / length
    nx, ny = uy, -ux
    x, y = start[0] + offset * nx, start[1] + offset * ny
    ax.plot(
        [x, x + dx], [y, y + dy],
        color=color, lw=lw, linestyle=ls, solid_capstyle="butt", zorder=2,
    )
    tip = (x + 0.62 * dx, y + 0.62 * dy)
    base = (tip[0] - 5.2 * ux, tip[1] - 5.2 * uy)
    head = [
        tip,
        (base[0] + 2.2 * nx, base[1] + 2.2 * ny),
        (base[0] - 2.2 * nx, base[1] - 2.2 * ny),
    ]
    ax.add_patch(Polygon(head, color=color, linewidth=0, zorder=3))


def main() -> None:
    st.apply(base_fontsize=8.0, grid=False)
    plt.rcParams["hatch.linewidth"] = 0.50

    fig = plt.figure(figsize=(st.COL_WIDTH, 2.48))

    # --- Panel (a): Single-switch test topology (isolated queues) ---
    ax_a = fig.add_axes([0.02, 0.715, 0.96, 0.275])
    ax_a.set_xlim(0, 260)
    ax_a.set_ylim(66, 0)
    ax_a.axis("off")

    ax_a.text(
        0, 6,
        "(a) Single-switch test topology (isolated queues)",
        va="center", fontsize=8.0, weight="bold", color=st.INK,
    )

    pub = (28, 31)
    sw = (130, 31)
    sub = (232, 31)

    ax_a.plot([pub[0], sub[0]], [pub[1], sub[1]], color=st.LIGHT_GREY, lw=0.95, zorder=1)

    _flow_arrow(ax_a, pub, sw, st.BLUE, "-", 1.25, offset=3.8)
    _flow_arrow(ax_a, sw, sub, st.BLUE, "-", 1.25, offset=3.8)
    _flow_arrow(ax_a, pub, sw, st.AMBER, (0, (3.2, 1.8)), 1.25, offset=-3.8)
    _flow_arrow(ax_a, sw, sub, st.AMBER, (0, (3.2, 1.8)), 1.25, offset=-3.8)

    for pt in (pub, sub):
        ax_a.add_patch(Circle(pt, 4.4, facecolor=st.WHITE, edgecolor=st.INK, lw=1.05, zorder=4))

    ax_a.add_patch(Rectangle((sw[0] - 6.8, sw[1] - 4.8), 13.6, 9.6, color=st.INK, lw=0, zorder=4))
    for p in (-3.4, 0.0, 3.4):
        ax_a.plot(
            [sw[0] + p - 0.9, sw[0] + p + 0.9], [sw[1], sw[1]],
            color=st.WHITE, lw=0.95, solid_capstyle="butt", zorder=5,
        )

    ax_a.text(79, 21, "1 Gb/s", ha="center", va="bottom", fontsize=6.5, color=st.DARK_GREY)
    ax_a.text(181, 21, "1 Gb/s", ha="center", va="bottom", fontsize=6.5, color=st.DARK_GREY)

    ax_a.text(pub[0], 42, "FastDDS pub", ha="center", va="top", fontsize=6.8, color=st.INK)
    ax_a.text(sw[0], 42, "TSN switch", ha="center", va="top", fontsize=6.8, color=st.INK)
    ax_a.text(sub[0], 42, "FastDDS sub", ha="center", va="top", fontsize=6.8, color=st.INK)

    ly = 60
    ax_a.plot([0, 14], [ly, ly], color=st.BLUE, ls="-", lw=1.25)
    ax_a.text(17, ly, "Control → Q7 (64 B, 5 ms, 2 ms deadline)", ha="left", va="center", fontsize=6.1, color=st.INK)
    ax_a.plot([156, 170], [ly, ly], color=st.AMBER, ls=(0, (3.2, 1.8)), lw=1.25)
    ax_a.text(173, ly, "Bg → Q0 (1,200 B, 10 ms)", ha="left", va="center", fontsize=6.1, color=st.INK)

    # --- Panel (b): Q0 burst arrival vs. Q7 TAS gate timing ---
    ax_b = fig.add_axes([0.22, 0.145, 0.75, 0.46])
    ax_b.set_title(
        "(b) Q0 burst arrival vs. Q7 TAS gate timing",
        loc="left", fontsize=8.0, weight="bold", color=st.INK, pad=8, x=-0.275,
    )

    ax_b.set_xlim(-0.22, 10.22)
    ax_b.set_ylim(-0.08, 3.22)

    y_gate = 2.62
    y_bg = 1.72
    y_ctrl = 0.80
    h = 0.42

    ax_b.axvline(5.0, color=st.MID_GREY, ls="--", lw=0.75, zorder=1)
    for gx in (2.5, 7.5):
        ax_b.plot(
            [gx, gx], [y_ctrl - 0.16, y_gate + h / 2 + 0.08],
            color=st.GREEN, ls=(0, (3, 2)), lw=0.80, alpha=0.80, zorder=1,
        )

    ax_b.text(2.5, 3.10, "5 ms period with burst", ha="center", va="bottom",
              fontsize=6.8, weight="bold", color=st.INK)
    ax_b.text(7.5, 3.10, "5 ms period without burst", ha="center", va="bottom",
              fontsize=6.8, weight="bold", color=st.DARK_GREY)

    # Track 1: Q7 TAS Gate
    for x0, w, is_open, lbl in [
        (0.0, 2.5, True, "Open 2.5"),
        (2.5, 2.5, False, "Closed"),
        (5.0, 2.5, True, "Open 2.5"),
        (7.5, 2.5, False, "Closed"),
    ]:
        ax_b.add_patch(Rectangle(
            (x0, y_gate - h / 2), w, h,
            facecolor=st.TINT["green_pale"] if is_open else st.PALE_GREY,
            edgecolor=st.GREEN if is_open else st.MID_GREY,
            lw=0.70, zorder=2,
        ))
        ax_b.text(
            x0 + w / 2, y_gate, lbl,
            ha="center", va="center", fontsize=6.4,
            weight="bold" if is_open else "normal",
            color=st.GREEN_DARK if is_open else st.DARK_GREY,
            zorder=3,
        )

    # Track 2: Q0 Background burst
    ax_b.plot([0.0, 10.0], [y_bg - 0.16, y_bg - 0.16], color=st.LIGHT_GREY, lw=0.75, zorder=1)
    fw = 0.135
    for i in range(5):
        ax_b.add_patch(Rectangle(
            (i * fw, y_bg - 0.16), fw, 0.36,
            facecolor=st.FILL["io"], edgecolor=st.AMBER, lw=0.65, hatch="///", zorder=2,
        ))
    ax_b.plot([0, 0], [y_bg - 0.22, y_bg + 0.26], color=st.INK, lw=1.1, zorder=5)
    ax_b.text(0.80, y_bg + 0.02, "0–9,600\nmsg/s", ha="left", va="center",
              fontsize=6.1, color=st.AMBER_DARK, linespacing=1.05, zorder=3)
    ax_b.text(6.25, y_bg + 0.02, "No burst", ha="center", va="center",
              fontsize=6.5, style="italic", color=st.MID_GREY, zorder=3)

    # Track 3: Q7 Control
    ax_b.plot([0.0, 10.0], [y_ctrl - 0.16, y_ctrl - 0.16], color=st.LIGHT_GREY, lw=0.75, zorder=1)

    ax_b.add_patch(Rectangle(
        (1.60 - 0.08, y_ctrl - 0.16), 0.16, 0.40,
        facecolor=st.BLUE, edgecolor=st.INK, lw=0.75, zorder=4,
    ))
    ax_b.text(1.42, y_ctrl + 0.30, "Post-burst", ha="center", va="bottom",
              fontsize=6.4, weight="bold", color=st.BLUE_DARK, zorder=4)

    y_m = y_ctrl + 0.06
    ax_b.annotate(
        "", xy=(2.48, y_m), xytext=(1.70, y_m),
        arrowprops=dict(arrowstyle="<->,head_length=0.22,head_width=0.14", color=st.GREEN_DARK, lw=0.85),
        zorder=4,
    )
    ax_b.text(2.65, y_m, "0.90 ms\nmargin", ha="left", va="center",
              fontsize=6.3, weight="bold", color=st.GREEN_DARK, linespacing=1.05, zorder=4)

    y_miss = 0.12
    ax_b.plot([1.60, 1.60], [y_miss, y_ctrl - 0.16], color=st.VERMILION_DARK, lw=0.70, ls=":", zorder=3)
    ax_b.annotate(
        "", xy=(4.96, y_miss), xytext=(1.60, y_miss),
        arrowprops=dict(arrowstyle="-|>,head_length=0.28,head_width=0.17",
                        color=st.VERMILION_DARK, lw=0.95, ls=(0, (3, 1.5))),
        zorder=4,
    )
    ax_b.text(3.25, y_miss + 0.09, ">0.90 ms → miss gate", ha="center", va="bottom",
              fontsize=6.2, weight="bold", color=st.VERMILION_DARK, zorder=5)

    ax_b.add_patch(Rectangle(
        (6.60 - 0.08, y_ctrl - 0.16), 0.16, 0.40,
        facecolor=st.BLUE, edgecolor=st.INK, lw=0.75, zorder=4,
    ))
    ax_b.text(6.35, y_ctrl + 0.30, "Burst-free", ha="center", va="bottom",
              fontsize=6.4, weight="bold", color=st.BLUE_DARK, zorder=4)

    ax_b.set_yticks([y_ctrl, y_bg, y_gate])
    ax_b.set_yticklabels(["Q7 Control", "Q0 Burst", "Q7 TAS Gate"], fontsize=7.0, color=st.INK)
    ax_b.tick_params(axis="y", length=0, pad=5)

    ax_b.set_xticks([0.0, 1.6, 2.5, 5.0, 6.6, 7.5, 10.0])
    ax_b.set_xticklabels(["0", "1.6", "2.5", "5.0", "6.6", "7.5", "10"], fontsize=6.9)
    ax_b.set_xlabel("Time across two 5 ms control periods (ms)", fontsize=7.5, labelpad=3)

    st.save(fig, FIGURES, "runtime_load_setup", "en")
    plt.close(fig)


if __name__ == "__main__":
    main()
