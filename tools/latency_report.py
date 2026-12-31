#!/usr/bin/env python3
"""Generate a self-contained, per-topic latency report from completed RT-DoTS observations."""
import argparse
import json
import os
import tempfile
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

from latency_report_data import read_runs


def deadline_value(text):
    try:
        topic, value = text.split("=", 1)
        ns = Decimal(value) * 1_000_000
        if not topic or not ns.is_finite() or ns <= 0 or ns != ns.to_integral_value():
            raise ValueError()
        return topic, int(ns)
    except (InvalidOperation, ValueError):
        raise argparse.ArgumentTypeError("use TOPIC=positive_milliseconds (nanosecond resolution)") from None


def summarize(run, start, deadlines):
    summaries = {}
    for topic, group in run["topics"].items():
        budget = deadlines.get(topic)
        counts = Counter()
        delays = []
        for r in group:
            w = r["w"]
            if "ready" in w and "publish" in w and w["ready"] > w["publish"]:
                raise ValueError(f"Readiness after publication: {topic}/{r['seq']}")
            t0 = w.get(start)
            take = w.get("take")
            latency = None
            if take is not None:
                counts["received"] += 1
                if t0 is not None:
                    latency = take - t0
                elif start == "publish" and "logged_us" in r:
                    latency = 1000 * r["logged_us"]
                if latency is not None:
                    if latency < 0:
                        raise ValueError(f"Negative latency: {topic}/{r['seq']}")
                    delays.append(latency)
            if take is None:
                status = "missing" if run["has_sub"] else "unknown"
            elif budget is None or latency is None:
                status = "unknown"
            elif latency <= budget and "logged_us" in r and latency + 999 > budget:
                status = "unknown"
            else:
                status = "timely" if latency <= budget else "late"
            counts[status] += 1
            if status == "late" and r.get("caught") is True:
                counts["caughtLate"] += 1
            if r.get("caught") is not None:
                counts["gateObserved"] += 1
            if r.get("held"):
                counts["held"] += 1
            r["status"] = status
            if latency is not None:
                r["latency"] = latency
            else:
                r.pop("latency", None)
        delays.sort()
        summaries[topic] = dict(counts, total=len(group), timed=len(delays),
                                p99=delays[(99*len(delays)-1)//100] if delays else None)
    run["summary"] = summaries


def relative_stamps(run):
    # Send durations within a run to JS, never large absolute clocks as floating-point values.
    base = min((v for group in run["topics"].values() for r in group for v in r["w"].values()), default=0)
    run["wallOrigin"] = str(base)
    for group in run["topics"].values():
        for row in group:
            row["w"] = {k:v-base for k,v in row["w"].items()}
            for f in row.get("frames", []):
                f["wall"] -= base
                if "w" in f:
                    f["w"] = {k:v-base for k,v in f["w"].items()}
    for events in run["faults"].values():
        for event in events.values():
            event["requests"] = [ns-base for ns in event["requests"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=Path, help="run directory, exported ledgers, or observation .tar.xz")
    parser.add_argument("-o","--output", type=Path, required=True, help="output .html file")
    parser.add_argument("--deadline-ms", type=deadline_value, action="append", default=[], metavar="TOPIC=MS")
    parser.add_argument("--start", choices=["publish", "ready"], default="publish", help="application deadline origin")
    parser.add_argument("--focus", metavar="TOPIC/SEQ", help="open this sample in the first supplied run")
    args = parser.parse_args()
    try:
        deadlines = dict(args.deadline_ms)
        if len(deadlines) != len(args.deadline_ms):
            raise ValueError("Specify one deadline per topic")
        runs = [run for path in args.runs for run in read_runs(path)]
        if len({r["id"] for r in runs}) != len(runs):
            raise ValueError("Duplicate run identities in report inputs")
        for run in runs:
            if not run["topics"] or not all(run["topics"].values()):
                raise ValueError(f"No measured samples in {run['id']}")
            summarize(run, args.start, deadlines)
            relative_stamps(run)
        first = runs[0]["topics"]
        topic = next(iter(first))
        seq = first[topic][0]["seq"]
        if args.focus:
            topic, value = args.focus.rsplit("/", 1)
            seq = int(value)
            if not any(r["seq"] == seq for r in first.get(topic, [])):
                raise ValueError(f"No {args.focus} in first run")
        data = dict(runs=runs, start=args.start, budgets=deadlines, focus=[topic,seq])
        template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
        payload = json.dumps(data, ensure_ascii=False, separators=(",",":"), allow_nan=False).replace("<","\\u003c")
        out = args.output
        if out.suffix.lower() != ".html":
            raise ValueError("Choose an .html output file")
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=out.parent, mode="w", encoding="utf-8", delete=False) as f:
            tmp = Path(f.name)
        try:
            tmp.write_text(template.replace("<!--REPORT_DATA-->", payload), encoding="utf-8")
            os.replace(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)
        print(out, "·", sum(len(g) for r in runs for g in r["topics"].values()), "samples")
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f"latency_report: {error}\n")


if __name__ == "__main__":
    main()
