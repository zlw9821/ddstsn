"""Draw §5.1 Figure 3: (a) IEEE P802.1DG zonal topology and (b) single-variable TSN config comparison."""
from __future__ import annotations

import json
from itertools import pairwise
from math import hypot
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, Polygon, Rectangle

import plotstyle as st

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "paper" / "evidence" / "zonal_config_20261206" / "zonal_summary.json"
EVIDENCE_INET = ROOT / "paper" / "evidence" / "zonal_config_20261206" / "c2_inet_summary.json"
OUT = ROOT / "paper" / "figures"

FLOW_STYLES = {
    "A": (st.BLUE, "-", 1.25),
    "B": (st.AMBER, (0, (3.2, 1.8)), 1.25),
    "V": (st.DARK_GREY, (0, (1.4, 1.4)), 1.05),
}


def physical_link(ax, *points):
    ax.plot(*zip(*points), color=st.LIGHT_GREY, lw=0.95, zorder=1)


def flow_segment(ax, start, end, source, offset):
    color, style, lw = FLOW_STYLES[source]
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = hypot(dx, dy)
    ux, uy = dx / length, dy / length
    nx, ny = uy, -ux
    x, y = start[0] + offset * nx, start[1] + offset * ny
    ax.plot(
        [x, x + dx],
        [y, y + dy],
        color=color,
        lw=lw,
        linestyle=style,
        solid_capstyle="butt",
        zorder=2,
    )
    tip = (x + 0.72 * dx, y + 0.72 * dy)
    base = (tip[0] - 4.5 * ux, tip[1] - 4.5 * uy)
    head = [
        tip,
        (base[0] + 1.85 * nx, base[1] + 1.85 * ny),
        (base[0] - 1.85 * nx, base[1] - 1.85 * ny),
    ]
    ax.add_patch(Polygon(head, color=color, linewidth=0, zorder=3))


def draw_topology(ax):
    ax.set_xlim(0, 260)
    ax.set_ylim(182, 0)
    ax.axis("off")

    ax.text(
        0,
        7,
        "(a) IEEE P802.1DG zonal topology and workloads",
        va="center",
        fontsize=8.2,
        weight="bold",
        color=st.INK,
    )

    nodes = {
        "ecu_a": (15, 38),
        "ecu_b": (15, 100),
        "rear_left": (64, 38),
        "rear_right": (64, 100),
        "central": (111, 70),
        "front_left": (158, 38),
        "front_right": (158, 100),
        "bg_cam": (198, 55),
        "sub": (246, 100),
    }
    ring = ["rear_left", "front_left", "front_right", "rear_right", "rear_left"]
    cables = [
        *pairwise(ring),
        *(("central", z) for z in ring[:-1]),
        ("ecu_a", "rear_left"),
        ("ecu_b", "rear_right"),
        ("bg_cam", "front_right"),
        ("front_right", "sub"),
    ]
    for u, v in cables:
        physical_link(ax, nodes[u], nodes[v])

    routes = [
        ("A", ["ecu_a", "rear_left", "central", "front_right", "sub"], 2.8),
        ("B", ["ecu_b", "rear_right", "front_right", "sub"], -2.8),
        ("V", ["bg_cam", "front_right", "sub"], 0.0),
    ]
    for src, route, off in routes:
        for idx, (u, v) in enumerate(pairwise(route)):
            seg_off = off if not (src == "V" and v == "sub") else -6.0
            flow_segment(ax, nodes[u], nodes[v], src, seg_off)

    endpoints = {"ecu_a", "ecu_b", "bg_cam", "sub"}
    for name, (x, y) in nodes.items():
        if name in endpoints:
            fc = st.FILL["endpoint"] if name == "bg_cam" else st.WHITE
            ax.add_patch(
                Circle((x, y), 3.6, facecolor=fc, edgecolor=st.INK, lw=1.0, zorder=4)
            )
        else:
            ax.add_patch(
                Rectangle((x - 5.2, y - 3.6), 10.4, 7.2, color=st.INK, lw=0, zorder=4)
            )
            for p in (-2.7, 0, 2.7):
                ax.plot(
                    [x + p - 0.7, x + p + 0.7],
                    [y, y],
                    color=st.WHITE,
                    lw=0.85,
                    solid_capstyle="butt",
                    zorder=5,
                )

    def lbl(x, y, txt, ha="center", size=7.0, color=st.INK):
        ax.text(x, y, txt, ha=ha, va="center", fontsize=size, color=color, linespacing=1.05, zorder=6)

    lbl(3, 56, "Steering,\nDiagnostics,\nPerception A", ha="left")
    lbl(3, 115, "Perception B", ha="left")
    lbl(64, 23, "SW-RL\nRear left")
    lbl(64, 116, "SW-RR\nRear right")
    lbl(111, 52, "SW-C\nCentral")
    lbl(158, 23, "SW-FL\nFront left")
    lbl(150, 116, "SW-FR\nFront right")
    lbl(202, 41, "Video burst\n(Q0, 1 Gb/s)", ha="center", size=6.8, color=st.DARK_GREY)
    lbl(254, 84, "DDS\nsubscriber", ha="right")
    lbl(111, 31, "1 Gb/s", size=6.8, color=st.DARK_GREY)
    lbl(202, 88, "100 Mb/s", size=6.9)
    lbl(215, 114, "Q7 TAS · Q5 CBS · Q0 BE", size=6.5, color=st.INK)

    # Clean 3-row path legend (per-flow parameters and switch paths live in Table 3)
    rows = [
        ("A", 140, "Upper path: Steering (Q7), Diagnostics (Q0), Perception A (Q5)"),
        ("B", 156, "Lower path: Perception B (Q5)"),
        ("V", 172, "Background ingress: Video burst (Q0)"),
    ]
    for src, ly, text in rows:
        c, ls, lw = FLOW_STYLES[src]
        ax.plot([3, 18], [ly, ly], color=c, ls=ls, lw=lw)
        ax.text(22, ly, text, va="center", ha="left", fontsize=6.8, color=st.INK)


def draw_comparison(ax, summary, inet_runs):
    cfgs = ["C1_FIFO", "C2_TAS_CBS6", "C3_TAS_CBS2", "C2_INET"]
    xlabels = ["C1\nFIFO", "C2\nTAS+CBS 6 Mb/s", "C3\nTAS+CBS 2 Mb/s", "C2-INET\nOfficial INET"]

    all_data = {**summary, "C2_INET": inet_runs}
    steer_runs = [[r["steer_p99"] for r in all_data[c]] for c in cfgs]
    fus99_runs = [[r["fus_p99"] for r in all_data[c]] for c in cfgs]
    fus50_runs = [[r["fus_p50"] for r in all_data[c]] for c in cfgs]
    diag_runs = [[r["diag_p99"] for r in all_data[c]] for c in cfgs]

    steer_med = [float(np.median(v)) for v in steer_runs]
    fus99_med = [float(np.median(v)) for v in fus99_runs]
    fus50_med = [float(np.median(v)) for v in fus50_runs]
    diag_med = [float(np.median(v)) for v in diag_runs]

    x = np.array([0.0, 1.0, 2.0, 3.12])
    w = 0.255

    bars1 = ax.bar(
        x - w,
        steer_med,
        width=w,
        color=st.BLUE,
        edgecolor=st.INK,
        lw=0.65,
        label="Steering P99",
        zorder=3,
    )
    bars2 = ax.bar(
        x,
        fus99_med,
        width=w,
        color=st.AMBER,
        edgecolor=st.INK,
        lw=0.65,
        hatch="///",
        label="Fusion P99 (tick = P50)",
        zorder=3,
    )
    bars3 = ax.bar(
        x + w,
        diag_med,
        width=w,
        color=st.MID_GREY,
        alpha=0.82,
        edgecolor=st.INK,
        lw=0.65,
        hatch="...",
        label="Diagnostics P99",
        zorder=3,
    )

    # Overlay Fusion P50 ticks
    for i in range(len(cfgs)):
        ax.plot(
            [x[i] - 0.10, x[i] + 0.10],
            [fus50_med[i], fus50_med[i]],
            color=st.INK,
            lw=1.5,
            zorder=6,
        )

    # Subtle divider separating RT-DoTS configs from Official INET control
    ax.axvline(2.56, color=st.MID_GREY, ls="--", lw=0.8, zorder=2)

    ax.axhline(2.0, color=st.VERMILION, ls="--", lw=0.95, zorder=2)
    ax.text(
        0.65,
        2.10,
        "2 ms\nbudget",
        fontsize=6.5,
        color=st.VERMILION,
        weight="bold",
        ha="center",
        va="bottom",
        linespacing=0.95,
    )

    for bars, meds, dy in (
        (bars1, steer_med, 0.09),
        (bars2, fus99_med, 0.09),
        (bars3, diag_med, 0.09),
    ):
        for idx, (b, val) in enumerate(zip(bars, meds)):
            ax.text(
                b.get_x() + b.get_width() / 2,
                val + dy,
                f"{val:.2f}",
                ha="center",
                va="bottom",
                fontsize=6.2,
                color=st.INK,
                weight="bold" if (bars is bars1 and idx == 1) else "normal",
                bbox=dict(boxstyle="round,pad=0.05", fc="white", ec="none", alpha=0.82),
                zorder=6,
            )

    ax.set_xticks(x)
    ax.set_xticklabels(xlabels, fontsize=6.6)
    ax.set_ylabel("Application P99 latency (ms)")
    ax.set_ylim(0, 6.85)
    ax.set_yticks([0, 1, 2, 3, 4, 5, 6])
    ax.set_xlim(-0.48, 3.60)
    ax.set_title("(b) P99 latency across TSN configs and INET control (5 runs)", loc="left", fontsize=8.2, weight="bold", color=st.INK, pad=6)
    ax.legend(loc="upper left", frameon=False, fontsize=6.6, ncol=2, columnspacing=0.9, handlelength=1.35)


def main():
    st.apply(grid=True)
    plt.rcParams["hatch.linewidth"] = 0.45
    summary = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    inet_runs = json.loads(EVIDENCE_INET.read_text(encoding="utf-8"))

    fig = plt.figure(figsize=(st.TEXT_WIDTH, 2.75))
    ax_left = fig.add_axes([0.008, 0.03, 0.475, 0.94])
    ax_right = fig.add_axes([0.555, 0.15, 0.435, 0.76])

    draw_topology(ax_left)
    draw_comparison(ax_right, summary, inet_runs)

    st.save(fig, OUT, "vehicle_backbones", "en")
    plt.close(fig)
    print("Saved vehicle_backbones.{pdf,svg,png}")


if __name__ == "__main__":
    main()
