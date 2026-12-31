"""Draw §5.3 Figure 7: (a) Ring capacity sizing & overflow boundary and (b) control submission latency vs Theorem 1 bound."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

import plotstyle as st

ROOT = Path(__file__).resolve().parents[1]
EVID = ROOT / "paper" / "evidence" / "ring_boundary_20261206"
OUT = ROOT / "paper" / "figures"


def main():
    st.apply(base_fontsize=7.8, grid=True)
    plt.rcParams["hatch.linewidth"] = 0.45
    frz = json.loads((EVID / "freeze.json").read_text(encoding="utf-8"))["tiers"]
    val = json.loads((EVID / "validation.json").read_text(encoding="utf-8"))
    ovf = json.loads((EVID / "overflow.json").read_text(encoding="utf-8"))

    tiers = ["W1", "W2", "W3"]
    tier_labels = ["W1", "W2", "W3"]

    fig = plt.figure(figsize=(st.COL_WIDTH, 3.85))
    ax_a = fig.add_axes([0.155, 0.575, 0.825, 0.365])
    ax_b = fig.add_axes([0.155, 0.085, 0.825, 0.365])

    # --- Panel (a): Capacity sizing & cross-boundary overflow ---
    x = np.arange(len(tiers))
    w = 0.34
    dx = 0.19

    b_star = [frz[t]["B_star"] for t in tiers]
    peaks_val = [[r["peak_window"] for r in val[t]] for t in tiers]
    peak_max = [max(v) for v in peaks_val]
    b_under = [ovf[t][0]["k"] for t in tiers]
    drops_under = [[r["ring_drops_window"] for r in ovf[t]] for t in tiers]

    ax_a.bar(
        x - dx,
        b_under,
        width=w,
        color=st.TINT["vermilion_soft"],
        edgecolor=st.VERMILION,
        lw=0.95,
        hatch="///",
        label="Under-provisioned $B$ (overflow)",
        zorder=3,
    )
    ax_a.bar(
        x + dx,
        b_star,
        width=w,
        color=st.FILL["sim"],
        edgecolor=st.BLUE,
        lw=0.95,
        label="Selected $B^{\\!*}$ (0 drops)",
        zorder=3,
    )
    ax_a.bar(
        x + dx,
        peak_max,
        width=w * 0.66,
        color=st.BLUE,
        edgecolor=st.INK,
        lw=0.6,
        label="Observed peak at $B^{\\!*}$",
        zorder=4,
    )

    for i in range(len(tiers)):
        ax_a.text(
            x[i] - dx,
            b_under[i] + 0.6,
            f"$B={b_under[i]}$",
            ha="center",
            va="bottom",
            fontsize=6.7,
            color=st.VERMILION_DARK,
            weight="bold",
        )
        ax_a.text(
            x[i] + dx,
            b_star[i] + 0.6,
            f"$B^{{\\!*}}={b_star[i]}$",
            ha="center",
            va="bottom",
            fontsize=6.7,
            color=st.BLUE_DARK,
            weight="bold",
        )
        ax_a.text(
            x[i] + dx,
            peak_max[i] / 2,
            f"{peak_max[i]}",
            ha="center",
            va="center",
            fontsize=6.6,
            color=st.WHITE,
            weight="bold",
            zorder=5,
        )

    ax_a.set_xticks(x)
    ax_a.set_xticklabels(tier_labels, fontsize=7.0)
    ax_a.set_ylabel("Receive buffer (frames)", fontsize=7.6)
    ax_a.set_ylim(0, 33.5)
    ax_a.set_title("(a) Capacity sizing and overflow boundary", loc="left", fontsize=8.0, weight="bold", color=st.INK, pad=5)
    ax_a.legend(loc="upper left", frameon=False, fontsize=6.4, handlelength=1.3, labelspacing=0.25)

    # --- Panel (b): Control submission P99 & Max vs Theorem 1 bound Delta(B*) ---
    positions = [0.0, 0.85, 1.7, 3.0, 3.85, 4.7, 6.0, 6.85, 7.7]
    bar_labels = ["1", "2", "3", "1", "2", "3", "1", "2", "3"]
    p99_vals, max_vals = [], []
    for t in tiers:
        for r in val[t]:
            p99_vals.append(r["ctrl_submit_p99_ns"] / 1e3)
            max_vals.append(r["ctrl_submit_max_ns"] / 1e3)

    ax_b.bar(
        positions,
        p99_vals,
        width=0.58,
        color=st.TINT["blue_mid"],
        edgecolor=st.BLUE,
        lw=0.75,
        label="Measured P99",
        zorder=3,
    )
    ax_b.scatter(
        positions,
        max_vals,
        s=19,
        marker="D",
        facecolor=st.BLUE,
        edgecolor=st.INK,
        lw=0.55,
        label="Measured Max",
        zorder=5,
    )

    group_spans = [(positions[0] - 0.35, positions[2] + 0.35),
                   (positions[3] - 0.35, positions[5] + 0.35),
                   (positions[6] - 0.35, positions[8] + 0.35)]
    for idx, (t, (x0, x1)) in enumerate(zip(tiers, group_spans)):
        delta_us = frz[t]["delta_ns"] / 1e3
        ax_b.plot(
            [x0, x1],
            [delta_us, delta_us],
            color=st.INK,
            ls="--",
            lw=1.2,
            label="Bound $\\Delta(B^{\\!*})$" if idx == 0 else None,
            zorder=4,
        )
        ax_b.text(
            (x0 + x1) / 2,
            delta_us + 50,
            f"$\\Delta$={delta_us:,.0f} µs",
            ha="center",
            va="bottom",
            fontsize=6.6,
            color=st.INK,
            weight="bold",
        )
        ax_b.text(
            (x0 + x1) / 2,
            -380,
            f"{t} (runs 1–3)",
            ha="center",
            va="top",
            fontsize=6.7,
            color=st.INK,
            weight="bold",
        )

    for px, mx in zip(positions, max_vals):
        ax_b.text(
            px,
            mx + 50,
            f"{mx:.0f}",
            ha="center",
            va="bottom",
            fontsize=5.9,
            color=st.DARK_GREY,
        )

    ax_b.set_xticks(positions)
    ax_b.set_xticklabels(bar_labels, fontsize=6.6)
    ax_b.set_ylabel("Control submission (µs)", fontsize=7.6)
    ax_b.set_ylim(0, 2320)
    ax_b.set_yticks([0, 500, 1000, 1500, 2000])
    ax_b.set_xlim(-0.55, 8.25)
    ax_b.set_title("(b) Control submission latency vs. upper bound", loc="left", fontsize=8.0, weight="bold", color=st.INK, pad=5)
    ax_b.legend(loc="upper left", frameon=False, fontsize=6.4, ncol=3, columnspacing=0.75, handlelength=1.2)

    st.save(fig, OUT, "ring_submission_frame", "en")
    plt.close(fig)
    print("Saved ring_submission_frame.{pdf,svg,png}")


if __name__ == "__main__":
    main()
