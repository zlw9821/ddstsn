#!/usr/bin/env bash
# Reproducible HIL experiment runner (builds the opp_run command directly).
# See docs/REPRODUCE.md for the recommended, portable configuration.
# Env:
#   LABEL   (req)   -> ~/exp_$LABEL (output dir)
#   CONFIG          omnetpp.ini config (default HIL_Baseline)
#   RT      0|1     sim pinned SCHED_FIFO 80 on core $SIMCPU (default 1)
#   SIMCPU          physical core for the sim thread (default 2)
#   IOTHREAD 0|1    I/O-decoupled runtime (recommended 1)
#   IOCPU           physical core for the I/O thread (keep separate from SIMCPU)
#   IOSCHED          inherit|other; I/O thread policy (default runtime: inherit)
#   RECORD  0|1     OMNeT++ result recording (default 1). 0 = latency-measurement pass.
#   GOV     performance|powersave|"" (default: performance; verified fail-fast)
#   TURBO   0|1|keep (default keep); formal runs use the thermally calibrated setting
#   MAX_PERF_PCT  Intel P-state maximum performance percentage, or keep (default)
#   COOL_BELOW_MC  wait for the maximum thermal-zone temperature to fall below this mC
#   DUR             endpoint run seconds (default 44)
#   SIMLIMIT        optional OMNeT++ simulation-time-limit (for example 60s)
#   WAIT_SIM 0|1    wait for a clean simulator exit; requires SIMLIMIT (default 0)
#   STATUSFREQ      Cmdenv progress sampling period (default 1s)
#   DRAINUS         p_drain ring-drain interval, us (scheduler default 100; leave unset to match the paper)
#   SPINUS          busy-spin window before an event, us (scheduler default 200)
#   BUSYPOLL 0|1    spin-drain the ring, no idle nanosleep (default 0; only on a fully core-isolated host)
#   DRAINWAIT 0|1   drain the I/O ring while waiting for the next event (default runtime: 1)
#   DRAINPREDISPATCH 0|1  drain before dispatch while the simulator is behind (default runtime: 1)
#   MAXINJECTWAITUS maximum permitted oldest-frame injection wait; 0 disables guard
#   MAXRINGDEPTH    maximum permitted queued frame count; 0 disables guard
#   RINGCAPACITY    physical ingress-ring capacity; power of two in [64,65536]
#   MEASURESTARTMS/MEASURESTOPMS  steady-state scheduler measurement window in simulated ms
#   INGRESSCSV      optional mapped model-entry trace; all read dispositions, written at shutdown
#   PENDINGINGRESSCAP  global deferred-ingress frame limit (runtime default 16384)
#   STOPAFTERFUTUREINGRESS  qualification-only deterministic stop after first future entry commit
#   T1CSV           path for per-frame T1 component metrics; written at clean simulator shutdown
#   TAPPROBECSV     path for source-to-TAP-read probe samples
#   DDSREADCSV      path for passive ControlCmd publisher-stamp-to-TAP-read samples
#   PROBERATE       timestamped UDP probe rate in Hz (0 disables; default 0)
#   PROBEDUR        probe duration in seconds (default DUR)
#   PROBEDELAY      delay before starting the probe, in seconds (default 0)
#   PUBMEASUREDELAYMS/PUBMEASUREDURMS  publisher-ledger window; defaults to probe window
#   HOSTTELEMETRY 0|1  sample temperature, frequency, and throttle counters at 1 Hz (default 1)
#   ASYNCVEC_BLOCK 0|1  async result recording (outputvectormanager-class=...::AsyncOutputVectorManager):
#                       overflow policy, 1=block/no-loss (default), 0=drop. ASYNCVEC_RING = ring size in samples
#   DDSREL  0|1     FastDDS RELIABLE (1) or BEST_EFFORT (0, default) on the endpoints
#   DDSHB           reliable-writer heartbeat period, ms (0/unset = FastDDS default ~3 s)
#   BG              iperf3 UDP background rate, e.g. 5M (default 0M = off)
#   SUBCPU/PUBCPU   taskset core for dds_sub/dds_pub (empty = no pin)
#   SUBPRIO/PUBPRIO chrt -f N for endpoints (0 = normal)
#   EXTRAARGS       extra opp_run args, or a second .ini path
set -u
taskset -pc 0 "$$" >/dev/null || exit 63
: "${RT:=1}"; : "${RECORD:=1}"; : "${SUBCPU:=}"; : "${PUBCPU:=}"; : "${SUBPRIO:=0}"; : "${PUBPRIO:=0}"; : "${GOV:=performance}"; : "${TURBO:=keep}"; : "${MAX_PERF_PCT:=keep}"; : "${COOL_BELOW_MC:=0}"; : "${DUR:=44}"; : "${SIMLIMIT:=}"; : "${WAIT_SIM:=0}"; : "${STATUSFREQ:=1s}"; : "${PROBERATE:=0}"; : "${PROBEDUR:=$DUR}"; : "${PROBEDELAY:=0}"; : "${RESULTDIR:=}"; : "${EXTRAARGS:=}"; : "${CONFIG:=HIL_Baseline}"; : "${SIMCPU:=2}"; : "${HOSTTELEMETRY:=1}"
: "${PUBMEASUREDELAYMS:=$((PROBEDELAY * 1000))}"; : "${PUBMEASUREDURMS:=$((PROBEDUR * 1000))}"
ROOT=$HOME/dds_over_tsn/ddstsn; DDS=/home/burong/rtdots_section53_reserved_20261128/best_effort/endpoint; INET=/home/burong/rtdots_backlog_repair_new/burst_fix_build/inet
SIM_DIR=$ROOT/tsn/simulation/dds_tsn_hybrid; TSN=$ROOT/tsn/tsn; OUT=/home/burong/rtdots_section53_reserved_20261128/best_effort/$LABEL
NED="/home/burong/dds_over_tsn/ddstsn/experiments/backlog_repair:/home/burong/dds_over_tsn/ddstsn/experiments/upstream_inet_v1:/home/burong/rtdots_best_effort_confirmation_20261126/fixture_ned:$INET/examples:$INET/showcases:$INET/src:$INET/tests/validation:$INET/tests/networks:$INET/tutorials"
mkdir -p "$OUT"

max_temp_mc() {
  awk 'BEGIN{m=0} {if ($1+0>m) m=$1+0} END{print m}' /sys/class/thermal/thermal_zone*/temp 2>/dev/null
}
package_throttle_file=/sys/devices/system/cpu/cpu$SIMCPU/thermal_throttle/package_throttle_count
sim_throttle_file=/sys/devices/system/cpu/cpu$SIMCPU/thermal_throttle/core_throttle_count
io_throttle_file=/sys/devices/system/cpu/cpu${IOCPU:-$SIMCPU}/thermal_throttle/core_throttle_count
thermal_counts() {
  local sampled_temp=${1:-$(max_temp_mc)}
  printf 'temp_mC=%s package_throttle=%s sim_core_throttle=%s io_core_throttle=%s' \
    "$sampled_temp" "$(cat "$package_throttle_file" 2>/dev/null || echo NA)" \
    "$(cat "$sim_throttle_file" 2>/dev/null || echo NA)" "$(cat "$io_throttle_file" 2>/dev/null || echo NA)"
}

telemetry_pid=""
stop_host_telemetry() {
  if [ -n "$telemetry_pid" ]; then
    kill "$telemetry_pid" 2>/dev/null || true
    wait "$telemetry_pid" 2>/dev/null || true
    telemetry_pid=""
  fi
}
trap stop_host_telemetry EXIT

start_host_telemetry() {
  [ "$HOSTTELEMETRY" = "1" ] || return 0
  local telemetry_file="$OUT/host_telemetry.csv"
  printf '%s\n' 'elapsed_s,wall_ns,max_temp_mc,package_temp_mc,sim_freq_khz,io_freq_khz,package_throttle,sim_core_throttle,io_core_throttle' > "$telemetry_file"
  (
    telemetry_start_s=$SECONDS
    while :; do
      package_temp=NA
      for zone in /sys/class/thermal/thermal_zone*; do
        if [ "$(cat "$zone/type" 2>/dev/null)" = x86_pkg_temp ]; then
          package_temp=$(cat "$zone/temp" 2>/dev/null || echo NA)
          break
        fi
      done
      printf '%s,%s,%s,%s,%s,%s,%s,%s,%s\n' \
        "$((SECONDS - telemetry_start_s))" "$(date +%s%N)" "$(max_temp_mc)" "$package_temp" \
        "$(cat /sys/devices/system/cpu/cpu$SIMCPU/cpufreq/scaling_cur_freq 2>/dev/null || echo NA)" \
        "$(cat /sys/devices/system/cpu/cpu${IOCPU:-$SIMCPU}/cpufreq/scaling_cur_freq 2>/dev/null || echo NA)" \
        "$(cat "$package_throttle_file" 2>/dev/null || echo NA)" \
        "$(cat "$sim_throttle_file" 2>/dev/null || echo NA)" \
        "$(cat "$io_throttle_file" 2>/dev/null || echo NA)" >> "$telemetry_file"
      sleep 1
    done
  ) &
  telemetry_pid=$!
}

if [ "$TURBO" != keep ] && [ -w /sys/devices/system/cpu/intel_pstate/no_turbo -o -e /sys/devices/system/cpu/intel_pstate/no_turbo ]; then
  case "$TURBO" in
    0) echo 1 | sudo tee /sys/devices/system/cpu/intel_pstate/no_turbo >/dev/null ;;
    1) echo 0 | sudo tee /sys/devices/system/cpu/intel_pstate/no_turbo >/dev/null ;;
    *) echo "ERROR: TURBO must be 0, 1, or keep" >&2; exit 2 ;;
  esac
  expected_no_turbo=$((1 - TURBO))
  actual_no_turbo=$(cat /sys/devices/system/cpu/intel_pstate/no_turbo)
  if [ "$actual_no_turbo" -ne "$expected_no_turbo" ]; then
    echo "ERROR: failed to set requested turbo state TURBO=$TURBO" >&2
    exit 2
  fi
fi

if [ "$MAX_PERF_PCT" != keep ]; then
  case "$MAX_PERF_PCT" in
    ''|*[!0-9]*) echo "ERROR: MAX_PERF_PCT must be an integer or keep" >&2; exit 2 ;;
  esac
  if [ "$MAX_PERF_PCT" -lt 1 ] || [ "$MAX_PERF_PCT" -gt 100 ]; then
    echo "ERROR: MAX_PERF_PCT must be in [1,100]" >&2
    exit 2
  fi
  echo "$MAX_PERF_PCT" | sudo tee /sys/devices/system/cpu/intel_pstate/max_perf_pct >/dev/null
  actual_perf_pct=$(cat /sys/devices/system/cpu/intel_pstate/max_perf_pct)
  if [ "$actual_perf_pct" -ne "$MAX_PERF_PCT" ]; then
    echo "ERROR: failed to set MAX_PERF_PCT=$MAX_PERF_PCT" >&2
    exit 2
  fi
fi

if [ -n "$GOV" ]; then
  for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo "$GOV" | sudo tee "$g" >/dev/null; done
  bad_governors=$(grep -L "^${GOV}$" /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor || true)
  if [ -n "$bad_governors" ]; then
    echo "ERROR: failed to set every CPU to governor '$GOV': $bad_governors" >&2
    exit 2
  fi
fi

# Apply the requested CPU policy before the final cooldown. The temperature
# sample that satisfies the gate is reused verbatim as THERMAL_START, avoiding
# a second sysfs read that can cross the threshold by one sensor quantum.
cool_sample_mc=$(max_temp_mc)
if [ "$COOL_BELOW_MC" -gt 0 ]; then
  cool_deadline=$((SECONDS + 1200))
  while [ "$cool_sample_mc" -gt "$COOL_BELOW_MC" ]; do
    if [ "$SECONDS" -ge "$cool_deadline" ]; then
      echo "ERROR: host did not cool below ${COOL_BELOW_MC}mC within 1200 s" >&2
      exit 2
    fi
    sleep 2
    cool_sample_mc=$(max_temp_mc)
  done
fi
echo "governor: $(cat /sys/devices/system/cpu/cpu$SIMCPU/cpufreq/scaling_governor) @ $(cat /sys/devices/system/cpu/cpu$SIMCPU/cpufreq/scaling_cur_freq)kHz turbo=$TURBO max_perf_pct=$MAX_PERF_PCT RT=$RT RECORD=$RECORD simcpu=$SIMCPU sub=[$SUBCPU/p$SUBPRIO] pub=[$PUBCPU/p$PUBPRIO]"
thermal_start="THERMAL_START $(thermal_counts "$cool_sample_mc")"
echo "$thermal_start" | tee "$OUT/host_state.txt"
package_throttle_start=$(cat "$package_throttle_file" 2>/dev/null || echo NA)
sim_throttle_start=$(cat "$sim_throttle_file" 2>/dev/null || echo NA)
io_throttle_start=$(cat "$io_throttle_file" 2>/dev/null || echo NA)

echo "=== reset network ==="
sudo bash "$DDS/setup.sh" > "$OUT/setup.log" 2>&1 || { echo SETUP_FAIL; exit 1; }

sudo -n /usr/bin/python3 /home/burong/dds_over_tsn/ddstsn/experiments/backlog_repair/formal_cpu_layout.py start "$OUT" || exit 71
release_layout() {
  code=$?
  trap - EXIT
  stop_host_telemetry
  sudo -n /usr/bin/python3 /home/burong/dds_over_tsn/ddstsn/experiments/backlog_repair/formal_cpu_layout.py end "$OUT" || exit 72
  exit "$code"
}
trap release_layout EXIT
# ---- build sim command ----
RTPRE=""
if [ "$RT" = "1" ]; then sudo sysctl -w kernel.sched_rt_runtime_us=-1 >/dev/null 2>&1; RTPRE="taskset -c $SIMCPU chrt -f 80"; fi   # sim thread SCHED_FIFO 80 on core $SIMCPU (keep IOCPU on a different core)
RECARGS=""
if [ "$RECORD" = "0" ]; then RECARGS="--**.vector-recording=false --**.scalar-recording=false --**.statistic-recording=false"; fi
LIMITARG=""
if [ -n "$SIMLIMIT" ]; then LIMITARG="--sim-time-limit=$SIMLIMIT"; fi
if [ "$WAIT_SIM" = "1" ] && [ -z "$SIMLIMIT" ]; then
  echo "ERROR: WAIT_SIM=1 requires a finite SIMLIMIT" >&2
  exit 2
fi
RDIR=""
if [ -n "$RESULTDIR" ]; then sudo mkdir -p "$RESULTDIR"; sudo chmod 777 "$RESULTDIR"; RDIR="--result-dir=$RESULTDIR"; fi
EXC="inet.linklayer.configurator.gatescheduling.z3;inet.showcases.visualizer.osg;inet.transportlayer.tcp_lwip;inet.visualizer.osg"

echo "=== start sim ==="
tmux kill-session -t '=fresh_repair_sim' 2>/dev/null
SIMENV=""
if [ -n "${TAPPOLL:-}" ] || [ -n "${TAPMAXLAG:-}" ] || [ -n "${IOTHREAD:-}" ] || [ -n "${DRAINUS:-}" ] || [ -n "${IOCPU:-}" ] || [ -n "${IOSCHED:-}" ] || [ -n "${SPINUS:-}" ] || [ -n "${BUSYPOLL:-}" ] || [ -n "${DRAINWAIT:-}" ] || [ -n "${DRAINPREDISPATCH:-}" ] || [ -n "${RINGCAPACITY:-}" ] || [ -n "${MAXINJECTWAITUS:-}" ] || [ -n "${MAXRINGDEPTH:-}" ] || [ -n "${MEASURESTARTMS:-}" ] || [ -n "${MEASURESTOPMS:-}" ] || [ -n "${T1CSV:-}" ] || [ -n "${TAPPROBECSV:-}" ] || [ -n "${DDSREADCSV:-}" ]; then
  SIMENV="env"
  [ -n "${TAPPOLL:-}" ] && SIMENV="$SIMENV INET_RTSCHED_TAP_POLL_US=$TAPPOLL"
  [ -n "${TAPMAXLAG:-}" ] && SIMENV="$SIMENV INET_RTSCHED_TAP_MAXLAG_US=$TAPMAXLAG"
  [ -n "${IOTHREAD:-}" ] && SIMENV="$SIMENV INET_RTSCHED_IO_THREAD=$IOTHREAD"
  [ -n "${DRAINUS:-}" ] && SIMENV="$SIMENV INET_RTSCHED_DRAIN_US=$DRAINUS"
  [ -n "${IOCPU:-}" ] && SIMENV="$SIMENV INET_RTSCHED_IO_CPU=$IOCPU"
  [ -n "${IOSCHED:-}" ] && SIMENV="$SIMENV INET_RTSCHED_IO_SCHED=$IOSCHED"
  [ -n "${SPINUS:-}" ] && SIMENV="$SIMENV INET_RTSCHED_SPIN_US=$SPINUS"
  [ -n "${BUSYPOLL:-}" ] && SIMENV="$SIMENV INET_RTSCHED_BUSYPOLL=$BUSYPOLL"
  [ -n "${DRAINWAIT:-}" ] && SIMENV="$SIMENV INET_RTSCHED_DRAIN_WHILE_WAITING=$DRAINWAIT"
  [ -n "${DRAINPREDISPATCH:-}" ] && SIMENV="$SIMENV INET_RTSCHED_DRAIN_BEFORE_DISPATCH=$DRAINPREDISPATCH"
  [ -n "${RINGCAPACITY:-}" ] && SIMENV="$SIMENV INET_RTSCHED_RING_CAPACITY=$RINGCAPACITY"
  [ -n "${MAXINJECTWAITUS:-}" ] && SIMENV="$SIMENV INET_RTSCHED_MAX_INJECT_WAIT_US=$MAXINJECTWAITUS"
  [ -n "${MAXRINGDEPTH:-}" ] && SIMENV="$SIMENV INET_RTSCHED_MAX_RING_DEPTH=$MAXRINGDEPTH"
  [ -n "${MEASURESTARTMS:-}" ] && SIMENV="$SIMENV INET_RTSCHED_MEASURE_START_MS=$MEASURESTARTMS"
  [ -n "${MEASURESTOPMS:-}" ] && SIMENV="$SIMENV INET_RTSCHED_MEASURE_STOP_MS=$MEASURESTOPMS"
  [ -n "${T1CSV:-}" ] && SIMENV="$SIMENV INET_RTSCHED_T1_CSV=$T1CSV"
  [ -n "${TAPPROBECSV:-}" ] && SIMENV="$SIMENV INET_TAP_PROBE_CSV=$TAPPROBECSV"
  [ -n "${DDSREADCSV:-}" ] && SIMENV="$SIMENV INET_TAP_DDS_CSV=$DDSREADCSV"
fi
[ -n "${INGRESSCSV:-}" ] && SIMENV="${SIMENV:-env} INET_RTSCHED_INGRESS_CSV=$INGRESSCSV"
[ -n "${PENDINGINGRESSCAP:-}" ] && SIMENV="${SIMENV:-env} INET_RTSCHED_PENDING_INGRESS_CAP=$PENDINGINGRESSCAP"
[ -n "${STOPAFTERFUTUREINGRESS:-}" ] && SIMENV="${SIMENV:-env} INET_RTSCHED_STOP_AFTER_FUTURE_INGRESS=$STOPAFTERFUTUREINGRESS"
[ -n "${ASYNCVEC_BLOCK:-}" ] && SIMENV="${SIMENV:-env} OPP_ASYNCVEC_BLOCK=$ASYNCVEC_BLOCK"
[ -n "${ASYNCVEC_RING:-}" ] && SIMENV="${SIMENV:-env} OPP_ASYNCVEC_RING=$ASYNCVEC_RING"
tmux new -d -s fresh_repair_sim "cd $SIM_DIR && sudo $SIMENV LD_LIBRARY_PATH=/home/burong/rtdots_backlog_repair_new/burst_fix_build/inet/src /usr/bin/python3 /home/burong/dds_over_tsn/ddstsn/experiments/backlog_repair/formal_cpu_layout.py enter $OUT sim $RTPRE $TSN -m -u Cmdenv -c $CONFIG -n '$NED' -x '$EXC' --image-path=$INET/images -l $INET/src/INET --cmdenv-status-frequency=$STATUSFREQ $RECARGS $LIMITARG $RDIR $EXTRAARGS /home/burong/dds_over_tsn/ddstsn/experiments/single_frame_pilot/pilot.ini > $OUT/sim.log 2>&1; echo SIM_EXIT=\$? >> $OUT/sim.log"
for i in $(seq 1 30); do ip -br link show tapa 2>/dev/null | grep -q LOWER_UP && break; sleep 0.5; done
echo "tapa: $(ip -br link show tapa)"

# ---- endpoints ----
subpre=""; [ -n "$SUBCPU" ] && subpre="taskset -c $SUBCPU"; [ "$SUBPRIO" -gt 0 ] && subpre="$subpre chrt -f $SUBPRIO"
pubpre=""; [ -n "$PUBCPU" ] && pubpre="taskset -c $PUBCPU"; [ "$PUBPRIO" -gt 0 ] && pubpre="$pubpre chrt -f $PUBPRIO"
rm -f "$DDS/latency_log.csv"
tmux kill-session -t '=fresh_repair_sub' 2>/dev/null; tmux kill-session -t '=fresh_repair_pub' 2>/dev/null
tmux new -d -s fresh_repair_sub "cd $DDS && FASTDDS_DEFAULT_PROFILES_FILE=$DDS/sub.xml sudo /usr/bin/python3 /home/burong/dds_over_tsn/ddstsn/experiments/backlog_repair/formal_cpu_layout.py enter $OUT sub ip netns exec ns_sub env DDS_RELIABLE=${DDSREL:-0} DDS_RELIABLE_TOPICS=${DDSTOPICS:-} DDS_LIFESPAN_MS=${DDSLIFE:-} $subpre ./dds_sub > $OUT/sub.log 2>&1; echo SUB_EXIT=\$? >> $OUT/sub.log"
sleep 3
# ---- background traffic (iperf3 UDP ns_pub -> ns_sub) ----
if [ "${BG:-0M}" != "0M" ]; then
  tmux kill-session -t '=fresh_repair_bgsrv' 2>/dev/null; tmux kill-session -t '=fresh_repair_bgcli' 2>/dev/null
  tmux new -d -s fresh_repair_bgsrv "sudo ip netns exec ns_sub iperf3 -s -p 5201 > $OUT/bgsrv.log 2>&1"
  sleep 1
  tmux new -d -s fresh_repair_bgcli "sudo ip netns exec ns_pub iperf3 -c 192.168.2.21 -p 5201 -u -b $BG -l 1400 -t 0 > $OUT/bgcli.log 2>&1"
  echo "bg traffic: UDP $BG"
fi
phase_base=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["base_ns"])' "$OUT/origin.json") || exit 8
DDSPUBENV="$DDSPUBENV DDS_PHASE_BASE_NS=$phase_base"
tmux new -d -s fresh_repair_pub "cd $DDS && FASTDDS_DEFAULT_PROFILES_FILE=$DDS/pub.xml sudo /usr/bin/python3 /home/burong/dds_over_tsn/ddstsn/experiments/backlog_repair/formal_cpu_layout.py enter $OUT pub ip netns exec ns_pub env ${DDSPUBENV:-} DDS_RELIABLE=${DDSREL:-0} DDS_HEARTBEAT_MS=${DDSHB:-0} DDS_RELIABLE_TOPICS=${DDSTOPICS:-} DDS_LIFESPAN_MS=${DDSLIFE:-} DDS_PUB_SEND_CSV=$OUT/publisher_send.csv DDS_RUN_DURATION_S=$DUR DDS_MEASURE_DELAY_MS=$PUBMEASUREDELAYMS DDS_MEASURE_DURATION_MS=$PUBMEASUREDURMS $pubpre ./dds_pub > $OUT/pub.log 2>&1; echo PUB_EXIT=\$? >> $OUT/pub.log"
if [ "$PROBERATE" -gt 0 ]; then
  if [ ! -x "$ROOT/tools/tap_probe_sender" ]; then
    echo "ERROR: $ROOT/tools/tap_probe_sender is missing; compile tools/tap_probe_sender.cpp" >&2
    exit 2
  fi
  tmux kill-session -t '=fresh_repair_probe' 2>/dev/null
  tmux new -d -s fresh_repair_probe "sleep $PROBEDELAY; sudo ip netns exec ns_pub taskset -c 0 $ROOT/tools/tap_probe_sender $PROBERATE $PROBEDUR > $OUT/probe.log 2>&1"
fi
awk '/^Cpus_allowed_list:/ {print $2}' /proc/$$/status > "$OUT/helper_mask"
start_host_telemetry

sched_sum() { local p=$1 f=0 a b c; for t in /proc/$p/task/*/schedstat; do read a b c < "$t" 2>/dev/null && f=$((f+b)); done; echo $f; }
cpu_snapshot() {
  local pid=$1
  local phase=$2
  local file="$OUT/cpu_${phase}.csv"
  local wall_ns ticks
  wall_ns=$(date +%s%N)
  ticks=$(getconf CLK_TCK)
  printf '%s\n' 'wall_ns,clk_tck,tid,comm,user_ticks,system_ticks,processor' > "$file"
  if [ -n "$pid" ] && [ -d "/proc/$pid/task" ]; then
    for stat in /proc/$pid/task/*/stat; do
      awk -v wall="$wall_ns" -v hz="$ticks" \
        '{print wall "," hz "," $1 "," $2 "," $14 "," $15 "," $39}' "$stat" >> "$file"
    done
  fi
}
sleep 6
SUBPID=$(pgrep -n dds_sub)
PUBPID=$(pgrep -n dds_pub)
d1=$(sched_sum "$SUBPID")
SIMPID=$(pgrep -n -x tsn || true)
sudo -n /usr/bin/python3 /home/burong/dds_over_tsn/ddstsn/experiments/backlog_repair/formal_cpu_layout.py snapshot "$OUT" burst-fix || exit 73
# Keep the CPU window independent of metadata collection time.
CPU_WINDOW_START_MONO_NS=$(python3 -c 'import time; print(time.monotonic_ns())')
cpu_snapshot "$SIMPID" start
if [ -n "$SIMPID" ]; then
  sudo awk '$6 ~ /libINET/ {print $6}' "/proc/$SIMPID/maps" | sort -u > "$OUT/loaded_libraries.txt"
fi
{
  printf '%s\n' 'role,pid,tid,comm,processor,class,rtprio,allowed'
  for role_pid in "subscriber:$SUBPID" "publisher:$PUBPID"; do
    role=${role_pid%%:*}
    pid=${role_pid##*:}
    ps -L -p "$pid" --no-headers -o tid=,comm=,psr=,cls=,rtprio= | \
      while read -r tid comm processor sched_class rtprio; do
        allowed=$(awk '/Cpus_allowed_list/{print $2}' "/proc/$pid/task/$tid/status")
        printf '%s,%s,%s,%s,%s,%s,%s,%s\n' \
          "$role" "$pid" "$tid" "$comm" "$processor" "$sched_class" "$rtprio" "$allowed"
      done
  done
} > "$OUT/endpoint_thread_state.csv"
if [ -n "$SIMPID" ]; then
  echo "sim thread placement (PID $SIMPID):"
  ps -L -p "$SIMPID" -o pid,tid,psr,cls,rtprio,pri,comm
  for task in /proc/$SIMPID/task/*; do
    tid=${task##*/}
    allowed=$(awk '/Cpus_allowed_list/{print $2}' "$task/status")
    printf '  tid=%s allowed=%s\n' "$tid" "$allowed"
  done
fi
python3 - "$CPU_WINDOW_START_MONO_NS" "$((DUR-6))" <<'PYWAIT'
import sys, time
deadline = int(sys.argv[1]) + int(sys.argv[2]) * 1_000_000_000
remaining = deadline - time.monotonic_ns()
if remaining > 0:
    time.sleep(remaining / 1_000_000_000)
PYWAIT
cpu_snapshot "$SIMPID" end
python3 - "$CPU_WINDOW_START_MONO_NS" "$((DUR-6))" "$OUT/cpu_window.json" <<'PYAUDIT'
import json, sys, time
anchor = int(sys.argv[1])
deadline = anchor + int(sys.argv[2]) * 1_000_000_000
completed = time.monotonic_ns()
with open(sys.argv[3], "w") as out:
    json.dump(dict(anchor_mono_ns=anchor, requested_seconds=int(sys.argv[2]),
                   deadline_mono_ns=deadline, end_snapshot_completed_mono_ns=completed,
                   completion_after_deadline_ns=completed-deadline), out, indent=2)
    out.write("\n")
PYAUDIT
d2=$(sched_sum "$SUBPID")
echo "dds_sub run_delay over $((DUR-6))s: $(( (d2-d1)/1000000 )) ms  [pid $SUBPID]"

# Signal the endpoint processes directly. Sending C-c through tmux is racy when
# several named sessions exist and may terminate the shell without delivering
# SIGINT to the netns child, which loses the in-memory publisher ledger.
sudo kill -INT "$PUBPID" 2>/dev/null || true
sudo kill -INT "$SUBPID" 2>/dev/null || true
for _ in $(seq 1 100); do
  pub_alive=0; sub_alive=0
  sudo kill -0 "$PUBPID" 2>/dev/null && pub_alive=1
  sudo kill -0 "$SUBPID" 2>/dev/null && sub_alive=1
  [ "$pub_alive" = 0 ] && [ "$sub_alive" = 0 ] && break
  sleep 0.1
done
tmux kill-session -t '=fresh_repair_pub' 2>/dev/null; tmux kill-session -t '=fresh_repair_sub' 2>/dev/null
tmux kill-session -t '=fresh_repair_probe' 2>/dev/null
tmux kill-session -t '=fresh_repair_bgcli' 2>/dev/null; tmux kill-session -t '=fresh_repair_bgsrv' 2>/dev/null; sleep 1
if [ "$WAIT_SIM" = "1" ]; then
  for _ in $(seq 1 120); do
    tmux has-session -t '=fresh_repair_sim' 2>/dev/null || break
    sleep 1
  done
  if tmux has-session -t '=fresh_repair_sim' 2>/dev/null; then
    echo "ERROR: simulator did not exit within 120 s after endpoint stop" >&2
    exit 3
  fi
fi
stop_host_telemetry
cp "$DDS/latency_log.csv" "$OUT/latency_log.csv" 2>/dev/null
echo "csv lines: $(wc -l < "$OUT/latency_log.csv" 2>/dev/null) -> $OUT/latency_log.csv"
if [ -s "$OUT/publisher_send.csv" ]; then
  echo "publisher ledger rows: $(( $(wc -l < "$OUT/publisher_send.csv") - 1 )) -> $OUT/publisher_send.csv"
else
  echo "ERROR: publisher send ledger missing or empty" >&2
  exit 5
fi
grep -E "time limit reached|Error" "$OUT/sim.log" | tail -2
# Diagnostic fidelity gate. Select Cmdenv speed samples whose simulation time
# lies in the configured steady-state measurement window and require a median
# rate of at least 0.99. Formal campaigns additionally test lag growth and input
# completeness across repeated runs.
speed_stats=$(python3 - "$OUT/sim.log" "${MEASURESTARTMS:-0}" "${MEASURESTOPMS:-9223372036854}" <<'PY'
import re, statistics, sys

text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
start_s = int(sys.argv[2]) / 1000
stop_s = int(sys.argv[3]) / 1000
pairs = re.findall(
    r"Event #[^\n]*?t=([0-9.]+)[^\n]*\n\s*Speed:\s+ev/sec=[0-9.]+\s+simsec/sec=([0-9.]+)",
    text,
)
speeds = [float(speed) for simtime, speed in pairs if start_s <= float(simtime) < stop_s and float(speed) > 0]
if speeds:
    print(f"{len(speeds)} {min(speeds):.6f} {statistics.median(speeds):.6f}")
else:
    print("0 NA NA")
PY
)
read -r speed_count minss medss <<<"$speed_stats"
gate=$(awk -v n="${speed_count:-0}" -v s="${medss:-0}" 'BEGIN{print (n >= 3 && s != "NA" && s >= 0.99) ? "PASS" : "FAIL"}')
echo "FIDELITY_GATE samples=${speed_count:-0} steady_speed_median=${medss:-NA} steady_speed_min=${minss:-NA} -> $gate"
thermal_end="THERMAL_END $(thermal_counts)"
echo "$thermal_end" | tee -a "$OUT/host_state.txt"
package_throttle_end=$(cat "$package_throttle_file" 2>/dev/null || echo NA)
sim_throttle_end=$(cat "$sim_throttle_file" 2>/dev/null || echo NA)
io_throttle_end=$(cat "$io_throttle_file" 2>/dev/null || echo NA)
# Hash the observed loaded paths after timing and thermal sampling have ended.
if [ -f "$OUT/loaded_libraries.txt" ]; then
  while IFS= read -r loaded_library; do
    [ -f "$loaded_library" ] && sha256sum "$loaded_library"
  done < "$OUT/loaded_libraries.txt" > "$OUT/loaded_library_sha256.txt"
fi
if [ "$package_throttle_start" != "$package_throttle_end" ] || \
   [ "$sim_throttle_start" != "$sim_throttle_end" ] || \
   [ "$io_throttle_start" != "$io_throttle_end" ]; then
  echo "THERMAL_GATE throttle_count_changed -> FAIL" | tee -a "$OUT/host_state.txt"
  exit 4
fi
echo "THERMAL_GATE throttle_count_unchanged -> PASS" | tee -a "$OUT/host_state.txt"
