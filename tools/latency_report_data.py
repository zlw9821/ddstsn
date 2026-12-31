"""Read RT-DoTS observations. Wall stamps are monotonic ns; model time stays in ticks."""
import csv
import gzip
import json
import shutil
import sys
import tarfile
import tempfile
from collections import defaultdict
from pathlib import Path

from analyze_upstream_inet_v1 import TOPICS, rtps_samples

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.single_frame_pilot.analyze import decode

FILES = {"publisher_send.csv", "latency_log.csv", "origin.json", "plan.json", "receipt.json",
         "entry_wire.tsv", "reverse.tsv", "services.tsv", "paths.tsv", "delivery.tsv",
         "control_reads.csv", "ingress.csv", "subscriber_take.tsv", "udp_receive.tsv"}


def rows(path, delimiter=","):
    with path.open(newline="") as stream:
        yield from csv.DictReader(stream, delimiter=delimiter)


def metadata(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def flag(value):
    if value in ("True", "1"):
        return True
    if value in ("False", "0"):
        return False
    if value in ("", None):
        return None
    raise ValueError(f"Unexpected boolean {value!r}")


def sample(seq):
    return {"seq": int(seq), "w": {}, "takes": 0}


def unique(mapping, key, value):
    if key in mapping:
        raise ValueError(f"Ambiguous observation for {key}")
    mapping[key] = value


def topic_rows(samples):
    groups = defaultdict(list)
    for (topic, seq), row in sorted(samples.items()):
        groups[topic].append(row)
    return groups


def compact(run):
    """The comparison exporter retains measured target frames and the intended gate outcome."""
    receipt = run.parent.parent / "receipts" / run.name
    origin = metadata(receipt / "origin.json")
    samples = {}
    with gzip.open(run / "controls.csv.gz", "rt") as stream:
        for line in csv.DictReader(stream):
            if line.get("measured") == "0":
                continue
            if not {"topic", "seq", "publish", "entry", "service_model", "sub", "caught"} <= line.keys():
                raise ValueError("Expected a topic-keyed controls.csv.gz with model service and endpoint stamps")
            r = sample(line["seq"])
            unique(samples, (line["topic"], r["seq"]), r)
            for src, dest in (("publish","publish"), ("entry","entry"), ("sub","take")):
                if line[src]:
                    r["w"][dest] = int(line[src])
            # This ledger contains first takes only, not duplicate counts.
            r["takes"] = int(bool(line["sub"]))
            r["caught"] = flag(line["caught"]) if line["service_model"] else None
            if line["service_model"]:
                r["service"] = line["service_model"]
    return dict(id=run.name, scope="归档选定的测量样本（每批视频后的首条控制消息）",
                population="published", has_sub=True, scale=origin.get("scale_exp"),
                sources=["controls.csv.gz"] + (["origin.json"] if origin else []),
                topics=topic_rows(samples), faults={})


def fill_endpoints(run):
    pub = run / "publisher_send.csv"
    sub = run / "latency_log.csv"
    samples = {}
    have_pub = pub.is_file()
    if have_pub:
        for line in rows(pub):
            if line["accepted"] != "1" or line.get("in_measure_window", "1") != "1":
                continue
            r = sample(line["seq"])
            unique(samples, (line["topic"], r["seq"]), r)
            r["w"]["publish"] = int(line["send_ns"])
            if line.get("ready_ns"):
                r["w"]["ready"] = int(line["ready_ns"])
    if sub.is_file():
        for line in rows(sub):
            key = (line["topic"], int(line["seq"]))
            if have_pub and key not in samples:
                continue
            if key not in samples:
                samples[key] = sample(key[1])
            r = samples[key]
            w = r["w"]
            take = int(line["recv_ns"])
            if "publish" in w and (take < w["publish"] or
                    (take-w["publish"])//1000 != int(line["latency_us"])):
                raise ValueError(f"Endpoint identity or clock mismatch: {key}")
            if "take" not in w or take < w["take"]:
                w["take"] = take
                if "publish" not in w:
                    r["logged_us"] = int(line["latency_us"])
            r["takes"] += 1
    return samples


def add_frames(run, samples, notes):
    """Link by (topic, application sequence, embedded publish stamp), then by packet tree."""
    path = run / "entry_wire.tsv"
    trees = defaultdict(list)
    sockets = defaultdict(set)
    if not path.exists():
        return trees, sockets
    with path.open() as stream:
        for wall, model, tree, wire in csv.reader(stream, delimiter="\t"):
            frame = bytes.fromhex(wire)
            port, items = decode(frame)
            if port == 7501:
                data = [(TOPICS[0], x["seq"], x["stamp"], x) for x in items if x["kind"] == "data"]
                udp = 14 + (frame[14] & 15)*4
                payload = frame[udp+8:udp+int.from_bytes(frame[udp+4:udp+6],"big")]
            else:
                data = []
                if port in (7502, 7503, 7504):
                    try:
                        data = [(*x, None) for x in rtps_samples(frame[:-4])]
                    except ValueError as error:
                        if not any(word in str(error) for word in ("requires a separately qualified parser",
                                                                   "unsupported CDR representation")):
                            raise
                        notes.add(f"UDP {port} 有未支持的 RTPS 编码，相应帧缺少逐帧关联")
            for topic, seq, pub, ident in data:
                key = topic, seq
                r = samples.get(key)
                if r is None:
                    continue
                if r["w"].get("publish") != pub:
                    raise ValueError(f"Frame has conflicting publish stamp: {key}")
                a = {"tree":tree, "wall":int(wall), "model":model}
                if ident:
                    writer = ident["prefix"] + "/" + ident["writer"]
                    if r.setdefault("writer", writer) != writer or r.setdefault("sn", ident["sn"]) != ident["sn"]:
                        raise ValueError(f"Conflicting DDS writer sequence: {key}")
                    sockets[payload].add(key)
                trees[tree].append(a)
                r.setdefault("frames", []).append(a)
                r["w"]["entry"] = min(int(wall), r["w"].get("entry", int(wall)))
    return trees, sockets


def network(run, trees):
    if (run/"paths.tsv").is_file():
        for line in rows(run/"paths.tsv", "\t"):
            for a in trees.get(line["tree"], ()):
                a.setdefault("paths", []).append([int(line["branch"]), line["time"], flag(line["discarded"])])
    if (run/"services.tsv").is_file():
        with (run/"services.tsv").open() as stream:
            for tree, tick, tc, opened in csv.reader(stream, delimiter="\t"):
                for a in trees.get(tree, ()):
                    a.setdefault("exits", []).append([tick, int(tc), flag(opened)])
    if (run/"delivery.tsv").is_file():
        for line in rows(run/"delivery.tsv", "\t"):
            for a in trees.get(line["tree"], ()):
                stage = {"Q":"enqueue", "D":"dequeue", "W":"write_begin"}[line["stage"]]
                unique(a.setdefault("w", {}), stage, int(line["before_ns"]))
                if stage == "write_begin":
                    a["w"]["write_end"] = int(line["after_ns"])


def input_and_receiver(run, samples, sockets):
    reads = defaultdict(list)
    if (run/"control_reads.csv").is_file():
        for line in rows(run/"control_reads.csv"):
            r = samples.get(("ControlCmd", int(line["seq"])))
            if r and r["w"].get("publish") == int(line["send_ns"]):
                reads[r["seq"]].append(int(line["read_done_ns"]))
    by_read = {}
    for r in samples.values():
        attempts = r.get("frames", [])
        if len(attempts) == 1:
            r["w"].update(attempts[0].get("w", {}))
    for seq, stamps in reads.items():
        r = samples["ControlCmd", seq]
        if len(stamps) == 1 and len(r.get("frames", ())) <= 1:
            stamp = stamps[0]
            r["w"]["read"] = stamp
            unique(by_read, stamp, r)
    if by_read and (run/"ingress.csv").is_file():
        for line in rows(run/"ingress.csv"):
            r = by_read.get(int(line["read_ns"]))
            if r and int(line["commit_ns"] or 0) > 0 and line["disposition"] == "5":
                if len(r.get("frames", ())) == 1 and int(line["entry_raw"]) == int(r["frames"][0]["model"]):
                    unique(r["w"], "commit", int(line["commit_ns"]))
    if (run/"subscriber_take.tsv").is_file():
        for line in rows(run/"subscriber_take.tsv", "\t"):
            r = samples.get(("ControlCmd", int(line["seq"])))
            if r and (int(line["publish"]), int(line["take_ns"])) == (r["w"].get("publish"),r["w"].get("take")):
                unique(r["w"], "callback", int(line["callback_ns"]))
    if sockets and (run/"udp_receive.tsv").is_file():
        matches = defaultdict(list)
        for line in rows(run/"udp_receive.tsv", "\t"):
            for key in sockets.get(bytes.fromhex(line["payload_hex"]), ()):
                w = samples[key]["w"]
                ret = int(line["return_ns"])
                if w.get("write_begin", w["publish"]) <= ret <= w.get("callback", w.get("take", -1)):
                    matches[key].append((int(line["enter_ns"]), ret))
        for key, times in matches.items():
            if len(times) == 1:
                samples[key]["w"]["udp_enter"], samples[key]["w"]["udp"] = times[0]


def loss_episodes(run, groups):
    """Order model exits against the repair on the model clock; compare takes on wall time."""
    episodes = defaultdict(dict)
    requests = defaultdict(list)
    if (run/"reverse.tsv").is_file():
        with (run/"reverse.tsv").open() as stream:
            for line in csv.reader(stream, delimiter="\t"):
                for event in decode(bytes.fromhex(line[-1]))[1]:
                    if event["kind"] == "ack" and event.get("dst"):
                        for n in event["requested"]:
                            requests[event["dst"]+"/"+event["writer"], n].append(int(line[0]))
    for topic, samples in groups.items():
        for i, target in enumerate(samples):
            frames = target.get("frames", [])
            if not frames or not any(drop for _,_,drop in frames[0].get("paths", [])):
                continue
            seq = target["seq"]
            episode = {"held":[], "requests":requests.get((target.get("writer"),target.get("sn")), [])}
            episodes[topic][seq] = episode
            target["fault"] = seq
            if (frames[0].get("exits") or "take" not in target["w"] or
                    not episode["requests"]):
                continue
            repairs = [f for f in frames[1:] if f.get("exits") and f["wall"] <= target["w"]["take"]]
            repairs = [f for f in repairs if any(frames[0]["wall"] <= req <= f["wall"]
                                                 for req in episode["requests"])]
            if not repairs or not target.get("writer"):
                continue
            repair_exit = min(int(e[0]) for f in repairs for e in f["exits"])
            episode["repair_exit"] = str(repair_exit)
            for follower in samples[i+1:]:
                f = follower.get("frames", [])
                if follower.get("writer") != target["writer"] or len(f) != 1 or len(f[0].get("exits", [])) != 1:
                    continue
                if (follower["sn"] > target["sn"] and not any(drop for _, _, drop in f[0].get("paths", ()))
                        and int(f[0]["exits"][0][0]) < repair_exit
                        and follower["w"].get("take", -1) >= target["w"]["take"]):
                    follower.setdefault("held", []).append(seq)
                    episode["held"].append(follower["seq"])
    return episodes


def raw(run):
    pub, sub = (run/name for name in ("publisher_send.csv", "latency_log.csv"))
    if not (pub.is_file() or sub.is_file()):
        raise ValueError(f"No publisher or subscriber ledger in {run}")
    receipt = metadata(run/"receipt.json")
    if receipt.get("valid") is False or receipt.get("rc", 0) != 0:
        raise ValueError(f"Invalid run receipt in {run}")
    samples = fill_endpoints(run)
    notes = set()
    if pub.is_file():
        trees, sockets = add_frames(run, samples, notes)
        network(run, trees)
        input_and_receiver(run, samples, sockets)
    groups = topic_rows(samples)
    plan = metadata(run / "plan.json")
    pair = {k: plan[k] for k in ("seed", "first_fault", "delays_us", "arms") if k in plan}
    return dict(id=run.name, plan=pair if len(pair) == 4 else None, arm=plan.get("arm"),
                scope="测量窗内已接受的发布样本" if pub.is_file() else "订阅日志中的已收样本",
                population="published" if pub.is_file() else "received", has_sub=sub.is_file(),
                scale=metadata(run/"origin.json").get("scale_exp"), topics=groups,
                sources=sorted(f.name for f in run.iterdir() if f.name in FILES), notes=sorted(notes),
                faults=loss_episodes(run, groups) if pub.is_file() else {})


def read_run(path):
    if path.is_dir():
        return compact(path) if (path/"controls.csv.gz").is_file() and not (path/"publisher_send.csv").is_file() else raw(path)
    if not path.name.endswith(".tar.xz"):
        raise ValueError(f"Expected a run directory or observation package: {path}")
    with tempfile.TemporaryDirectory() as tmp, tarfile.open(path, "r:xz") as archive:
        # Read whitelisted observations from one run; do not unpack filesystem metadata or links.
        root = None
        for item in archive:
            name = Path(item.name)
            if name.name not in FILES or not item.isfile():
                continue
            if len(name.parts) != 2 or name.parts[0] in (".", "..", "/") or name.is_absolute():
                raise ValueError(f"Invalid observation path {name}")
            if root is None:
                root = Path(tmp)/name.parts[0]
                root.mkdir()
            if name.parts[0] != root.name:
                raise ValueError("Package contains multiple runs")
            with archive.extractfile(item) as src, (root/name.name).open("xb") as dest:
                shutil.copyfileobj(src, dest)
        if root is None:
            raise ValueError("Package has no observations")
        return raw(root)


def read_runs(path):
    """The receiver diagnostic exporter stores several runs in a pair of keyed ledgers."""
    if not (path / "messages.csv.gz").is_file():
        return [read_run(path)]
    listing = metadata(path / "runs.json")
    if not listing:
        raise ValueError(f"Missing run identities for {path}")
    runs = {}
    ledgers = {}
    for info in listing:
        seed = int(info["seed"])
        receipt_dir = path / "receipts" / info["directory"]
        outcome = metadata(receipt_dir / "receipt.json")
        if outcome.get("valid") is False or outcome.get("rc", 0) != 0:
            raise ValueError(f"Invalid run {info['directory']}")
        scale = metadata(receipt_dir / "origin.json").get("scale_exp")
        unique(ledgers, seed, {})
        runs[seed] = dict(id=info["directory"], population="published", has_sub=True,
                          scope="逐消息诊断归档，统计视频批次后指定相位的首条控制消息", scale=scale, faults={},
                          sources=["messages.csv.gz", "runs.json"])
    with gzip.open(path / "messages.csv.gz", "rt") as f:
        for line in csv.DictReader(f):
            seed, seq = int(line["seed"]), int(line["seq"])
            r = sample(seq)
            unique(ledgers[seed], seq, r)
            r["w"] = {k: int(line[k]) for k in ("publish", "read", "entry", "enqueue", "dequeue",
                                                 "write_begin", "write_end") if line.get(k)}
            if line["subscribe"]:
                r["w"]["take"] = int(line["subscribe"])
                r["takes"] = 1
            r["caught"] = flag(line["intended_window"])
            r["model"] = {k: line[k + "_model"] for k in ("entry", "enqueue", "dequeue", "write_begin")
                          if line.get(k + "_model")}
            scale = runs[seed]["scale"]
            if scale is not None and 10**(-9 - scale) != int(line["model_ticks_per_ns"]):
                raise ValueError(f"Model clock scale mismatch in {seed}")
    if (path / "receiver.csv.gz").is_file():
        for run in runs.values():
            run["sources"].append("receiver.csv.gz")
        with gzip.open(path / "receiver.csv.gz", "rt") as f:
            for line in csv.DictReader(f):
                seed, seq = int(line["seed"]), int(line["seq"])
                if line["status"] != "joined":
                    continue
                w = ledgers[seed][seq]["w"]
                if (int(line["udp_matches"]), int(line["cb_matches"])) != (1, 1) or (
                        int(line["publish"]), int(line["subscribe"])) != (w["publish"], w["take"]):
                    raise ValueError(f"Receiver identity mismatch: {seed}/{seq}")
                for src, dst in (("udp_enter","udp_enter"), ("udp_return","udp"), ("callback","callback")):
                    unique(w, dst, int(line[src]))
    for seed, run in runs.items():
        run["topics"] = {"ControlCmd": sorted(ledgers[seed].values(), key=lambda r: r["seq"])}
    return list(runs.values())
