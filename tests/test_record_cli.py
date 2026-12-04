import json
import subprocess
import sys

from snapsure.record import record, write


def test_recording_tells_the_whole_story():
    data = record(frames=24)
    tags = [f["tag"] for f in data["frames"] if f["tag"]]
    assert tags == ["start", "fault", "recovered", "complete"]
    fault = next(f for f in data["frames"] if f["tag"] == "fault")
    assert fault["recovery"]["needed"] and fault["recovery"]["tool"] == "T2"
    recovered = next(f for f in data["frames"] if f["tag"] == "recovered")
    assert not recovered["recovery"]["needed"]
    json.dumps(data)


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
