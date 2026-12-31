#!/usr/bin/env python3
"""Draw the two-column RT-DoTS runtime architecture (Figure 1) for both manuscripts."""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

import plotstyle as ps

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "paper" / "figures"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lang", choices=("en", "both"), default="en",
                        help="Both manuscripts use the same English artwork.")
    parser.add_argument("--output-dir", type=Path, default=OUT)
    return parser.parse_args()


def draw(output_dir: Path) -> None:
    ps.apply(base_fontsize=8.0, grid=False)
    fig, ax = plt.subplots(figsize=(ps.TEXT_WIDTH, 3.60))
    fig.subplots_adjust(left=0, right=1, bottom=0, top=1)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 57.5)
    ax.axis("off")

    def box(x, y, w, h, *, fc=ps.WHITE, ec=ps.DARK_GREY, lw=0.85,
            ls="-", radius=0.8, z=2):
        ax.add_patch(FancyBboxPatch(
            (x, y), w, h,
            boxstyle=f"round,pad=0,rounding_size={radius}",
            facecolor=fc, edgecolor=ec, linewidth=lw, linestyle=ls, zorder=z,
        ))

    def text(x, y, label, *, size=7.3, weight="normal", color=ps.INK,
             ha="center", va="center", style="normal", z=6, bbox=None):
        return ax.text(
            x, y, label, fontsize=size, fontweight=weight,
            color=color, ha=ha, va=va, fontstyle=style, zorder=z,
            linespacing=1.15, bbox=bbox,
        )

    def arrow(p, q, *, color=ps.DARK_GREY, lw=1.15, ls="-", style="-|>",
              scale=9.5, shrinkA=1.2, shrinkB=1.2, z=5):
        ax.add_patch(FancyArrowPatch(
            p, q, arrowstyle=style, mutation_scale=scale, color=color,
            linewidth=lw, linestyle=ls, shrinkA=shrinkA, shrinkB=shrinkB, zorder=z,
        ))

    def polyline_arrow(pts, *, color=ps.DARK_GREY, lw=0.95, ls="--",
                       scale=8.2, z=4):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        ax.plot(xs[:-1], ys[:-1], color=color, lw=lw, ls=ls,
                solid_capstyle="butt", zorder=z)
        ax.add_patch(FancyArrowPatch(
            pts[-2], pts[-1], arrowstyle="-|>", mutation_scale=scale,
            color=color, linewidth=lw, linestyle=ls, shrinkA=0.0, shrinkB=1.2, zorder=z,
        ))

    def switch_icon(cx, cy, w=3.2, h=1.8, z=5):
        """Compact dark switch glyph echoing Figure 6(a)."""
        ax.add_patch(FancyBboxPatch(
            (cx - w / 2, cy - h / 2), w, h,
            boxstyle="round,pad=0,rounding_size=0.35",
            facecolor=ps.INK, edgecolor=ps.INK, linewidth=0.5, zorder=z,
        ))
        for dx in (-0.85, 0.0, 0.85):
            ax.add_patch(Rectangle(
                (cx + dx - 0.22, cy - 0.22), 0.44, 0.44,
                facecolor=ps.WHITE, edgecolor="none", zorder=z + 1,
            ))

    # ------------------------------------------------------------------
    # Layer 1: Real FastDDS applications in isolated Linux namespaces
    # ------------------------------------------------------------------
    box(1.2, 46.8, 44.3, 9.7, fc=ps.TINT["grey_pale"], ec=ps.DARK_GREY, lw=0.95, ls="--", radius=1.0, z=1)
    text(2.8, 55.1, "Publisher Linux Network Namespace", size=7.3, weight="bold", color=ps.INK, ha="left")
    box(3.0, 48.0, 40.7, 5.5, fc=ps.WHITE, ec=ps.INK, lw=0.85, radius=0.7, z=2)
    text(23.35, 51.8, "FastDDS Publisher", size=7.6, weight="bold", color=ps.INK)
    text(23.35, 49.4, "RTPS / UDP/IP · host clock", size=6.8, color=ps.DARK_GREY)

    box(54.5, 46.8, 44.3, 9.7, fc=ps.TINT["grey_pale"], ec=ps.DARK_GREY, lw=0.95, ls="--", radius=1.0, z=1)
    text(97.2, 55.1, "Subscriber Linux Network Namespace", size=7.3, weight="bold", color=ps.INK, ha="right")
    box(56.3, 48.0, 40.7, 5.5, fc=ps.WHITE, ec=ps.INK, lw=0.85, radius=0.7, z=2)
    text(76.65, 51.8, "FastDDS Subscriber", size=7.6, weight="bold", color=ps.INK)
    text(76.65, 49.4, "RTPS / UDP/IP · host clock", size=6.8, color=ps.DARK_GREY)

    ax.plot([50.0, 50.0], [47.7, 55.6], color=ps.MID_GREY, lw=0.7, ls=":", zorder=2)
    text(50.0, 51.6, "isolated\n(no\nloopback)", size=6.2, style="italic", color=ps.DARK_GREY,
         bbox=dict(facecolor=ps.WHITE, edgecolor="none", pad=1.0))

    # ------------------------------------------------------------------
    # Kernel boundary: bidirectional TAP devices straddling namespaces & simulator
    # ------------------------------------------------------------------
    ax.plot([1.2, 98.8], [43.0, 43.0], color=ps.MID_GREY, lw=0.85, ls="--", zorder=1)
    text(50.0, 43.0, "Linux Kernel Network Boundary", size=6.8, weight="bold", color=ps.DARK_GREY,
         bbox=dict(facecolor=ps.WHITE, edgecolor="none", pad=2.0))

    box(8.5, 41.3, 22.0, 3.4, fc=ps.INK, ec=ps.INK, lw=0.8, radius=0.65, z=3)
    text(19.5, 43.0, "Publisher-side TAP", size=7.2, weight="bold", color=ps.WHITE)

    box(69.5, 41.3, 22.0, 3.4, fc=ps.INK, ec=ps.INK, lw=0.8, radius=0.65, z=3)
    text(80.5, 43.0, "Subscriber-side TAP", size=7.2, weight="bold", color=ps.WHITE)

    # ------------------------------------------------------------------
    # Single OMNeT++ / INET Simulation Process container
    # ------------------------------------------------------------------
    box(1.2, 3.6, 97.6, 35.4, fc=ps.TINT["grey_pale"], ec=ps.INK, lw=1.05, ls="--", radius=1.1, z=0)

    # Top-center process badge
    box(33.5, 37.5, 33.0, 2.9, fc=ps.INK, ec=ps.INK, lw=0.7, radius=0.55, z=4)
    text(50.0, 38.95, "OMNeT++ / INET Simulation Process", size=7.1, weight="bold", color=ps.WHITE)

    # Scheduler title sitting cleanly above the Receive Buffer (clear of side vertical arrows)
    text(47.75, 30.2, "RT-DoTS Real-Time Scheduler", size=7.8, weight="bold", color=ps.BLUE_DARK)

    # I/O Thread (AMBER)
    box(3.0, 18.2, 28.5, 10.4, fc=ps.TINT["amber_pale"], ec=ps.AMBER, lw=1.15, radius=0.85, z=2)
    text(17.25, 26.8, "I/O Thread", size=7.8, weight="bold", color=ps.AMBER_DARK)
    text(17.25, 23.6, "poll & read all TAPs", size=7.0, color=ps.INK)
    text(17.25, 20.6, r"stamp $t_j^{read}$  →  tryPush", size=7.0, color=ps.INK)

    # Receive Buffer (SPSC, VERMILION)
    box(36.0, 18.2, 23.5, 10.4, fc=ps.TINT["vermilion_pale"], ec=ps.VERMILION, lw=1.15, radius=0.85, z=2)
    text(47.75, 26.8, "Receive Buffer (SPSC)", size=7.7, weight="bold", color=ps.VERMILION_DARK)
    text(47.75, 24.0, r"shared FIFO, capacity $B$ (frames)", size=6.75, color=ps.INK)
    for idx, x in enumerate((39.2, 43.8, 48.4, 53.0)):
        fill = ps.TINT["vermilion_soft"] if idx < 2 else ps.WHITE
        box(x, 19.6, 3.3, 2.2, fc=fill, ec=ps.VERMILION, lw=0.7, radius=0.3, z=3)
    text(47.75, 16.5, "entry released after submission", size=6.75, style="italic", color=ps.VERMILION_DARK)

    # Simulation Thread (BLUE)
    box(64.5, 16.8, 32.5, 12.6, fc=ps.TINT["blue_pale"], ec=ps.BLUE, lw=1.15, radius=0.85, z=2)
    text(80.75, 28.1, "Simulation Thread", size=7.7, weight="bold", color=ps.BLUE_DARK)
    text(80.75, 26.1, "pre-dispatch SubmitBatch()", size=6.9, color=ps.INK)
    box(66.5, 17.6, 28.5, 6.4, fc=ps.WHITE, ec=ps.BLUE, lw=0.85, radius=0.6, z=3)
    text(80.75, 22.6, "Pending Entry Events (FES)", size=7.1, weight="bold", color=ps.BLUE_DARK)
    text(80.75, 20.6, r"capacity $B_{entry}$ (frames)", size=6.85, color=ps.INK)
    text(80.75, 18.7, r"sim time $\max\{s,\,\Phi(t_j^{read})\}$", size=6.85, color=ps.INK)
    arrow((80.75, 25.15), (80.75, 24.05), color=ps.BLUE, lw=0.95, scale=7.5, shrinkA=0.0, shrinkB=0.0)

    # ------------------------------------------------------------------
    # Lower sub-layer inside Simulation Process: Simulated TSN core
    # ------------------------------------------------------------------
    box(3.0, 4.7, 94.0, 9.3, fc=ps.WHITE, ec=ps.MID_GREY, lw=0.9, radius=0.85, z=1)
    text(4.6, 12.5, "Simulated TSN Network Model (OMNeT++ / INET)", size=7.5, weight="bold", color=ps.INK, ha="left")

    box(5.5, 5.8, 23.5, 5.1, fc=ps.TINT["blue_pale"], ec=ps.INK, lw=0.85, radius=0.6, z=2)
    switch_icon(9.0, 8.35)
    text(19.6, 8.35, "Ingress Switch", size=7.2, weight="bold", color=ps.INK)

    box(33.5, 5.8, 33.0, 5.1, fc=ps.TINT["blue_soft"], ec=ps.BLUE, lw=1.05, radius=0.6, z=2)
    switch_icon(37.2, 8.35)
    text(52.2, 9.35, "TSN Switch Fabric", size=7.3, weight="bold", color=ps.BLUE_DARK)
    text(52.2, 7.2, "TAS · CBS · FRER", size=6.85, color=ps.INK)

    box(71.0, 5.8, 23.5, 5.1, fc=ps.TINT["blue_pale"], ec=ps.INK, lw=0.85, radius=0.6, z=2)
    switch_icon(74.5, 8.35)
    text(85.2, 8.35, "Egress Switch", size=7.2, weight="bold", color=ps.INK)

    # Forward solid + reverse dashed between switches
    arrow((29.2, 9.05), (33.3, 9.05), color=ps.BLUE, lw=1.15, scale=9.0)
    arrow((66.7, 9.05), (70.8, 9.05), color=ps.BLUE, lw=1.15, scale=9.0)
    arrow((33.3, 7.45), (29.2, 7.45), color=ps.DARK_GREY, lw=0.85, ls="--", scale=7.8)
    arrow((70.8, 7.45), (66.7, 7.45), color=ps.DARK_GREY, lw=0.85, ls="--", scale=7.8)

    # ------------------------------------------------------------------
    # Forward data-path arrows (SOLID, primary visual weight)
    # ------------------------------------------------------------------
    # Publisher -> Pub TAP -> I/O Thread
    arrow((17.0, 48.0), (17.0, 44.7), color=ps.AMBER, lw=1.35)
    arrow((17.0, 41.3), (17.0, 28.6), color=ps.AMBER, lw=1.35)

    # I/O Thread -> Receive Buffer -> Simulation Thread
    arrow((31.6, 23.4), (35.9, 23.4), color=ps.AMBER, lw=1.35)
    arrow((59.6, 23.4), (64.4, 23.4), color=ps.BLUE, lw=1.35)
    text(62.0, 26.1, "batch\nhandoff", size=6.6, weight="bold", color=ps.BLUE_DARK)

    # Simulation Thread -> Sub TAP -> Subscriber
    arrow((83.5, 29.4), (83.5, 41.3), color=ps.BLUE, lw=1.35)
    arrow((83.5, 44.7), (83.5, 48.0), color=ps.BLUE, lw=1.35)

    # Simulation Thread <-> Simulated TSN core
    arrow((74.0, 17.6), (74.0, 14.0), color=ps.BLUE, lw=1.25, shrinkA=0.0, shrinkB=0.6)
    text(66.8, 15.3, "entry executes", size=6.7, weight="bold", color=ps.BLUE_DARK)
    arrow((87.5, 14.0), (87.5, 16.8), color=ps.DARK_GREY, lw=1.25, shrinkA=0.6, shrinkB=0.0)
    text(92.4, 15.3, "egress", size=6.7, weight="bold", color=ps.DARK_GREY)

    # ------------------------------------------------------------------
    # Reverse RTPS / bidirectional paths (DASHED, clean dual corridor)
    # ------------------------------------------------------------------
    # Endpoint <-> TAP reverse segments
    arrow((77.5, 48.0), (77.5, 44.7), color=ps.AMBER_DARK, lw=0.95, ls="--", scale=8.2)
    arrow((22.5, 44.7), (22.5, 48.0), color=ps.BLUE_DARK, lw=0.95, ls="--", scale=8.2)

    # Corridor 1 (lower, y=32.8): Sub TAP -> shared I/O Thread (reverse RTPS ingress)
    polyline_arrow(
        [(77.5, 41.3), (77.5, 32.8), (26.5, 32.8), (26.5, 28.6)],
        color=ps.AMBER_DARK, lw=0.95, ls="--", scale=8.2, z=4.0,
    )
    text(49.5, 32.8, "reverse RTPS ingress (shared poll & SPSC buffer)", size=6.65,
         color=ps.AMBER_DARK, style="italic", z=6,
         bbox=dict(facecolor=ps.TINT["grey_pale"], edgecolor="none", pad=1.2))

    # Clean localized halo break only at the single crossing (72.5, 32.8)
    ax.add_patch(Rectangle((71.6, 32.2), 1.8, 1.2, facecolor=ps.TINT["grey_pale"],
                           edgecolor="none", zorder=4.2))

    # Corridor 2 (upper, y=35.5): Simulation Thread -> Pub TAP (reverse direct TAP write)
    polyline_arrow(
        [(72.5, 29.4), (72.5, 35.5), (22.5, 35.5), (22.5, 41.3)],
        color=ps.BLUE_DARK, lw=0.95, ls="--", scale=8.2, z=4.5,
    )
    text(47.5, 35.5, "reverse egress (direct TAP write)", size=6.65,
         color=ps.BLUE_DARK, style="italic", z=6,
         bbox=dict(facecolor=ps.TINT["grey_pale"], edgecolor="none", pad=1.2))

    # ------------------------------------------------------------------
    # Compact bottom legend bar
    # ------------------------------------------------------------------
    leg_y = 1.6
    arrow((8.0, leg_y), (12.5, leg_y), color=ps.AMBER, lw=1.35, scale=8.5, shrinkA=0, shrinkB=0)
    text(13.3, leg_y, "Forward ingress (Pub → Buffer)", size=6.7, color=ps.INK, ha="left")
    arrow((38.5, leg_y), (43.0, leg_y), color=ps.BLUE, lw=1.35, scale=8.5, shrinkA=0, shrinkB=0)
    text(43.8, leg_y, "Forward sim & egress (→ Sub)", size=6.7, color=ps.INK, ha="left")
    arrow((68.0, leg_y), (72.5, leg_y), color=ps.DARK_GREY, lw=0.95, ls="--", scale=8.0, shrinkA=0, shrinkB=0)
    text(73.3, leg_y, "Reverse RTPS / bidirectional path", size=6.7, color=ps.INK, ha="left")

    ps.save(fig, output_dir, "runtime_arch", "en")
    plt.close(fig)


def main() -> None:
    args = parse_args()
    draw(args.output_dir)


if __name__ == "__main__":
    main()
