#!/bin/bash
# =============================================================================
# bg_traffic.sh — iperf3 background traffic generator for DDS-over-TSN HIL
# =============================================================================
#
# Generates UDP best-effort traffic between ns_pub → ns_sub through the
# simulated TSN network.  This traffic enters the switches as untagged frames
# (no PCP/VLAN), so it is classified into TC 0 (Best Effort) by the
# PcpTrafficClassClassifier.
#
# Usage:
#   sudo ./bg_traffic.sh [start|stop] [RATE]
#
#   RATE  = target UDP bandwidth (default: 50M = 50 Mbps)
#           Uses iperf3 -b syntax: e.g. 10M, 25M, 80M, 95M
#
# Examples:
#   sudo ./bg_traffic.sh start         # 50 Mbps UDP flood
#   sudo ./bg_traffic.sh start 80M     # 80 Mbps UDP flood
#   sudo ./bg_traffic.sh stop          # kill iperf3 server + client
#
# The iperf3 server runs on ns_sub:5201, client on ns_pub.
# Port 5201 does not match any DDS StreamIdentifier rule (7501-7504),
# so all iperf3 traffic stays in VLAN 0 / TC 0.
# =============================================================================
set -euo pipefail

if [ "$EUID" -ne 0 ]; then
  echo "Error: run with sudo"
  exit 1
fi

ACTION="${1:-start}"
RATE="${2:-50M}"

IPERF_PORT=5201
SUB_IP="192.168.2.21"
PID_DIR="/run/dds_tsn_bg"

stop_bg() {
    echo "=== Stopping background traffic ==="
    # Kill by PID files if they exist
    for pidfile in "$PID_DIR"/iperf3_*.pid; do
        [ -f "$pidfile" ] || continue
        pid=$(cat "$pidfile")
        if kill -0 "$pid" 2>/dev/null; then
            kill "$pid" 2>/dev/null || true
            echo "  Killed PID $pid ($(basename "$pidfile" .pid))"
        fi
        rm -f "$pidfile"
    done
    # Fallback: kill any remaining iperf3 in both namespaces
    ip netns exec ns_sub pkill -f "iperf3.*-s" 2>/dev/null || true
    ip netns exec ns_pub pkill -f "iperf3.*-c" 2>/dev/null || true
    echo "  Background traffic stopped."
}

start_bg() {
    # Ensure clean state
    stop_bg 2>/dev/null || true
    mkdir -p "$PID_DIR"

    echo "=== Starting background traffic (UDP ${RATE}) ==="

    # 1) iperf3 server in ns_sub
    ip netns exec ns_sub iperf3 -s -p "$IPERF_PORT" -D \
        --pidfile "$PID_DIR/iperf3_server.pid"
    sleep 0.3
    echo "  iperf3 server started in ns_sub (port $IPERF_PORT)"

    # 2) iperf3 client in ns_pub — UDP mode, runs until killed
    #    -t 0 = run forever; -l 1400 = payload size (fits in MTU without frag)
    ip netns exec ns_pub iperf3 -c "$SUB_IP" -p "$IPERF_PORT" \
        -u -b "$RATE" -l 1400 -t 0 --forceflush &
    CLIENT_PID=$!
    echo "$CLIENT_PID" > "$PID_DIR/iperf3_client.pid"
    echo "  iperf3 client started in ns_pub (PID $CLIENT_PID, target ${RATE})"

    echo ""
    echo "  Traffic: ns_pub:random → ns_sub:$IPERF_PORT (UDP, ${RATE})"
    echo "  TSN classification: untagged → TC 0 (Best Effort)"
    echo ""
    echo "  Stop with: sudo $0 stop"
}

case "$ACTION" in
    start) start_bg ;;
    stop)  stop_bg ;;
    *)
        echo "Usage: sudo $0 [start|stop] [RATE]"
        echo "  RATE default: 50M (50 Mbps)"
        exit 1
        ;;
esac
