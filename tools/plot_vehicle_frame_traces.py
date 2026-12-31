"""Draw §5.1 Figure 4: (a) Steering FIFO blocking vs TAS isolation and (b) dual-slope CBS credit traces."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle

import plotstyle as st

ROOT = Path(__file__).resolve().parents[1]
TRACES = ROOT / "paper" / "evidence" / "zonal_config_20261206" / "zonal_traces.json"
OUT = ROOT / "paper" / "figures"


def main():
    st.apply(grid=False)
    tr = json.loads(TRACES.read_text(encoding="utf-8"))
    fifo = tr["fifo_blocked"]
    tas = tr["tas_protected"]
    cbs6 = tr["C2_TAS_CBS6_cbs"]
    cbs2 = tr["C3_TAS_CBS2_cbs"]

    fig = plt.figure(figsize=(st.COL_WIDTH, 3.65))

    # --- Panel (a): Steering FIFO blocking vs TAS protected window ---
    ax_a = fig.add_axes([0.20, 0.62, 0.77, 0.30])
    ax_a.set_title(
        "(a) Steering at front-right egress (C1 FIFO vs C2 TAS)",
        loc="left",
        fontsize=8.0,
        weight="bold",
        color=st.INK,
        pad=5,
        x=-0.24,
    )

    # Top row y=1.35: C1 FIFO blocked by 13 video frames
    y_c1 = 1.35
    h = 0.42
    for s_us, e_us in fifo["video_intervals_us"]:
        x0 = max(0.0, s_us / 1000.0)
        x1 = e_us / 1000.0
        if x1 > x0:
            ax_a.add_patch(
                Rectangle(
                    (x0, y_c1 - h / 2),
                    x1 - x0,
                    h,
                    facecolor=st.FILL["io"],
                    edgecolor=st.AMBER,
                    lw=0.65,
                    hatch="///",
                    zorder=2,
                )
            )
    ax_a.add_patch(
        Rectangle(
            (fifo["send_start_us"] / 1000.0, y_c1 - h / 2),
            fifo["full_frame_us"] / 1000.0,
            h,
            facecolor=st.BLUE,
            edgecolor=st.INK,
            lw=0.7,
            zorder=4,
        )
    )
    ax_a.plot([0, 0], [y_c1 - 0.28, y_c1 + 0.28], color=st.INK, lw=1.2, zorder=5)
    ax_a.text(0.0, y_c1 - 0.30, "Arrive", ha="left", va="top", fontsize=6.3, color=st.INK, weight="bold")
    ax_a.text(0.68, y_c1 + 0.30, "13 best-effort video frames (1.45 ms wait)", ha="center", va="bottom", fontsize=6.6, color=st.INK)
    ax_a.text(1.46, y_c1 + 0.30, "Steering send", ha="center", va="bottom", fontsize=6.6, color=st.BLUE, weight="bold")

    # Bottom row y=0.45: C2 TAS protected window (0 us wait despite 14 queued video frames)
    y_c2 = 0.45
    ax_a.add_patch(
        Rectangle((0.0, y_c2 - h / 2), 0.50, h, facecolor=st.TINT["green_pale"], edgecolor=st.GREEN, lw=0.75, zorder=2)
    )
    ax_a.add_patch(
        Rectangle((0.50, y_c2 - h / 2), 0.50, h, facecolor=st.PALE_GREY, edgecolor=st.MID_GREY, lw=0.7, zorder=2)
    )
    ax_a.add_patch(
        Rectangle((1.00, y_c2 - h / 2), 0.50, h, facecolor=st.TINT["green_pale"], edgecolor=st.GREEN, lw=0.75, zorder=2)
    )
    # Show steering immediate departure at 0.208 ms inside open Q7 window
    arr_ms = tas["arrival_us"] / 1000.0
    tx_ms = tas["full_frame_us"] / 1000.0
    ax_a.add_patch(
        Rectangle((arr_ms, y_c2 - h / 2), tx_ms, h, facecolor=st.BLUE, edgecolor=st.INK, lw=0.7, zorder=4)
    )
    ax_a.annotate(
        "Immediate send (0 µs wait,\n14 video frames held in Q0)",
        xy=(arr_ms + tx_ms / 2, y_c2 + h / 2),
        xytext=(0.56, y_c2 + 0.28),
        fontsize=6.5,
        color=st.GREEN,
        weight="bold",
        va="bottom",
        ha="left",
        arrowprops=dict(arrowstyle="->", color=st.GREEN, lw=0.8, shrinkA=0, shrinkB=1),
    )
    ax_a.text(0.25, y_c2 - 0.34, "Q7 open", ha="center", va="top", fontsize=6.4, color=st.GREEN)
    ax_a.text(0.75, y_c2 - 0.34, "Q0 open", ha="center", va="top", fontsize=6.4, color=st.DARK_GREY)
    ax_a.text(1.25, y_c2 - 0.34, "Q7 open", ha="center", va="top", fontsize=6.4, color=st.GREEN)

    ax_a.set_xlim(-0.04, 1.70)
    ax_a.set_ylim(-0.06, 1.98)
    ax_a.set_yticks([y_c2, y_c1])
    ax_a.set_yticklabels(["C2 TAS", "C1 FIFO"], fontsize=7.2)
    ax_a.set_xlabel("Simulation time (ms)", fontsize=7.5)
    ax_a.tick_params(axis="y", length=0)

    # --- Panel (b): Dual-slope CBS credit traces (C2 6 Mb/s vs C3 2 Mb/s) ---
    ax_b_top = fig.add_axes([0.20, 0.35, 0.77, 0.13])
    ax_b = fig.add_axes([0.20, 0.10, 0.77, 0.24], sharex=ax_b_top)

    ax_b_top.set_title(
        "(b) Perception Q5 CBS credit evolution (C2 vs C3)",
        loc="left",
        fontsize=8.0,
        weight="bold",
        color=st.INK,
        pad=5,
        x=-0.24,
    )

    # Egress frame bars (top strip)
    ax_b_top.axhline(0.5, color=st.LIGHT_GREY, lw=0.9, zorder=1)
    # Frame A (common 0 -> 58.72 us)
    ax_b_top.add_patch(Rectangle((0.0, 0.25), cbs6["a_e_us"] / 1000.0, 0.5, facecolor=st.BLUE, edgecolor=st.INK, lw=0.65, zorder=3))
    ax_b_top.text(0.03, 0.82, "A", ha="center", va="bottom", fontsize=7.0, weight="bold", color=st.INK)
    # Frame B in C2 (6 Mb/s)
    b6_s = cbs6["b_s_us"] / 1000.0
    b6_w = (cbs6["b_e_us"] - cbs6["b_s_us"]) / 1000.0
    ax_b_top.add_patch(Rectangle((b6_s, 0.25), b6_w, 0.5, facecolor=st.GREEN, edgecolor=st.INK, lw=0.65, zorder=3))
    ax_b_top.text(b6_s + b6_w / 2, 0.82, "B (6 Mb/s)", ha="center", va="bottom", fontsize=6.8, weight="bold", color=st.GREEN)
    # Frame B in C3 (2 Mb/s)
    b2_s = cbs2["b_s_us"] / 1000.0
    b2_w = (cbs2["b_e_us"] - cbs2["b_s_us"]) / 1000.0
    ax_b_top.add_patch(Rectangle((b2_s, 0.25), b2_w, 0.5, facecolor=st.VERMILION, edgecolor=st.INK, lw=0.65, zorder=3))
    ax_b_top.text(b2_s + b2_w / 2, 0.82, "B (2 Mb/s)", ha="center", va="bottom", fontsize=6.8, weight="bold", color=st.VERMILION)
    ax_b_top.axvline(2.0, color=st.DARK_GREY, ls=":", lw=0.95, zorder=2)
    ax_b_top.text(2.03, 0.5, "2 ms\nbudget", ha="left", va="center", fontsize=6.5, color=st.DARK_GREY)
    ax_b_top.set_ylim(0, 1.15)
    ax_b_top.set_yticks([0.5])
    ax_b_top.set_yticklabels(["Egress"], fontsize=7.2)
    ax_b_top.tick_params(axis="x", which="both", bottom=False, labelbottom=False)
    ax_b_top.tick_params(axis="y", length=0)
    ax_b_top.spines["bottom"].set_visible(False)

    # Credit curves (bottom strip)
    ax_b.axhline(0.0, color=st.MID_GREY, lw=0.8, zorder=1)
    ax_b.axvline(2.0, color=st.DARK_GREY, ls=":", lw=0.95, zorder=1)

    t6 = [0.0, cbs6["a_e_us"] / 1000.0, b6_s, cbs6["b_e_us"] / 1000.0]
    c6 = [0.0, cbs6["min_credit_kbit"], 0.0, cbs6["min_credit_kbit"]]
    ax_b.plot(t6, c6, color=st.GREEN, lw=1.6, label="C2: 6 Mb/s (service 1.05 ms)", zorder=4)
    ax_b.scatter([b6_s], [0.0], s=24, facecolor=st.WHITE, edgecolor=st.GREEN, lw=1.3, zorder=5)

    t2 = [0.0, cbs2["a_e_us"] / 1000.0, b2_s, cbs2["b_e_us"] / 1000.0]
    c2 = [0.0, cbs2["min_credit_kbit"], 0.0, cbs2["min_credit_kbit"]]
    ax_b.plot(t2, c2, color=st.VERMILION, ls="--", lw=1.6, label="C3: 2 Mb/s (service 3.04 ms)", zorder=3)
    ax_b.scatter([b2_s], [0.0], s=24, marker="D", facecolor=st.WHITE, edgecolor=st.VERMILION, lw=1.3, zorder=5)

    ax_b.set_xlim(-0.08, 3.36)
    ax_b.set_ylim(-6.4, 0.9)
    ax_b.set_yticks([-6, -3, 0])
    ax_b.set_ylabel("Credit (kbit)", fontsize=7.5)
    ax_b.set_xlabel("Simulation time (ms)", fontsize=7.5)
    leg = ax_b.legend(
        loc="lower right",
        bbox_to_anchor=(0.86, 0.01),
        frameon=True,
        facecolor=st.WHITE,
        edgecolor="none",
        framealpha=0.94,
        borderpad=0.18,
        fontsize=6.3,
        handlelength=1.4,
    )
    leg.set_zorder(6)

    st.save(fig, OUT, "vehicle_frame_traces", "en")
    plt.close(fig)
    print("Saved vehicle_frame_traces.{pdf,svg,png}")


if __name__ == "__main__":
    main()
