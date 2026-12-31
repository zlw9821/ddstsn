# INET patches

## inet-mapped-ingress-v2.patch — active mapped-ingress runtime

This patch changes the scheduler/TAP interface to fixed-origin read-completion
mapping with owned deferred-entry events, a separate pending-input cap, and a fresh
due-event selection after bounded input service. It is incremental against the four
baseline sources in `paper/evidence/mapped_ingress_v2_baseline_sources.tar.gz`.
The revised files are in `paper/evidence/mapped_ingress_v2_sources_r3.tar.gz`;
`paper/evidence/mapped_ingress_v2_implementation_r3.json` records both source identities
and the new library hash. Apply the patch to the recorded baseline, not an arbitrary
INET checkout. Seven r3 mechanism checks, six host runs, and the 20-run observer qualification
passed their declared rules. The fresh performance matrices and independent replays are indexed in
`paper/EVIDENCE_MANIFEST.md`; `paper/NEXT_SESSION_HANDOFF.md` records the execution history. Historical T1 completion costs
must not be relabeled as the new commit or model-entry measurements. The qualification
protocol and attempt ledger under `paper/evidence/` retain failures as well as passes.


Patches applied to the INET framework (which lives outside this repo, at
`../inet`). Re-apply after a fresh INET checkout.

## inet-t1-observability.patch

**What:** adds per-frame component measurements and the core-study controls to the I/O-decoupled scheduler. It records the time
from the drain batch's `poll()` return to ring publication, ring waiting time, `injectReadFrame()`
service time, their sum, and the frame's batch size/position. Frames drained after the same `poll()`
share this measurement reference, so the historical CSV heading `ready_to_enqueue_ns` must be
interpreted as `poll_return_to_enqueue_ns`, not as a per-frame kernel-ready timestamp. The callback
receives a separate timestamp sampled after `read()` completes. The 2026-11-01 source and binary
audit confirms that the TAP callback uses this timestamp for probe observation and submits the
frame at current model time; it does not schedule a model-entry event at the mapped read time.
This corrects the previous description of that argument as a scheduling timestamp. See
[`injection_time_semantics_audit_20261101.md`](../paper/evidence/injection_time_semantics_audit_20261101.md).
Setting
`INET_RTSCHED_T1_CSV=/path/file.csv` keeps samples
in a preallocated vector during the run and writes them only at clean shutdown, avoiding per-frame
file I/O in the simulation thread.

The same patch also provides the experiment-only switches
`INET_RTSCHED_DRAIN_WHILE_WAITING` and `INET_RTSCHED_DRAIN_BEFORE_DISPATCH`, a simulated-time
measurement window (`INET_RTSCHED_MEASURE_START_MS`/`STOP_MS`), ring high-water and inter-drain-gap
summaries, cross-mode simulator-lag summaries, and single-thread external-service-opportunity metrics.
These controls distinguish S0 stock, S1 inline polling, S2 full decoupling, and the two drain-point
ablations without maintaining separate scheduler binaries.

It also contains the default-off temporal-validity guards used by the boundary study:

- `INET_RTSCHED_MAX_INJECT_WAIT_US` rejects a backlog before injection when its oldest observed
  poll-return reference exceeds the configured wall-clock wait;
- `INET_RTSCHED_MAX_RING_DEPTH` rejects a backlog before injection when its depth exceeds the
  configured limit, and reports any physical ring overflow.

The checks run when the simulation thread regains control and reject batches exceeding the enabled
wait or depth limit. Buffer capacity must still accommodate arrivals during a non-preemptive
simulator handler. The checks do not test wall/model clock alignment. Both limits default to zero
(disabled), so applying the patch does not silently impose a paper-specific budget.

**Why:** the older statistic timestamped a frame only after `read()` returned and reported one
combined mean/max. It therefore did not observe the paper theorem's kernel-readiness start point and
could not reveal the service cost of frames earlier in the same drain batch. The new metric is
deliberately called *poll-return-to-injection-complete*: ordinary `poll/read` does not expose the
earlier instant at which an individual TAP frame first became readable in the kernel.

**Apply:** this is the complete scheduler diff on top of the I/O-decoupled runtime (INET commit
`955bf9b` on the sim host). The checked-in patch passed `git apply --check` in a clean detached
worktree at that commit. `inet-t1-timestamp-separation.patch` is retained only as the incremental
v2-to-v3 correction and must not be applied after the complete patch.

```bash
cd ../inet
git apply /path/to/ddstsn/patches/inet-t1-observability.patch
make MODE=release -j$(nproc)
```

Run the campaign with `tools/run_t1_campaign.sh` and summarize it with
`tools/analyze_t1_metrics.py`. The measurement/model implications are tracked in
`paper/T1_MODEL_REVISION.md`.

The complete patch, including both guards, has SHA-256
`81578a9ba5708eade34bf37712f233171ff02809aff6c3ce6932b700a5aadb6e`. It passed
`git apply --check`, application, `git diff --check`, and a complete release build in a clean
detached worktree at INET commit `955bf9b` on 2026-10-07. Build and directed guard outcomes are tracked separately in
`paper/evidence/temporal_guard_v1_protocol.md`.

## inet-runtime-ring-capacity.patch

**What:** turns the I/O ingress ring's physical capacity into a startup-only parameter,
`INET_RTSCHED_RING_CAPACITY`. The accepted range is 64--65536 frames and the value must be a power
of two, preserving the single-producer/single-consumer mask arithmetic. The default remains 4096.
The end-of-run `RTSCHED-CORE` line reports the effective capacity, and
`INET_RTSCHED_MAX_RING_DEPTH` is validated against that value.

**Why:** the capacity-scaling experiment must vary `B` without rebuilding a different simulator
binary for every condition. Keeping the value immutable while the I/O thread runs makes capacity an
explicit experimental factor without changing per-frame scheduling semantics.

**Apply:** apply after `inet-t1-observability.patch` (and before or after the TAP observability
patch), then rebuild INET. `tools/run_experiment.sh` exposes the setting as `RINGCAPACITY`.

```bash
cd ../inet
git apply /path/to/ddstsn/patches/inet-t1-observability.patch
git apply /path/to/ddstsn/patches/inet-runtime-ring-capacity.patch
make MODE=release -j$(nproc)
```

Qualification on 2026-10-08 checked: unset reports 4096; explicit 2048 reports 2048; both 8 s
ideal-clock smoke runs completed with zero ring drops and no throttle increment; 3000 is rejected at
initialization. These checks establish configuration and default compatibility only, not the C3
capacity-scaling result.

## inet-io-scheduling-policy.patch

**What:** adds startup-only `INET_RTSCHED_IO_SCHED=inherit|other` control for the dedicated I/O
thread. The default remains `inherit`. The scheduler now checks both affinity and policy system calls,
aborts initialization on failure, and reports the requested and observed state in `RTSCHED-IO`.

**Why:** the C1 resource-sensitivity experiment compares inherited `SCHED_FIFO` with explicit
`SCHED_OTHER`, and compares a separate physical core with the simulation core's SMT sibling. The
effective OS state must be measured rather than inferred from runner arguments.

**Apply:** apply after `inet-runtime-ring-capacity.patch`, then rebuild INET. The experiment runner
exposes the setting as `IOSCHED`.

```bash
cd ../inet
git apply /path/to/ddstsn/patches/inet-t1-observability.patch
git apply /path/to/ddstsn/patches/inet-runtime-ring-capacity.patch
git apply /path/to/ddstsn/patches/inet-io-scheduling-policy.patch
make MODE=release -j$(nproc)
```

Qualification on 2026-10-08 verified that inherited scheduling reports `fifo/80`, explicit `other`
reports `other/0`, both honor CPU 3 affinity and complete with zero ring drops and no throttle
increment, and an invalid policy is rejected during initialization. The patch SHA-256 is
`35746bb12ec4e063735254367849d3130da40818ab2e61a71c0a70adfcb51fda`.

## inet-guard-frame-classification.patch

**What:** reuses the TAP device's existing DDS UDP-port classifier, stores the topic index with each
ingress slot, and reports the oldest frame's topic index and destination port on a temporal-guard
violation.

**Why:** a global wait guard can identify that some frame exceeded a shared waiting-time
budget, but it cannot attribute a ControlCmd-derived budget violation unless the offending frame's
class is known. This patch is observability-only: thresholds, guard evaluation order, and injection
behavior are unchanged. Apply it after the scheduler and TAP observability patches, then rebuild
INET.

## inet-tap-observability.patch

**What:** adds thread-safe, whole-run counters at the TAP read, ingress-ring drop, model-injection,
simulated-egress, and TAP-write stages. DDS traffic is classified from raw Ethernet/IPv4/UDP headers
by destination ports 7501--7504. It also retains the timestamped port-7599 probe instrumentation used
by the acquisition experiments. No per-frame file I/O is added.

**Why:** receiver sequence gaps alone cannot distinguish publisher write failure, kernel/TAP loss,
finite-ring overflow, simulated-network loss, TAP write failure, and subscriber loss. The I/O-thread
hook observes a frame immediately after `read()` and marks it when the ring is already full; atomic
counters then let the clean-shutdown summary localize the first loss stage without touching OMNeT++
state from the I/O thread.

**Apply:** apply this after `inet-t1-observability.patch` at INET commit `955bf9b`:

```bash
cd ../inet
git apply /path/to/ddstsn/patches/inet-t1-observability.patch
git apply /path/to/ddstsn/patches/inet-tap-observability.patch
make MODE=release -j$(nproc)
```

The patch has SHA-256
`f197a9d6061b9c23e8bc891ea20138ec128f1b09c1a9caf1daa5899e63b5acfe`. The two-patch chain
passed `git apply --check`, and the resulting four scheduler/TAP sources were byte-identical to the
successfully built and smoke-tested simulation-host sources on 2026-10-07. The directed accounting
result is in `paper/evidence/stage_accounting_v1_protocol.md`.

## inet-passive-dds-read.patch

**What:** adds a default-off passive observer for the existing unfragmented ControlCmd RTPS DATA
flow. When `INET_TAP_DDS_CSV` is set, the TAP read path decodes the `send_timestamp_ns` and
`seq_num` already carried by `TsnPayload` and stores publisher-stamp-to-TAP-read samples in memory;
it emits the CSV only at clean shutdown. It injects no measurement packet and does not remove the
application frame from the model.

**Scope:** the parser accepts UDP destination port 7501, RTPS DATA without inline QoS, CDR big- or
little-endian payloads, and non-fragmented IPv4. It deliberately reports parse failures and must not
silently generalize to arbitrary DDS types or wire layouts. The timestamp is the publisher's
pre-`writer->write()` stamp, not a kernel-ready timestamp.

**Apply:** apply after `inet-tap-observability.patch`:

```bash
cd ../inet
git apply /path/to/ddstsn/patches/inet-passive-dds-read.patch
make MODE=release -j$(nproc)
```

SHA-256: `2135c93611ebe1639218c5009c2f87936b8a7fc140c0a653820542ab47382b4a`.
The incremental patch passed `git apply --check`; after application, both modified TAP source files
were byte-identical to the successfully built simulation-host files. The parser smoke run matched
11,906/11,906 `(seq,send_ns)` pairs, and the subsequent five-pair overhead qualification is recorded
in `paper/evidence/passive_dds_read_v1_protocol.md`.

## inet-realtimescheduler-tap-fairness.patch

**What:** guarantees the `RealTimeScheduler` polls the external TAP file
descriptors at a bounded minimum rate even when the internal discrete-event
stream keeps the scheduler "behind."

**Why:** `RealTimeScheduler::takeNextEvent()` only polls the TAP fds in the branch
where the next internal event is in the *future*. Under a dense internal event
stream (e.g. IEEE 802.1Qbv TAS gate transitions on every port + gPTP at `fs`
resolution ≈ 85 k ev/s), the next gate event is almost always already due, so the
scheduler takes the "behind" branch every iteration and **never services the
TAPs**. Real ingress frames then pile up in the kernel TAP buffer, adding seconds
of standing latency, ~23 % loss, and eventually a `Cannot read 'tapa': File
descriptor in bad state` crash. See `docs/TAIL_LATENCY_INVESTIGATION.md`.

**Effect (config `HIL_FRER_TAS_GPTP`, original 2 ms gate cycle, ~85 k ev/s):**
before — ControlCmd p50 ≈ 988 ms, ~23 % loss, crash at t≈48 s; after — p50 ≈ 1 ms,
p99 ≈ 9 ms, **0 loss, no crash**. No effect on configs that were already within
budget.

**How:** in the "behind" branch, if at least `tapPollIntervalNs` (default 100 µs;
override with env `INET_RTSCHED_TAP_POLL_US`) has elapsed since the last poll, do
a bounded non-blocking drain of the fds (`receiveWithTimeout(0)` up to
`tapMaxDrainPerPoll`=64 reads) so a kernel-side ingress backlog clears quickly
without starving internal events.

**Apply:**
```bash
cd ../inet
git apply /path/to/ddstsn/patches/inet-realtimescheduler-tap-fairness.patch
make MODE=release -j$(nproc)     # relinks src/libINET.so
```

## inet-debugcmp-release-noeval.patch

**What:** makes the release-build (`NDEBUG`) form of INET's `DEBUG_CMP` macro truly
non-evaluating — `{ (void)sizeof(o1); (void)sizeof(o2); }` instead of
`{ (void)(o1); (void)(o2); }`.

**Why:** the stock release macro still *evaluates* both operands and discards the
results. In the drift-compensated clock path (`OscillatorBasedClock`) several
`DEBUG_CMP` sites pass whole clock conversions as operands — e.g.
`computeClockTimeFromSimTime()` runs `DEBUG_CMP(simulationTime, <=, doComputeSimTimeFromClockTime(result, false))`,
so every forward conversion performs two *inverse* conversions purely to feed a
comparison the release build throws away. With gPTP on, each of ~40 k gate
transitions/simsec reads the clock, so this redundant 128-bit conversion work
dominates the clock cost. `sizeof` keeps the operand types checked (the macro stays
well-formed) but the expressions are unevaluated, so the conversions are never
called in release. The operand functions are `const` and side-effect-free, so the
change is **provably fidelity-neutral** — bit-identical `.vec/.sca`.

**Effect (config `HIL_FRER_TAS_GPTP`, I/O-decoupled runtime, 2 ms gate cycle, 0 bg,
i7-8750H):** before — `simsec/sec ≈ 0.47` (sub-real-time, fidelity gate FAIL);
after — `simsec/sec ≈ 1.00` (min 0.9987, **PASS**), ControlCmd p50 ≈ 824 µs. ~2×
sim-thread speedup, entirely in the clock-conversion path. This is what lets gPTP
run **real time at the full ~85 k-event config** on the reference host without
coarsening the gate schedule. No effect on ideal-clock configs (they read
`simTime()` directly and never enter the conversion path).

**Upstream:** a genuine INET release-build defect — the debug asserts were intended
to compile out under `NDEBUG`. Upstreamable as-is.

**Apply:**
```bash
cd ../inet
git apply /path/to/ddstsn/patches/inet-debugcmp-release-noeval.patch
make MODE=release -j$(nproc)     # FULL rebuild — DebugDefs.h invalidates the PCH
```

## inet-messagedispatcher-cache.patch

**What:** caches the resolved downstream `PassivePacketSinkRef` per out-gate in
`MessageDispatcher`, instead of constructing + resolving + destroying a throw-away one on every
`pushPacket` / `pushPacketStart` / `pushPacketEnd`.

**Why:** every INET queueing module resolves its downstream sink once in `initialize()` and keeps
it — *except* `MessageDispatcher`, whose out-gate is data-dependent (chosen per packet from the
packet's protocol/interface/socket tags), so it re-resolved the sink on every frame: a gate-walk
(`findConnectedModule`, a `dynamic_cast` per hop) + a `check_and_cast`, plus the `opp_component_ptr`
register/deregister (a cross-cast into a virtual base + a per-component `unordered_set` insert/erase).
A `TsnSwitch` has four MessageDispatchers and a relayed frame crosses several, so this dominated the
~43% packet-flow object-model self-time in the profile. The gate→sink wiring is static (NED
connections), so per-packet re-resolution is pure waste — the patch resolves each out-gate once and
caches the `PassivePacketSinkRef` (its weak pointer registers once for the run). `pushOrSendPacket*`
already takes the ref by reference, so the cached ref is passed with no copy.

**Effect (config `HIL_FRER_TAS`, I/O-decoupled runtime, i7-8750H):** real-time ceiling ~5 Mbps → ~8-10
Mbps background (~1.6×). Helps every packet-flow-heavy config; no effect on the gPTP-clock path.

**Fidelity:** semantics-preserving memoization — the cached sink is the identical (module, gate) the
per-packet resolution returns (static wiring), so the frame is delivered to the same place at the same
simtime. **Verified bit-identical:** a deterministic `PureSim_Linear7` run recorded with and without
the patch produced byte-identical `.sca` (scalars) and `.vec` (380 MB of vectors), modulo the
result-dir path. (A topology-change guard would be needed only if gates were rewired at runtime, which
never happens in this static fabric.)

**Apply:**
```bash
cd ../inet
git apply /path/to/ddstsn/patches/inet-messagedispatcher-cache.patch
make MODE=release -j$(nproc)     # relinks src/libINET.so
```
### `inet-gptp-ratio-diagnostic.patch`

Diagnostic-only guard for INET gPTP rate-ratio calculations. It turns a non-positive timestamp
difference into a controlled, state-rich abort before the release build can divide by zero. This
patch deliberately does not recover or allow a run to pass; it is used only to identify the actual
failure sequence before designing the semantic repair.

### `inet-gptp-ratio-recovery.patch`

Candidate semantic repair after bounded diagnostic retries. A non-positive timestamp difference is
counted and rejected before `ClockTimeScale::fromRatio()`; the current finite rate estimate and the
previous valid timestamp pair are retained, so a later valid sample spans from that pair and resumes
updates. Zero and negative differences, valid updates, and maximum consecutive invalid samples are
reported separately. The patch never clamps, takes an absolute value, or fabricates an epsilon.

### `inet-gptp-ratio-final-state-observability.patch`

Observability-only follow-up applied after the recovery patch. It adds the final consecutive-invalid
counter to the existing whole-run summary so a run that exercises rejection can distinguish later
recovery (`final=0`) from an invalid streak still active at shutdown. It does not change rate-ratio
state or packet handling.

### `inet-gptp-ratio-test-injection.patch`

Temporary test-only patch that forces the GM local-time difference to zero at sequence ID 320. It is
used for one deterministic reject-and-recover integration test, then reversed before rebuilding the
production binary. It must never be present in a paper performance run or a delivered runtime.
