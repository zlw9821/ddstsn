#!/bin/bash
# =============================================================================
# run_sim.sh — Launch OMNeT++ simulation with real-time performance tuning
# =============================================================================
# Usage: ./run_sim.sh [CONFIG_NAME]       (default: HIL_FRER_TAS_GPTP)
# Usage: RT=0 ./run_sim.sh HIL_Baseline   (disable RT tuning)
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
BASE_DIR="${DDSTSN_ROOT:-$SCRIPT_DIR/..}"

require_dir() {
    local path="$1"
    local label="$2"
    if [[ ! -d "$path" ]]; then
        echo "ERROR: $label not found: $path" >&2
        exit 1
    fi
}

require_file() {
    local path="$1"
    local label="$2"
    if [[ ! -e "$path" ]]; then
        echo "ERROR: $label not found: $path" >&2
        exit 1
    fi
}

can_use_chrt() {
    command -v chrt >/dev/null 2>&1 || return 1
    chrt -f 1 /bin/true >/dev/null 2>&1
}

source_omnetpp_env() {
    local setenv_path="$1"
    if [[ -f "$setenv_path" ]]; then
        set +u
        # shellcheck source=/dev/null
        source "$setenv_path"
        set -u
    fi
}

require_dir "$BASE_DIR" "ddstsn workspace"
BASE_DIR="$(cd -- "$BASE_DIR" && pwd -P)"

INET_DIR="${INET_DIR:-$BASE_DIR/../inet}"
OMNETPP_DIR="${OMNETPP_DIR:-$BASE_DIR/../omnetpp}"
SIM_DIR="${SIM_DIR:-$BASE_DIR/tsn/simulation/dds_tsn_hybrid}"
TSN_BIN="${TSN_BIN:-$BASE_DIR/tsn/tsn}"
INET_LIB="${INET_LIB:-$INET_DIR/src/INET}"

require_dir "$INET_DIR" "INET project"
require_dir "$SIM_DIR" "simulation directory"
require_file "$TSN_BIN" "tsn simulation binary"
require_file "$SIM_DIR/omnetpp.ini" "simulation configuration"

# Source OMNeT++ env if not already available (uses resolved OMNETPP_DIR)
if ! command -v opp_configfilepath >/dev/null 2>&1; then
    source_omnetpp_env "$OMNETPP_DIR/setenv"
fi
if ! command -v opp_configfilepath >/dev/null 2>&1; then
    echo "ERROR: OMNeT++ not in PATH. Set OMNETPP_DIR or source omnetpp/setenv first." >&2
    exit 1
fi

NED_PATHS=(
    "$BASE_DIR/tsn"
    "$INET_DIR/examples"
    "$INET_DIR/showcases"
    "$INET_DIR/src"
    "$INET_DIR/tests/validation"
    "$INET_DIR/tests/networks"
    "$INET_DIR/tutorials"
)
NED_PATH="$(IFS=:; echo "${NED_PATHS[*]}")"

CONFIG="${1:-HIL_FRER_TAS_GPTP}"

# --- RT tuning (disable with RT=0) ---
SIM_CPUS="${SIM_CPUS:-2,3}"
SIM_PRIO="${SIM_PRIO:-80}"
RT="${RT:-1}"

RT_PREFIX=()
if [ "$RT" = "1" ]; then
    # Disable RT bandwidth throttling (allows SCHED_FIFO to use 100% CPU)
    sysctl -w kernel.sched_rt_runtime_us=-1 >/dev/null 2>&1 || true
    if command -v taskset &>/dev/null && [ -n "$SIM_CPUS" ]; then
        RT_PREFIX+=(taskset -c "$SIM_CPUS")
    fi
    if [ "$SIM_PRIO" -gt 0 ] && can_use_chrt; then
        RT_PREFIX+=(chrt -f "$SIM_PRIO")
    elif [ "$SIM_PRIO" -gt 0 ]; then
        echo "[RT] SCHED_FIFO unavailable for current user, continuing without chrt"
    fi
    echo "[RT] CPU=$SIM_CPUS  SCHED_FIFO=$SIM_PRIO  config=$CONFIG"
fi

cd "$SIM_DIR"
"${RT_PREFIX[@]}" "$TSN_BIN" -m -u Cmdenv -c "$CONFIG" \
    -n "$NED_PATH" \
    -x "inet.linklayer.configurator.gatescheduling.z3;inet.showcases.visualizer.osg;inet.transportlayer.tcp_lwip;inet.visualizer.osg" \
    --image-path="$INET_DIR/images" \
    -l "$INET_LIB" \
    "$SIM_DIR/omnetpp.ini"
