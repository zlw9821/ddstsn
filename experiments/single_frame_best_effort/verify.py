"""Verify each archived bundle and compare the independently reconstructed runs."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile

from events import analyze


def verify(folder):
    records = json.loads((folder / "results.json").read_text())
    expected = {(r["seed"], r["arm"]): r for r in records}
    checksums = json.loads((folder / "bundle_sha256.json").read_text())
    rebuilt = {}
    for name, digest in checksums.items():
        path = folder / name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        with tempfile.TemporaryDirectory() as temp, tarfile.open(path) as bundle:
            bundle.extractall(temp, filter="data")
            (run,) = Path(temp).iterdir()
            r = analyze(run)
        key = r["seed"], r["arm"]
        assert key not in rebuilt and r == expected[key]
        rebuilt[key] = r
        for fault in (True, False):
            events = [e for e in r["events"] if e["fault"] == fault]
            print(key, "fault" if fault else "sham", "continuous misses",
                  dict(Counter(e["missed"] for e in events)), "target receipts",
                  [e["window"][0]["receipts"] for e in events], "later misses (40 samples)",
                  [e["later_misses"] for e in events])
        print("backup Mbit/s", r["backup_bits"] / r["duration_s"] / 1e6)
    plans = json.loads((folder / "schedule.json").read_text())
    assert set(rebuilt) == set(expected) == {(p["seed"], a) for p in plans for a in p["arms"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    verify(parser.parse_args().folder)
