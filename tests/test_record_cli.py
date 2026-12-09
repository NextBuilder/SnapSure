import json
import subprocess
import sys

from snapsure.record import record, write


def test_recording_tells_the_whole_story():
    data = record(frames=24)
    tags = [f["tag"] for f in data["frames"] if f["tag"]]
    assert tags == ["start", "fault", "recovered", "finished", "serviced", "complete"]
    fault = next(f for f in data["frames"] if f["tag"] == "fault")
    assert fault["recovery"]["needed"] and fault["recovery"]["tool"] == "T2"
    recovered = next(f for f in data["frames"] if f["tag"] == "recovered")
    assert not recovered["recovery"]["needed"]
    json.dumps(data)


def test_recording_ends_with_every_fix_confirmed():
    data = record(frames=24)
    finished = next(f for f in data["frames"] if f["tag"] == "finished")
    assert {t["id"]: t["grade"] for t in finished["tools"]}["T2"] == "service"
    serviced = next(f for f in data["frames"] if f["tag"] == "serviced")
    assert [e["status"] for e in serviced["services"]] == ["verifying"] * 3
    last = data["frames"][-1]
    assert {e["tool"]: e["status"] for e in last["services"]} == {"T2": "fixed", "T3": "fixed", "T4": "fixed"}
    assert all(t["grade"] == "healthy" for t in last["tools"])
    assert last["preflight"]["file"] == "snapsure_demo_followup.gcode" and last["preflight"]["verdict"] == "ready"
    assert set(data["plans"]) == {"snapsure_demo_4color.gcode", "snapsure_demo_followup.gcode"}


def test_frames_are_snapshots_not_shared():
    data = record(frames=24)
    serviced = next(f for f in data["frames"] if f["tag"] == "serviced")
    assert all(e["progress"] == 0 for e in serviced["services"])
    early = [e["text"] for e in data["frames"][10]["timeline"]]
    assert not any("Fix confirmed" in t for t in early)


def test_healthy_recording_never_faults():
    tags = [f["tag"] for f in record("healthy", frames=12)["frames"] if f["tag"]]
    assert tags == ["start", "complete"]


def test_write_creates_compact_json(tmp_path):
    out = tmp_path / "demo.json"
    count = write(out, scenario="healthy")
    assert count == len(json.loads(out.read_text())["frames"])


def test_cli_version_and_record(tmp_path):
    version = subprocess.run([sys.executable, "-m", "snapsure", "--version"], capture_output=True, text=True, check=True)
    assert version.stdout.startswith("snapsure ")
    out = tmp_path / "demo.json"
    done = subprocess.run(
        [sys.executable, "-m", "snapsure", "record", "--scenario", "healthy", "--out", str(out)], capture_output=True, text=True, check=True
    )
    assert "Recorded" in done.stdout and out.exists()


def test_bundled_demo_is_current():
    from pathlib import Path

    bundled = json.loads((Path(__file__).resolve().parent.parent / "snapsure" / "web" / "demo.json").read_text())
    assert bundled == json.loads(json.dumps(record()))
