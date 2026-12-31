"""Cross-layer interaction between FastDDS RELIABLE/BEST_EFFORT and IEEE 802.1CB FRER."""
from __future__ import annotations

import json
from math import hypot
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, Patch, Polygon, Rectangle

import plotstyle as ps

ROOT = Path(__file__).resolve().parents[1] / "paper"
EVID = ROOT / "evidence" / "section53_reserved_20261128"
FIGURES = ROOT / "figures"


def _draw_switch(ax, x: float, y: float, w: float = 11.0, h: float = 7.4) -> None:
    ax.add_patch(Rectangle((x - w / 2, y - h / 2), w, h, color=ps.INK, lw=0, zorder=4))
    for p in (-2.9, 0.0, 2.9):
        ax.plot(
            [x + p - 0.75, x + p + 0.75],
            [y, y],
            color=ps.WHITE,
            lw=0.9,
            solid_capstyle="butt",
            zorder=5,
        )


def _flow_arrow(ax, start, end, color, ls, lw, offset: float = 0.0, frac: float = 0.60) -> None:
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = hypot(dx, dy)
    ux, uy = dx / length, dy / length
    nx, ny = uy, -ux
    x0, y0 = start[0] + offset * nx, start[1] + offset * ny
    ax.plot(
        [x0, x0 + dx],
        [y0, y0 + dy],
        color=color,
        lw=lw,
        linestyle=ls,
        solid_capstyle="butt",
        zorder=2,
    )
    tip = (x0 + frac * dx, y0 + frac * dy)
    base = (tip[0] - 4.6 * ux, tip[1] - 4.6 * uy)
    head = [
        tip,
        (base[0] + 1.9 * nx, base[1] + 1.9 * ny),
        (base[0] - 1.9 * nx, base[1] - 1.9 * ny),
    ]
    ax.add_patch(Polygon(head, color=color, linewidth=0, zorder=3))


def _draw_topology(ax) -> None:
    ax.set_xlim(0, 440)
    ax.set_ylim(92, 0)
    ax.axis("off")

    ax.text(
        0,
        7,
        "(a) Independent four-switch all-1 Gb/s symmetric FRER ring topology",
        va="center",
        fontsize=8.0,
        weight="bold",
        color=ps.INK,
    )

    pub = (18, 53)
    ing = (76, 53)
    c1 = (146, 33)
    c2 = (146, 73)
    egr = (216, 53)
    sub = (274, 53)

    # Physical 1 Gb/s links
    for u, v in [(pub, ing), (ing, c1), (c1, egr), (ing, c2), (c2, egr), (egr, sub)]:
        ax.plot([u[0], v[0]], [u[1], v[1]], color=ps.LIGHT_GREY, lw=0.95, zorder=1)

    # Path A (amber dashed: active in single-path & FRER; single-frame fault injected on ing -> c1)
    _flow_arrow(ax, pub, ing, ps.AMBER, (0, (3.2, 1.6)), 1.25, offset=2.6, frac=0.62)
    _flow_arrow(ax, ing, c1, ps.AMBER, (0, (3.2, 1.6)), 1.25, offset=0.0, frac=0.36)
    _flow_arrow(ax, c1, egr, ps.AMBER, (0, (3.2, 1.6)), 1.25, offset=0.0, frac=0.62)
    _flow_arrow(ax, egr, sub, ps.AMBER, (0, (3.2, 1.6)), 1.25, offset=2.6, frac=0.62)

    # Path B (blue solid: FRER parallel copy)
    _flow_arrow(ax, pub, ing, ps.BLUE, "-", 1.25, offset=-2.6, frac=0.62)
    _flow_arrow(ax, ing, c2, ps.BLUE, "-", 1.25, offset=0.0, frac=0.58)
    _flow_arrow(ax, c2, egr, ps.BLUE, "-", 1.25, offset=0.0, frac=0.58)
    _flow_arrow(ax, egr, sub, ps.BLUE, "-", 1.25, offset=-2.6, frac=0.62)

    # Exact single-frame fault marker on Ingress SW -> Core SW1 (Path A)
    fx = ing[0] + 0.62 * (c1[0] - ing[0])
    fy = ing[1] + 0.62 * (c1[1] - ing[1])
    ax.scatter(
        [fx], [fy], marker="X", s=34, facecolor=ps.VERMILION,
        edgecolor=ps.VERMILION_DARK, lw=0.7, zorder=6,
    )
    ax.text(
        fx - 4, fy - 7.5, "Single-frame\nfault", ha="right", va="bottom",
        fontsize=6.4, weight="bold", color=ps.VERMILION_DARK, linespacing=1.05, zorder=6,
    )

    # Endpoints and switches
    for pt in (pub, sub):
        ax.add_patch(Circle(pt, 4.1, facecolor=ps.WHITE, edgecolor=ps.INK, lw=1.0, zorder=4))
    for pt in (ing, c1, c2, egr):
        _draw_switch(ax, pt[0], pt[1])

    # Node labels
    ax.text(pub[0], 64.5, "FastDDS\npub", ha="center", va="top", fontsize=6.7, color=ps.INK, linespacing=1.05)
    ax.text(ing[0], 64.5, "Ingress SW\n(replicate)", ha="center", va="top", fontsize=6.5, color=ps.INK, linespacing=1.05)
    ax.text(c1[0] + 6, 23.0, "Core SW1  ·  Path A", ha="center", va="bottom", fontsize=6.7, weight="bold", color=ps.AMBER_DARK)
    ax.text(c2[0], 83.5, "Core SW2  ·  Path B (FRER copy)", ha="center", va="top", fontsize=6.7, weight="bold", color=ps.BLUE_DARK)
    ax.text(egr[0], 64.5, "Egress SW\n(eliminate)", ha="center", va="top", fontsize=6.5, color=ps.INK, linespacing=1.05)
    ax.text(sub[0], 64.5, "FastDDS\nsub", ha="center", va="top", fontsize=6.7, color=ps.INK, linespacing=1.05)

    ax.text(47, 44, "1 Gb/s", ha="center", va="bottom", fontsize=6.3, color=ps.DARK_GREY)
    ax.text(245, 44, "1 Gb/s", ha="center", va="bottom", fontsize=6.3, color=ps.DARK_GREY)

    # Compact specification & legend block on the right
    lx = 296
    ax.plot([lx - 7, lx - 7], [22, 82], color=ps.LIGHT_GREY, lw=0.75)

    ax.plot([lx, lx + 16], [31, 31], color=ps.AMBER, ls=(0, (3.2, 1.6)), lw=1.25)
    ax.scatter([lx + 8], [31], marker="X", s=20, facecolor=ps.VERMILION, edgecolor=ps.VERMILION_DARK, lw=0.5, zorder=5)
    ax.text(lx + 21, 31, "Path A: single-path & FRER (4 faults/run)", ha="left", va="center", fontsize=6.6, color=ps.INK)

    ax.plot([lx, lx + 16], [48, 48], color=ps.BLUE, ls="-", lw=1.25)
    ax.text(lx + 21, 48, "Path B: FRER parallel copy (no fault)", ha="left", va="center", fontsize=6.6, color=ps.INK)

    ax.text(
        lx, 68,
        "Control: 5 ms period · 2 ms deadline · 5 ms HB\n"
        "All links 1 Gb/s · 8×20 s runs · 32 faults + 32 refs",
        ha="left", va="center", fontsize=6.4, color=ps.DARK_GREY, linespacing=1.35,
    )


def main() -> None:
    pd = json.loads((EVID / "reliable" / "paper_delivery.json").read_text())
    t3 = pd["table3_ready_to_first_take_ns"]
    seqs = ["2250", "2251", "2252", "2253"]
    one_ms = [t3[s]["OneLoss"] / 1e6 for s in seqs]
    two_ms = [t3[s]["TwoLoss"] / 1e6 for s in seqs]

    ps.apply(base_fontsize=7.8, grid=False)
    plt.rcParams["hatch.linewidth"] = 0.45

    fig = plt.figure(figsize=(ps.TEXT_WIDTH, 3.16))
    ax_topo = fig.add_axes([0.008, 0.610, 0.984, 0.380])
    ax_l = fig.add_axes([0.072, 0.130, 0.405, 0.395])
    ax_r = fig.add_axes([0.570, 0.130, 0.415, 0.395])

    # --- Panel (a): Independent 4-switch symmetric 1 Gb/s ring topology ---
    _draw_topology(ax_topo)

    # --- Panel (b): In-order blocking cascade (seq 2250..2253) ---
    x = np.arange(len(seqs))
    w = 0.35
    ax_l.grid(axis="y", ls=":", lw=0.55, color=ps.LIGHT_GREY, zorder=0)
    ax_l.axhline(2.0, color=ps.VERMILION, lw=0.95, ls=(0, (3, 2)), zorder=2)
    ax_l.text(3.48, 2.40, "2 ms deadline", ha="right", va="bottom",
              fontsize=6.6, color=ps.VERMILION, weight="bold")

    b1 = ax_l.bar(
        x - w / 2, one_ms, width=w, color=ps.AMBER, alpha=0.88,
        edgecolor=ps.INK, lw=0.6, hatch="//", label="Single-path (RTPS retx)", zorder=3,
    )
    b2 = ax_l.bar(
        x + w / 2, two_ms, width=w, color=ps.BLUE, alpha=0.90,
        edgecolor=ps.INK, lw=0.6, label="Dual-path FRER (0 retx)", zorder=3,
    )

    for rect, val in zip(b1, one_ms):
        dy = 0.35 if val > 2.0 else 0.16
        ax_l.text(
            rect.get_x() + rect.get_width() / 2, val + dy, f"{val:.2f}",
            ha="center", va="bottom", fontsize=6.6, color=ps.INK,
            weight="bold" if val > 2.0 else "normal",
            bbox=dict(boxstyle="round,pad=0.04", fc="white", ec="none", alpha=0.90) if val <= 2.0 else None,
            zorder=5,
        )
    for rect, val in zip(b2, two_ms):
        ax_l.text(
            rect.get_x() + rect.get_width() / 2, val + 0.16, f"{val:.2f}",
            ha="center", va="bottom", fontsize=6.5, color=ps.BLUE_DARK,
            bbox=dict(boxstyle="round,pad=0.04", fc="white", ec="none", alpha=0.90),
            zorder=5,
        )

    ax_l.annotate(
        "Fault target\n(RTPS repair)", xy=(0 - w / 2 + 0.08, one_ms[0] - 0.5), xytext=(0.45, 16.5),
        fontsize=6.3, color=ps.INK, ha="left", va="top",
        arrowprops=dict(arrowstyle="->", color=ps.DARK_GREY, lw=0.7, shrinkA=1, shrinkB=3),
    )
    ax_l.annotate(
        "Held in DataReader\n(in-order delivery)", xy=(1 - w / 2 + 0.08, one_ms[1] - 0.3), xytext=(1.38, 11.4),
        fontsize=6.3, color=ps.INK, ha="left", va="top",
        arrowprops=dict(arrowstyle="->", color=ps.DARK_GREY, lw=0.7, shrinkA=1, shrinkB=3),
    )

    ax_l.set_xticks(x, ["Fault\nframe", "+1\ncycle", "+2\ncycles", "+3\ncycles"], fontsize=6.8)
    ax_l.set_xlim(-0.55, 3.55)
    ax_l.set_ylim(0, 19.2)
    ax_l.set_yticks([0, 4, 8, 12, 16])
    ax_l.set_ylabel("Delivery latency (ms)", fontsize=7.6)
    ax_l.set_title("(b) In-order blocking cascade (representative run)", loc="left", pad=5, fontsize=8.0, weight="bold")
    ax_l.legend(loc="upper right", bbox_to_anchor=(1.01, 1.01), fontsize=6.4, handlelength=1.25, labelspacing=0.25)

    # --- Panel (c): 8-run cross-layer outcome across 32 single-frame faults ---
    cats = ["BEST_EFFORT\nSingle-path", "RELIABLE\nSingle-path", "BEST_EFFORT\nFRER", "RELIABLE\nFRER"]
    xc = np.arange(len(cats))
    bw = 0.54

    ax_r.grid(axis="y", ls=":", lw=0.55, color=ps.LIGHT_GREY, zorder=0)
    ax_r.bar(
        xc[0], 32, width=bw, color=ps.VERMILION, alpha=0.85,
        edgecolor=ps.INK, lw=0.6, hatch="xx", zorder=3,
    )
    ax_r.bar(
        xc[1], 32, width=bw, color=ps.AMBER, alpha=0.88,
        edgecolor=ps.INK, lw=0.6, hatch="//", zorder=3,
    )
    ax_r.bar(
        xc[1], 55, bottom=32, width=bw, color=ps.PURPLE, alpha=0.82,
        edgecolor=ps.INK, lw=0.6, hatch="..", zorder=3,
    )
    ax_r.bar([xc[2], xc[3]], [0.0, 0.0], width=bw, color=ps.BLUE, edgecolor=ps.INK, lw=0.6, zorder=3)

    ax_r.text(xc[0], 34, "32 lost", ha="center", va="bottom", fontsize=6.6, color=ps.INK)
    ax_r.text(xc[1], 16, "32", ha="center", va="center", fontsize=6.8, color=ps.INK, weight="bold",
              bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85))
    ax_r.text(xc[1], 32 + 27.5, "55", ha="center", va="center", fontsize=6.8, color=ps.INK, weight="bold",
              bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85))
    ax_r.text(xc[1], 89.5, "87 missed", ha="center", va="bottom", fontsize=6.6, color=ps.INK, weight="bold")
    ax_r.text(xc[2], 3.5, "0 missed", ha="center", va="bottom", fontsize=6.6, color=ps.BLUE_DARK, weight="bold")
    ax_r.text(xc[3], 3.5, "0 missed", ha="center", va="bottom", fontsize=6.6, color=ps.BLUE_DARK, weight="bold")

    ax_r.set_xticks(xc, cats, fontsize=6.4)
    ax_r.set_xlim(-0.55, 3.55)
    ax_r.set_ylim(0, 112)
    ax_r.set_yticks([0, 25, 50, 75, 100])
    ax_r.set_ylabel("Deadline misses (> 2 ms / lost)", fontsize=7.5)
    ax_r.set_title("(c) 8-run summary (32 faults per arm)", loc="left", pad=5, fontsize=8.0, weight="bold")

    legend_handles = [
        Patch(facecolor=ps.VERMILION, alpha=0.85, edgecolor=ps.INK, hatch="xx", label="Lost (BEST_EFFORT)"),
        Patch(facecolor=ps.AMBER, alpha=0.88, edgecolor=ps.INK, hatch="//", label="Retransmitted late"),
        Patch(facecolor=ps.PURPLE, alpha=0.82, edgecolor=ps.INK, hatch="..", label="Blocked follower"),
    ]
    ax_r.legend(
        handles=legend_handles, loc="upper right", bbox_to_anchor=(1.01, 1.00),
        handlelength=1.2, fontsize=6.3, labelspacing=0.25,
    )

    ps.save(fig, FIGURES, "frer_reliable_interaction", "en")
    plt.close(fig)


if __name__ == "__main__":
    main()
