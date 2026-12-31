"""Reconstruct loss, path duplication and application freshness for the pilot."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "single_frame_confirmation"))
from recalculate import DEADLINE, PERIOD, SLOTS, read_rows, wire


def analyze(run):
    plan = json.loads((run / "plan.json").read_text())
    conf = json.loads((run / "inputs.json").read_text())
    receipt = json.loads((run / "receipt.json").read_text())
    assert receipt["valid"] and conf["DDSREL"] == "0" and not conf["DDSTOPICS"]
    dual = plan["arm"] == "TwoLoss"
    assert plan["arm"] in ("OneLoss", "TwoLoss")
    for role, entity in (("pub", "writer"), ("sub", "reader")):
        log = (run / f"{role}.log").read_text()
        assert f"[effective-qos] {entity} ControlCmd BEST_EFFORT VOLATILE KEEP_LAST(1)" in log
    log = (run / "pub.log").read_text()
    start, stop = map(int, re.search(r'MEASURE-WINDOW\] start_ns=(\d+) stop_ns=(\d+)', log).groups())
    origin = json.loads((run / "origin.json").read_text())
    ticks_per_ns = 10 ** (-9 - origin["scale_exp"])
    start_tick, stop_tick = [(t - origin["base_ns"]) * ticks_per_ns for t in (start, stop)]
    assert stop - start == 20_000_000_000
    pub = {int(r["seq"]): r for r in read_rows(run / "publisher_send.csv") if r["topic"] == "ControlCmd"}
    measured = [k for k,r in pub.items() if start <= int(r["planned_ns"]) < stop]
    assert len(measured) == 4000 and all(pub[k]["accepted"] == "1" for k in measured)
    received = defaultdict(list)
    fresh = set()
    highest = -1
    for r in read_rows(run / "latency_log.csv"):
        if r["topic"] == "ControlCmd":
            k, rx = int(r["seq"]), int(r["recv_ns"])
            received[k].append(rx)
            if k > highest:
                fresh.add(k)
                highest = k
    ready = {k: int(r["ready_ns"]) for k, r in pub.items()}
    timely = {k for k in fresh if 0 <= min(received[k]) - ready[k] <= DEADLINE}
    data = defaultdict(list)
    for _, tree, port, items, _ in wire(run / "entry_wire.tsv"):
        if port == 7501:
            for x in items:
                if x["kind"] == "data":
                    assert x["stamp"] == int(pub[x["seq"]]["send_ns"])
                    data[x["seq"]].append((tree, x))
    requests = defaultdict(int)
    for _, _, _, items, _ in wire(run / "reverse.tsv"):
        for x in items:
            if x["kind"] == "ack":
                for sn in x["requested"]:
                    requests[(x["dst"], x["writer"], sn)] += 1
    copies = defaultdict(list)
    dropped = []
    backup_bits = 0
    for r in read_rows(run / "paths.tsv", "\t"):
        branch, t, tree, bits, discard = (int(r[key]) for key in ("branch","time","tree","bits","discarded"))
        assert branch in (1, 2)
        copies[tree].append(branch)
        if discard:
            assert branch == 1
            dropped.append(tree)
        if branch == 2 and start_tick <= t < stop_tick:
            backup_bits += bits
    departures = defaultdict(list)
    with (run / "services.tsv").open() as services:
        for line in services:
            tree, t, tc, _ = map(int, line.split())
            if tc == 4:
                departures[tree].append(t)
    expected = []
    events = []
    for j, k in enumerate(SLOTS):
        fault = (k - plan["first_fault"]) % 900 == 0
        tree, original = data[k][0]
        assert sorted(copies[tree]) == ([1, 2] if dual else [1])
        if fault:
            expected.append(tree)
        window = []
        for n in range(k, k + 41):
            assert int(pub[n]["planned_ns"]) - int(pub[k]["planned_ns"]) == (n-k)*PERIOD
            assert data[n]
            first_rx = min(received[n]) if received[n] else None
            sent = data[n]
            window.append(dict(seq=n, ready_ns=ready[n], first_rx_ns=first_rx,
                               app_us=(first_rx-ready[n])/1000 if first_rx is not None else None,
                               ontime=n in timely, receipts=len(received[n]), attempts=len(sent),
                               departures=[t for tr,_ in sent for t in departures[tr]]))
        first_ontime = next((r["seq"] for r in window if r["ontime"]), None)
        events.append(dict(seq=k, fault=fault, copies=sorted(copies[tree]),
                           missed=first_ontime-k if first_ontime is not None else None,
                           requested=requests[original["prefix"],original["writer"],original["sn"]],
                           later_misses=[r["seq"] for r in window[1:] if not r["ontime"]],
                           window=window))
    assert len(expected) == 4 and sorted(dropped) == sorted(expected)
    assert bool(backup_bits) == dual
    return dict(seed=plan["seed"], arm=plan["arm"], duration_s=(stop-start)/1e9,
                backup_bits=backup_bits, ontime=sum(k in timely for k in measured),
                measured=len(measured), events=events)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(analyze(args.run), ensure_ascii=False, indent=1) + "\n")
