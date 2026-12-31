# Reproduce the RT-DoTS paper

## 1. Rebuild the nine shared figures and manuscripts

The English and Chinese manuscripts share nine vector figures generated directly from checked-in evidence in `paper/evidence/`:

1. `runtime_arch.pdf` (Figure 1, §3): three-layer RT-DoTS architecture and bidirectional TAP/switch paths.
2. `input_response_timeline.pdf` (Figure 2, §4.2): two-batch input response timeline and single-frame FES handoff.
3. `runtime_load_setup.pdf` (Figure 3, §5.1): single-switch isolated-queue topology and Q0/Q7 TAS gate schedule.
4. `runtime_load_sweep.pdf` (Figure 4, §5.1): 65-run three-way runtime comparison (`INET 4.6.0`, `IO-Only`, `RT-DoTS`) and evenly paced controls.
5. `runtime_load_frame.pdf` (Figure 5, §5.1): dual-clock wall-clock latency breakdown and simulation-time switch gate outcome.
6. `ring_submission_frame.pdf` (Figure 6, §5.2): Theorem 4.3 receive-buffer capacity sizing, overflow controls, and Theorem 4.2 submission bound.
7. `vehicle_backbones.pdf` (Figure 7, §5.3.1): five-switch IEEE P802.1DG automotive zonal topology and TAS/CBS/INET P99 latency comparison.
8. `vehicle_frame_traces.pdf` (Figure 8, §5.3.1): SW-FR 100 Mb/s egress steering gate protection and dual-slope CBS credit recovery traces.
9. `frer_reliable_interaction.pdf` (Figure 9, §5.3.2): four-switch symmetric FRER ring and FastDDS `RELIABLE`/`BEST_EFFORT` single-frame loss interaction.

Run from the repository root with Python (`numpy` and `matplotlib` per `requirements-paper.txt` or via `uv`), XeLaTeX, and Biber:

```sh
uv run --with matplotlib --with numpy python3 tools/plot_all_active.py
```

To export and compile the standalone Elsevier `elsarticle` submission package (`pdflatex` + `bibtex`) in `paper/submission/jsa/`:

```sh
python3 tools/build_jsa_submission.py
```

## 2. Verify checked-in Chapter 5 evidence

### Section 5.1 — Runtime scheduling ablation and execution boundary (Figures 3–5)

`paper/evidence/sched_ablation_20261206/` contains the 65-run whole-core burst-sweep summary (`sched_summary.json`) across `0–9,600 msg/s` and evenly paced controls (`3,200` and `9,600 msg/s`), together with the five zero-loss dual-clock frame diagnostics (`diag_summary.json`). Regenerate Figures 3–5 and verify their inputs:

```sh
uv run --with matplotlib --with numpy python3 tools/plot_load_setup.py
uv run --with matplotlib --with numpy python3 tools/plot_runtime_load.py
```

### Section 5.2 — Receive-buffer capacity sizing and boundary validation (Figure 6 and Table 2)

`paper/evidence/ring_boundary_20261206/` contains the nine 64-frame calibration runs (`calibration.json`), pre-frozen Theorem 4.2/4.3 bounds and SHA-256 receipt (`freeze.json`, `freeze.sha256`), nine independent validation runs at $B^*=15/19/27$ (`validation.json`), and six reduced-capacity overflow counterexamples (`overflow.json`). Verify the pre-validation freeze checksum and Theorem 4.2/4.3 bound satisfaction:

```sh
(cd paper/evidence/ring_boundary_20261206 && shasum -a 256 -c freeze.sha256)
python3 - <<'PY'
import json, math
from pathlib import Path

evid = Path("paper/evidence/ring_boundary_20261206")
frz_doc = json.loads((evid / "freeze.json").read_text())
rho = frz_doc["rho_per_s"]
val = json.loads((evid / "validation.json").read_text())

for tier, cfg in frz_doc["tiers"].items():
    sigma = cfg["sigma"]
    tau_io = cfg["tau_ns"] * 1e-9
    h = cfg["H_ns"] * 1e-9
    g = cfg["G_ns"] * 1e-9
    c = cfg["C_ns"] * 1e-9
    b_star = math.ceil((sigma + 1 + rho * (h + g)) / (1.0 - rho * c))
    delta_ns = round((tau_io + h + g + b_star * c) * 1e9)
    assert b_star == cfg["B_star"], (tier, b_star, cfg["B_star"])
    assert delta_ns == cfg["delta_ns"], (tier, delta_ns, cfg["delta_ns"])
    runs = val[tier]
    assert len(runs) == 3
    assert all(r["ring_drops_all"] == 0 and r["tap_drops"] == 0 for r in runs)
    assert all(r["ctrl_submit_max_ns"] < cfg["delta_ns"] for r in runs)
    print(f"{tier}: B*={b_star} frames, Delta(B*)={delta_ns / 1000:.0f} us, 3/3 runs 0 drops, max submit={max(r['ctrl_submit_max_ns'] for r in runs) / 1000:.0f} us")
PY
```

### Section 5.3.1 — IEEE P802.1DG five-switch automotive zonal network (Figures 7–8 and Table 3)

`paper/evidence/zonal_config_20261206/` contains the 15 RT-DoTS whole-core runs across `C1_FIFO`, `C2_TAS_CBS6`, and `C3_TAS_CBS2` (`zonal_summary.json`), the five official-INET `C2_INET` control runs (`c2_inet_summary.json`), and the SW-FR 100 Mb/s egress gate and CBS credit traces (`zonal_traces.json`). Regenerate Figures 7–8:

```sh
uv run --with matplotlib --with numpy python3 tools/plot_vehicle_backbones.py
uv run --with matplotlib --with numpy python3 tools/plot_vehicle_frame_traces.py
```

### Section 5.3.2 — Four-switch FRER ring and FastDDS reliability interaction (Figure 9)

`paper/evidence/section53_reserved_20261128/` contains the 32 paired whole-core runs (8 seeds × 2 forwarding modes × `RELIABLE` / `BEST_EFFORT`, 32 single-frame faults and 32 fault-free references per configuration). Reconstruct the `RELIABLE` delivery tables from individual run bundles and verify the `BEST_EFFORT` fault records directly:

```sh
archive=paper/evidence/section53_reserved_20261128
work=$(mktemp -d)
python3 experiments/single_frame_confirmation/rebuild.py "$archive/reliable" "$work"
cmp "$work/paper_delivery.json" "$archive/reliable/paper_delivery.json"
cmp "$work/results.json" "$archive/reliable/results.json"
cmp "$work/episodes.csv" "$archive/reliable/episodes.csv"
python3 experiments/single_frame_best_effort/verify.py "$archive/best_effort"
rm -rf "$work"
```

## 3. Collecting fresh online co-simulation measurements

Fresh online measurements require a multi-core Linux host with OMNeT++ 6.4.0, INET 4.6.0 (`NetworkEmulationSupport` enabled plus `patches/`), FastDDS 3.3.0, Linux network namespaces, and TAP interfaces. Follow the exclusive physical-core layout, thermal-throttling verification, and IRQ isolation protocol in [experiments/backlog_repair/FORMAL_CORE_LAYOUT.md](../experiments/backlog_repair/FORMAL_CORE_LAYOUT.md).
