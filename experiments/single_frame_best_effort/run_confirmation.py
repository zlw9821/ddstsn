"""Confirm the registered BEST_EFFORT pilot with frozen binaries and held-out seeds."""
import fcntl
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("confirmed_loss_runner", HERE.parent / "single_frame_confirmation/run.py")
reference = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reference)
PILOT = Path.home() / "rtdots_single_frame_best_effort_20261126"
STUDY = Path.home() / "rtdots_best_effort_confirmation_20261126"
PILOT_IDENTITIES_SHA256 = "a7bcc5b0a7ac51f72038e4396740853324a3c3b96d7c4665f6114dd4dc42e7c0"


def freeze(path, content):
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError(f"Registered input mismatch at {path}")
    else:
        path.write_bytes(content)


def link(target, source):
    source = source.resolve(strict=True)
    if not target.exists():
        target.symlink_to(source)
    if target.resolve(strict=True) != source:
        raise ValueError(f"Unexpected source for {target}")


def prepare():
    pilot_manifest = (PILOT / "identities.json").read_bytes()
    assert hashlib.sha256(pilot_manifest).hexdigest() == PILOT_IDENTITIES_SHA256
    (STUDY / "endpoint").mkdir(exist_ok=True)
    identities = json.loads(pilot_manifest)
    for name, digest in identities.items():
        source = PILOT / name
        assert hashlib.sha256(source.read_bytes()).hexdigest() == digest, name
        if name.startswith("endpoint/") or name.endswith(".so"):
            link(STUDY / name, source)
    link(STUDY / "source", PILOT / "source")
    link(STUDY / "fixture_ned", PILOT / "fixture_ned")
    runner = (PILOT / "run_plain.sh").read_text()
    assert str(PILOT) in runner
    script = STUDY / "run_plain.sh"
    freeze(script, runner.replace(str(PILOT), str(STUDY)).encode())
    identities["run_plain.sh"] = hashlib.sha256(script.read_bytes()).hexdigest()
    freeze(STUDY / "identities.json", (json.dumps(identities, indent=2) + "\n").encode())


def main():
    STUDY.mkdir(exist_ok=True)
    with (Path.home() / ".rtdots_experiment.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        reference.runtime.common.idle()
        freeze(STUDY / "protocol.md", (HERE / "CONFIRMATION.md").read_bytes())
        plans = [reference.schedule(seed) for seed in range(2514001, 2514009)]
        assert [i for i,p in enumerate(plans, 1) if p["arms"][0] == "OneLoss"] == [1,4,5,8]
        assert [i for i,p in enumerate(plans, 1) if p["first_fault"] == 1350] == [1,3,5,7]
        freeze(STUDY / "schedule.json", (json.dumps(plans, indent=2) + "\n").encode())
        prepare()
        base_env = json.loads((reference.PREVIOUS / "OnePath/inputs.json").read_text())
        base_env.update(DDSTOPICS="", DDSREL="0", DDSHB="0")
        reference.STUDY = STUDY
        for plan in plans:
            for arm in plan["arms"]:
                run = reference.measure(plan, arm, base_env=base_env)
                for role, entity in (("pub", "writer"), ("sub", "reader")):
                    expected = f"[effective-qos] {entity} ControlCmd BEST_EFFORT VOLATILE KEEP_LAST(1)"
                    assert expected in (run / f"{role}.log").read_text()
        print("All 16 valid runs completed", flush=True)


if __name__ == "__main__":
    main()
