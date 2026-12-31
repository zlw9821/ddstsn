#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
DDSTSN_ROOT="${DDSTSN_ROOT:-$SCRIPT_DIR/..}"

require_dir() {
    local path="$1"
    local label="$2"
    if [[ ! -d "$path" ]]; then
        echo "ERROR: $label not found: $path" >&2
        exit 1
    fi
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

require_dir "$DDSTSN_ROOT" "ddstsn workspace"
DDSTSN_ROOT="$(cd -- "$DDSTSN_ROOT" && pwd -P)"

OMNETPP_DIR="${OMNETPP_DIR:-$DDSTSN_ROOT/../omnetpp}"
INET_DIR="${INET_DIR:-$DDSTSN_ROOT/../inet}"
FASTDDS_INCLUDE_DIR="${FASTDDS_INCLUDE_DIR:-/usr/local/include}"

if ! command -v opp_makemake >/dev/null 2>&1; then
    source_omnetpp_env "$OMNETPP_DIR/setenv"
fi

if ! command -v opp_makemake >/dev/null 2>&1; then
    echo "ERROR: opp_makemake not found. Set OMNETPP_DIR or source omnetpp/setenv first." >&2
    exit 1
fi

require_dir "$INET_DIR" "INET project"
require_dir "$INET_DIR/src" "INET source directory"

include_args=(-I.)
add_include_dir() {
    local candidate="$1"
    local arg="-I$candidate"
    [[ -d "$candidate" ]] || return 0
    for existing in "${include_args[@]}"; do
        [[ "$existing" == "$arg" ]] && return 0
    done
    include_args+=("$arg")
}

add_include_dir "$FASTDDS_INCLUDE_DIR"
add_include_dir /usr/local/include
add_include_dir /opt/fastdds/include

cd "$SCRIPT_DIR"
opp_makemake -f --deep -O out \
    -KINET_PROJ="$INET_DIR" \
    -DINET_IMPORT \
    "${include_args[@]}" \
    '-I$(INET_PROJ)/src' '-L$(INET_PROJ)/src' '-lINET$(D)'

sed -i 's|^INET_PROJ=.*$|INET_PROJ ?= $(abspath ../../inet)|' Makefile

echo "Regenerated $SCRIPT_DIR/Makefile"
echo 'Default INET_PROJ is now $(abspath ../../inet); override with make INET_PROJ=/path/to/inet if needed.'
