# RT-DoTS: Runtime Scheduling and Timing Analysis for Real-Time DDS–TSN Co-Simulation

Public code, configuration, and experimental evidence artifact for **RT-DoTS**, a real-time co-simulation framework connecting unmodified **eProsima FastDDS 3.3.0** applications to configurable **OMNeT++ 6.4.0 / INET 4.6.0** Time-Sensitive Networking (TSN) switch models.

## Contents

| Path | Description |
|---|---|
| `dds/` | FastDDS publisher/subscriber endpoints, QoS profiles, and Linux namespace/TAP setup |
| `tsn/` | OMNeT++ / INET TSN topologies, TAS/CBS/FRER schedules, and co-simulation configurations (`regenerate_makefile.sh` generates the local `Makefile`) |
| `patches/` | Runtime patches to INET 4.6.0 (`RealTimeScheduler` dedicated TAP I/O thread, lock-free SPSC receive buffer, pre-dispatch batch submission, and RTPS cross-layer observability) |
| `paper/evidence/` | Checked-in experimental summaries, calibration/freeze receipts, per-frame diagnostic traces, and cryptographically sealed fault-injection archives for Chapter 5 (§5.1–§5.3) |
| `paper/figures/` | All nine vector figures (`Figures 1–9`, `.pdf`/`.svg`/`.png`) |
| `tools/` | Deterministic figure generators (`plot_all_active.py`), simulator launcher, and latency analyzer |
| `experiments/` | Whole-core host isolation protocol (`FORMAL_CORE_LAYOUT.md`) and per-frame evidence verification scripts |
| `docs/REPRODUCE.md` | Step-by-step instructions to regenerate all nine figures, verify theorems and experimental archives, and run online co-simulation experiments |
| `SHA256SUMS` | Cryptographic SHA-256 manifest of every file in this release |

## Quick Verification & Figure Regeneration

Install Python plotting dependencies (`pip install -r requirements-paper.txt` or use `uv`):

```sh
shasum -a 256 -c SHA256SUMS
(cd paper/evidence/ring_boundary_20261206 && shasum -a 256 -c freeze.sha256)
(cd paper/evidence/section53_reserved_20261128 && shasum -a 256 -c SHA256SUMS)
uv run --with matplotlib --with numpy python3 tools/plot_all_active.py
```

Note on raw provenance receipts: Files under `paper/evidence/section53_reserved_20261128/` retain their unmodified measurement-host command and library SHA-256 receipts so that `paper/evidence/section53_reserved_20261128/SHA256SUMS` remains byte-for-byte verifiable.

## License

- Author-written DDS applications, analysis scripts, figure generators, and configuration files are released under the MIT License (`LICENSE`).
- Patches in `patches/` apply to the INET Framework 4.6.0 (`LGPL-3.0-or-later` / `GPL-2.0-or-later`) and follow upstream INET licensing terms.
