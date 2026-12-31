"""Summarize delivery of the target and its successor, keeping fault and sham separate."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import median


def count_events(events):
    target = [e["window"][0] for e in events]
    successor = [e["window"][1] for e in events]
    # After an on-time sample has ended the continuous outage, a later miss is separate.
    isolated = [seq for e in events if e["missed"] is not None
                for seq in e["later_misses"] if seq > e["seq"] + e["missed"]]
    lengths = Counter("41+" if e["missed"] is None else str(e["missed"]) for e in events)
    return dict(episodes=len(events),
                target_missing=sum(w["receipts"] == 0 for w in target),
                target_ontime=sum(w["ontime"] for w in target),
                target_duplicate=sum(w["receipts"] > 1 for w in target),
                target_retransmitted=sum(w["attempts"] > 1 for w in target),
                target_requested=sum(e["requested"] > 0 for e in events),
                successor_ontime=sum(w["ontime"] for w in successor),
                consecutive_misses=dict(sorted(lengths.items())),
                isolated_later_misses=len(isolated))


def summarize(folder):
    runs = json.loads((folder / "results.json").read_text())
    plans = json.loads((folder / "schedule.json").read_text())
    expected = [(p["seed"], arm) for p in plans for arm in p["arms"]]
    assert [(r["seed"], r["arm"]) for r in runs] == expected
    flat = []
    by_seed = []
    for r in runs:
        seed, arm = r["seed"], r["arm"]
        for fault in (True, False):
            selected = [e for e in r["events"] if e["fault"] == fault]
            assert len(selected) == 4
            by_seed.append(dict(seed=seed, arm=arm, fault=fault, **count_events(selected)))
            for e in selected:
                t, n = e["window"][:2]
                assert n["seq"] == t["seq"] + 1
                flat.append(dict(seed=seed, arm=arm, fault=fault, seq=t["seq"],
                                 target_receipts=t["receipts"], target_attempts=t["attempts"],
                                 target_requests=e["requested"], target_us=t["app_us"],
                                 target_ontime=t["ontime"], successor_us=n["app_us"],
                                 successor_ontime=n["ontime"], consecutive_misses=e["missed"]
                                 if e["missed"] is not None else "41+",
                                 missed_following_sequences=" ".join(map(str,e["later_misses"]))))
    with (folder / "episodes.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, flat[0].keys())
        writer.writeheader()
        writer.writerows(flat)
    aggregate = {}
    for arm in ("OneLoss", "TwoLoss"):
        group = [r for r in runs if r["arm"] == arm]
        totals = {}
        for fault, label in ((True, "fault"), (False, "sham")):
            selected = [e for r in group for e in r["events"] if e["fault"] == fault]
            totals[label] = count_events(selected)
            totals[label]["seeds_all_successors_ontime"] = sum(
                item["successor_ontime"] == item["episodes"]
                for item in by_seed if item["arm"] == arm and item["fault"] == fault)
        rates = [r["backup_bits"] / (1e6 * r["duration_s"]) for r in group]
        totals["backup_mbps"] = {"per_seed": rates, "median": median(rates)}
        aggregate[arm] = totals
    (folder / "summary.json").write_text(json.dumps(dict(groups=len(plans), by_seed=by_seed,
                                                         aggregate=aggregate), indent=2) + "\n")
    return aggregate


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    print(json.dumps(summarize(parser.parse_args().folder), indent=2))
