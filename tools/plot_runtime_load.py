"""Formal scheduling sweep, 3-way component ablation, and 4-panel dual-clock anatomy."""
from __future__ import annotations

import json
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import StrMethodFormatter

import plotstyle as ps

ROOT = Path(__file__).resolve().parents[1] / "paper"
EVID = ROOT / "evidence" / "sched_ablation_20261206"
FIGURES = ROOT / "figures"

ARM_STYLE = {
    "inet":   ("INET 4.6.0",     ps.AMBER,  "o", "--", 4.4, "white"),
    "ioonly": ("IO-Thread Only", ps.PURPLE, "^", "-.", 4.6, "white"),
    "rtdots": ("RT-DoTS",        ps.BLUE,   "s", "-",  4.2, ps.BLUE),
}


def draw_sweep_and_ablation() -> None:
    sched = json.loads((EVID / "sched_summary.json").read_text())
    grp = defaultdict(list)
    paced = defaultdict(list)
    for r in sched:
        if r["phase"] == "sweep":
            grp[(r["arm"], r["burst"])].append(r)
        elif r["phase"] == "paced":
            paced[(r["arm"], r["burst"])].append(r)

    ps.apply(base_fontsize=8.1, grid=False)
    plt.rcParams["hatch.linewidth"] = 0.45
    fig, (ax_l, ax_r) = plt.subplots(
        1, 2, figsize=(ps.TEXT_WIDTH, 2.48),
        gridspec_kw={"width_ratios": [1.22, 1.05]},
    )
    fig.subplots_adjust(left=0.072, right=0.988, top=0.785, bottom=0.20, wspace=0.24)

    # --- Panel (a): On-time delivery rate across 0..9,600 msg/s ---
    rates_all = [0, 8, 16, 20, 32, 64, 96]
    x_pos = np.arange(len(rates_all))
    x_labels = [f"{b * 100:,}" for b in rates_all]

    ax_l.grid(axis="y", ls=":", lw=0.55, color=ps.LIGHT_GREY, zorder=0)

    for arm in ("inet", "ioonly", "rtdots"):
        label, color, marker, ls, ms, mfc = ARM_STYLE[arm]
        xs, meds = [], []
        for idx, b in enumerate(rates_all):
            rs = grp.get((arm, b), [])
            if not rs:
                continue
            vals = [r["ctrl"]["on_time_2ms_pct"] for r in rs]
            xs.append(idx)
            meds.append(statistics.median(vals))
            if max(vals) - min(vals) > 2.0:
                ax_l.vlines(idx, min(vals), max(vals), color=color, lw=1.1, alpha=0.85, zorder=3)
                ax_l.plot([idx - 0.08, idx + 0.08], [min(vals), min(vals)], color=color, lw=1.0, zorder=3)
                ax_l.plot([idx - 0.08, idx + 0.08], [max(vals), max(vals)], color=color, lw=1.0, zorder=3)
        ax_l.plot(
            xs, meds, color=color, marker=marker, ls=ls, ms=ms,
            mfc=mfc, mec=color, mew=1.0, lw=1.45, label=label, zorder=4,
        )

    # Evenly paced controls at 3,200 (idx=4) and 9,600 (idx=6)
    paced_rt_32 = statistics.median([r["ctrl"]["on_time_2ms_pct"] for r in paced[("rtdots", 32)]])
    paced_in_32 = statistics.median([r["ctrl"]["on_time_2ms_pct"] for r in paced[("inet", 32)]])
    paced_rt_96 = statistics.median([r["ctrl"]["on_time_2ms_pct"] for r in paced[("rtdots", 96)]])
    paced_in_96 = statistics.median([r["ctrl"]["on_time_2ms_pct"] for r in paced[("inet", 96)]])

    ax_l.plot([4, 4], [50.0, paced_rt_32], color=ps.BLUE, ls=":", lw=1.0, zorder=3)
    ax_l.scatter([4, 6], [paced_rt_32, paced_rt_96], marker="*", s=62,
                 color=ps.BLUE, edgecolor=ps.INK, linewidth=0.6, zorder=6)
    ax_l.scatter([4 - 0.12, 6 - 0.10], [paced_in_32, paced_in_96], marker="*", s=56,
                 color=ps.WHITE, edgecolor=ps.AMBER_DARK, linewidth=0.85, zorder=6)

    ax_l.annotate(
        "Paced RT-DoTS",
        xy=(4.08, 99.0), xytext=(4.60, 88.0),
        fontsize=6.6, color=ps.BLUE_DARK, ha="left", va="center", weight="bold",
        arrowprops=dict(arrowstyle="->", color=ps.BLUE, lw=0.75, shrinkA=1, shrinkB=3),
    )

    ax_l.set_xticks(x_pos, x_labels)
    ax_l.set_xlim(-0.35, len(rates_all) - 0.35)
    ax_l.set_ylim(-6, 110)
    ax_l.set_yticks([0, 25, 50, 75, 100])
    ax_l.set_ylabel("Control on-time delivery ≤ 2 ms (%)")
    ax_l.set_xlabel("Background rate (msg/s)")
    ax_l.set_title("(a) On-time delivery across load regimes", loc="left", pad=7, weight="bold")

    # --- Panel (b): Post-burst control P99 (1,600 & 2,000 bursty + 3,200 paced) ---
    ax_r.grid(axis="y", ls=":", lw=0.55, color=ps.LIGHT_GREY, zorder=0)
    ax_r.axhline(2.0, color=ps.VERMILION, lw=1.0, ls=(0, (3, 2)), zorder=2)
    ax_r.text(0.24, 2.09, "2 ms deadline", ha="center", va="bottom",
              fontsize=6.6, color=ps.VERMILION, weight="bold")

    bar_w = 0.23
    arm_order = ["inet", "ioonly", "rtdots"]
    bar_colors = {"inet": ps.AMBER, "ioonly": ps.PURPLE, "rtdots": ps.BLUE}
    bar_hatches = {"inet": "//", "ioonly": "..", "rtdots": ""}

    # Bursty groups at x=0 (1,600) and x=1 (2,000)
    for t_idx, b in enumerate([16, 20]):
        for a_idx, arm in enumerate(arm_order):
            rs = grp[(arm, b)]
            vals = [r["ctrl"]["slot0_p99_us"] / 1000.0 for r in rs]
            med = statistics.median(vals)
            xc = t_idx + (a_idx - 1) * (bar_w + 0.03)
            ax_r.bar(
                xc, med, width=bar_w, color=bar_colors[arm], alpha=0.82,
                edgecolor=ps.INK, linewidth=0.65, hatch=bar_hatches[arm], zorder=3,
            )
            ax_r.text(
                xc, med + 0.09, f"{med:.2f}",
                ha="center", va="bottom", fontsize=6.7, color=ps.INK,
                weight="bold" if arm == "rtdots" else "normal",
            )

    # Subtle separator before 3,200 evenly paced control (x=2.05)
    ax_r.axvline(1.52, color=ps.MID_GREY, ls="--", lw=0.75, zorder=2)
    x_paced = 2.05
    for offset_idx, arm in enumerate(["inet", "rtdots"]):
        rs = paced[(arm, 32)]
        vals = [r["ctrl"]["slot0_p99_us"] / 1000.0 for r in rs]
        med = statistics.median(vals)
        xc = x_paced + (-0.5 + offset_idx) * (bar_w + 0.06)
        ax_r.bar(
            xc, med, width=bar_w, color=bar_colors[arm], alpha=0.82,
            edgecolor=ps.INK, linewidth=0.65, hatch=bar_hatches[arm], zorder=3,
        )
        ax_r.text(
            xc, med + 0.09, f"{med:.2f}",
            ha="center", va="bottom", fontsize=6.7, color=ps.INK,
            weight="bold" if arm == "rtdots" else "normal",
        )

    ax_r.set_xticks([0, 1, x_paced], ["1,600\n(bursty)", "2,000\n(bursty)", "3,200\n(paced)"])
    ax_r.set_xlim(-0.52, 2.58)
    ax_r.set_ylim(0, 4.35)
    ax_r.set_yticks([0, 1, 2, 3, 4])
    ax_r.set_ylabel("Control P99 latency (ms)")
    ax_r.set_xlabel("Background load and arrival pattern (msg/s)")
    ax_r.set_title("(b) Control P99 (post-burst / paced)", loc="left", pad=7, weight="bold")

    # Unified top legend (2 clean rows or 4 crisp items)
    handles = [
        Line2D([], [], color=ps.AMBER, marker="o", ls="--", ms=4.2, mfc="white", mec=ps.AMBER, lw=1.4, label="INET 4.6.0"),
        Line2D([], [], color=ps.PURPLE, marker="^", ls="-.", ms=4.4, mfc="white", mec=ps.PURPLE, lw=1.4, label="IO-Only (no pre-dispatch handoff)"),
        Line2D([], [], color=ps.BLUE, marker="s", ls="-", ms=4.0, mfc=ps.BLUE, mec=ps.BLUE, lw=1.4, label="RT-DoTS (full runtime)"),
        Line2D([], [], color="none", marker="*", ms=7.2, mfc=ps.BLUE, mec=ps.INK, mew=0.6, label="Paced control (filled: RT-DoTS, open: INET)"),
    ]
    fig.legend(
        handles=handles, loc="upper center", ncol=2,
        bbox_to_anchor=(0.52, 1.01), columnspacing=1.8, handlelength=2.0,
        fontsize=7.1, labelspacing=0.22,
    )

    ps.save(fig, FIGURES, "runtime_load_sweep", "en")
    plt.close(fig)


# --- Figure 4: Two-panel shared-row breakdown of seq=1000 (Wall latency vs Sim gate) ---
DIAG_ROWS = [
    ("diag-inet-20",   "INET 4.6.0", "2,000 msg/s"),
    ("diag-ioonly-20", "IO-Only",    "2,000 msg/s"),
    ("diag-rtdots-20", "RT-DoTS",    "2,000 msg/s"),
    ("diag-rtdots-32", "RT-DoTS",    "3,200 msg/s"),
]


def draw_frames() -> None:
    diags = json.loads((EVID / "diag_summary.json").read_text())
    ps.apply(base_fontsize=8.0, grid=False)
    plt.rcParams["hatch.linewidth"] = 0.45

    fig, (ax_w, ax_s) = plt.subplots(
        1, 2, sharey=True, figsize=(ps.TEXT_WIDTH, 2.48),
        gridspec_kw={"width_ratios": [1.14, 1.0], "wspace": 0.08},
    )
    fig.subplots_adjust(left=0.155, right=0.985, top=0.735, bottom=0.185)

    n_rows = len(DIAG_ROWS)
    ys = np.arange(n_rows)[::-1]  # top row = 3 (INET), bottom row = 0 (RT-DoTS 3,200)
    bar_h = 0.54

    for y, (key, name, rate) in zip(ys, DIAG_ROWS):
        d = diags[key]
        s = d["samples"]["1000"]
        w0 = s["write"]       # Origin = actual DDS write (shared 2.00 ms deadline)
        w0_sim = w0 - d["epoch"]

        ready = (s["ready_hi"] - w0) / 1e6
        read = (s["read"] - w0) / 1e6
        entry_w = (s["entry_wall"] - w0) / 1e6
        take = (s["take"] - w0) / 1e6

        entry_s = (s["entry_model"] - w0_sim) / 1e6
        deq_s = (s["dequeue_model"] - w0_sim) / 1e6
        close_s = (s["close_model"] - w0_sim) / 1e6
        next_open_s = close_s + 2.50
        missed = bool(s["miss"])
        late = bool(s["late"])

        # === Panel (a): Wall-clock end-to-end latency breakdown (stacked bars) ===
        tap_w = read - ready
        cpu_w = entry_w - read
        post_w = take - entry_w

        ax_w.barh(y, ready, left=0.0, height=bar_h,
                  color=ps.LIGHT_GREY, edgecolor=ps.INK, lw=0.45, zorder=3)
        ax_w.barh(y, tap_w, left=ready, height=bar_h,
                  color=ps.AMBER, alpha=0.90, edgecolor=ps.INK, lw=0.55, zorder=3)
        ax_w.barh(y, cpu_w, left=read, height=bar_h,
                  color=ps.BLUE, alpha=0.82, edgecolor=ps.INK, lw=0.55, zorder=3)
        if missed:
            ax_w.barh(y, post_w, left=entry_w, height=bar_h,
                      color=ps.TINT["vermilion_mid"], edgecolor=ps.INK, lw=0.55, hatch="///", zorder=3)
        else:
            ax_w.barh(y, post_w, left=entry_w, height=bar_h,
                      color=ps.TINT["green_mid"], edgecolor=ps.INK, lw=0.55, zorder=3)

        tot_lbl = f"{take:.2f} ms" if late else f"{take:.2f} ms (on time)"
        ax_w.text(take + 0.08, y, tot_lbl,
                  ha="left", va="center", fontsize=7.0, weight="bold",
                  color=ps.VERMILION_DARK if late else ps.GREEN_DARK,
                  bbox=dict(boxstyle="round,pad=0.06", fc="white", ec="none", alpha=0.92),
                  zorder=5)

        # === Panel (b): Simulation-time switch gate outcome (event markers, no shared bar) ===
        sx_max = 3.75
        ax_s.add_patch(Rectangle(
            (0.0, y - bar_h / 2), close_s, bar_h,
            facecolor=ps.TINT["green_pale"], edgecolor=ps.GREEN, lw=0.50, zorder=1,
        ))
        ax_s.add_patch(Rectangle(
            (close_s, y - bar_h / 2), 2.50, bar_h,
            facecolor=ps.PALE_GREY, edgecolor=ps.LIGHT_GREY, lw=0.45, zorder=1,
        ))
        ax_s.add_patch(Rectangle(
            (next_open_s, y - bar_h / 2), sx_max - next_open_s, bar_h,
            facecolor=ps.TINT["green_pale"], edgecolor=ps.GREEN, lw=0.50, zorder=1,
        ))

        if missed:
            # Clean red span (entry diamond -> dequeue triangle), visually distinct from Panel (a) bars
            ax_s.plot([entry_s, deq_s], [y, y], color=ps.VERMILION, lw=2.1, zorder=4)
            ax_s.plot(entry_s, y, marker="D", ms=4.2, color=ps.VERMILION, mec=ps.INK, mew=0.55, zorder=6)
            ax_s.plot(deq_s, y, marker="^", ms=4.8, color=ps.VERMILION, mec=ps.INK, mew=0.55, zorder=6)
            wait_s = deq_s - entry_s
            lbl_s = f"entry {entry_s:.2f} ms"
            if wait_s > 1.2:
                ax_s.text(
                    entry_s + 0.16, y, lbl_s,
                    ha="left", va="center", fontsize=6.6, color=ps.VERMILION_DARK, weight="bold",
                    bbox=dict(boxstyle="round,pad=0.10", fc="white", ec="none", alpha=0.95),
                    zorder=6,
                )
            else:
                ax_s.text(
                    entry_s - 0.14, y, lbl_s,
                    ha="right", va="center", fontsize=6.6, color=ps.VERMILION_DARK, weight="bold",
                    bbox=dict(boxstyle="round,pad=0.10", fc="white", ec="none", alpha=0.94),
                    zorder=6,
                )
        else:
            ax_s.plot(deq_s, y, marker="o", ms=5.0, color=ps.GREEN, mec=ps.INK, mew=0.65, zorder=5)
            ax_s.text(
                deq_s + 0.12, y,
                f"{deq_s:.3f} ms",
                ha="left", va="center", fontsize=6.7, color=ps.GREEN_DARK, weight="bold",
                bbox=dict(boxstyle="round,pad=0.08", fc="white", ec="none", alpha=0.95),
                zorder=6,
            )

    # Panel (a) formatting
    ax_w.plot([2.00, 2.00], [-0.55, 3.36], color=ps.VERMILION, lw=1.05, ls=(0, (3, 2)), zorder=2)
    ax_w.text(2.00, 3.40, "2 ms deadline", ha="center", va="bottom",
              fontsize=6.9, color=ps.VERMILION, weight="bold")
    ax_w.set_xlim(0.0, 4.25)
    ax_w.set_xticks([0, 1, 2, 3, 4])
    ax_w.set_ylim(-0.48, 3.62)
    ax_w.set_yticks(ys)
    ax_w.set_yticklabels([f"{name}\n({rate})" for _, name, rate in DIAG_ROWS],
                         fontsize=7.4, weight="bold", color=ps.INK)
    ax_w.tick_params(axis="y", length=0, pad=5)
    ax_w.set_xlabel("Wall-clock time (ms)", fontsize=7.8)
    ax_w.set_title("(a) End-to-end latency (Wall time)",
                   loc="left", fontsize=8.2, weight="bold", pad=25)

    # Panel (b) formatting
    ax_s.text(0.40, 3.40, "Open", ha="center", va="bottom",
              fontsize=6.8, color=ps.GREEN_DARK, weight="bold")
    ax_s.text(2.06, 3.40, "Closed", ha="center", va="bottom",
              fontsize=6.8, color=ps.DARK_GREY, weight="bold")
    ax_s.text(3.53, 3.40, "Next", ha="center", va="bottom",
              fontsize=6.8, color=ps.GREEN_DARK, weight="bold")
    ax_s.set_xlim(0.0, 3.75)
    ax_s.set_xticks([0, 1, 2, 3])
    ax_s.tick_params(axis="y", length=0)
    ax_s.spines["left"].set_visible(False)
    ax_s.set_xlabel("Simulation time (ms)", fontsize=7.8)
    ax_s.set_title("(b) Switch gate outcome (Sim time)",
                   loc="left", fontsize=8.2, weight="bold", pad=25)

    # Separate panel-specific legends so Panel (a) bar durations never get conflated with Panel (b) gate events
    leg_w = [
        Rectangle((0, 0), 1, 1, facecolor=ps.AMBER, alpha=0.90, edgecolor=ps.INK, lw=0.55, label="Unread in TAP"),
        Rectangle((0, 0), 1, 1, facecolor=ps.TINT["vermilion_mid"], edgecolor=ps.INK, lw=0.55, hatch="///", label="Gate-miss wait + delivery"),
        Rectangle((0, 0), 1, 1, facecolor=ps.BLUE, alpha=0.82, edgecolor=ps.INK, lw=0.55, label="CPU busy with burst"),
        Rectangle((0, 0), 1, 1, facecolor=ps.TINT["green_mid"], edgecolor=ps.INK, lw=0.55, label="Normal delivery"),
    ]
    ax_w.legend(
        handles=leg_w, loc="lower left", bbox_to_anchor=(-0.01, 1.005),
        ncol=2, frameon=False, fontsize=6.7, columnspacing=0.95,
        handlelength=1.25, handletextpad=0.45, labelspacing=0.25,
    )

    leg_s = [
        Line2D([], [], color=ps.VERMILION, lw=2.0, marker="D", ms=4.2, mec=ps.INK, mew=0.55,
               label="Missed gate (entry → next open)"),
        Line2D([], [], color="none", marker="o", ms=4.8, mfc=ps.GREEN, mec=ps.INK, mew=0.6,
               label="Passed open gate"),
    ]
    ax_s.legend(
        handles=leg_s, loc="lower left", bbox_to_anchor=(-0.01, 1.005),
        ncol=1, frameon=False, fontsize=6.7,
        handlelength=1.45, handletextpad=0.45, labelspacing=0.25,
    )

    ps.save(fig, FIGURES, "runtime_load_frame", "en")
    plt.close(fig)


if __name__ == "__main__":
    draw_sweep_and_ablation()
    draw_frames()
