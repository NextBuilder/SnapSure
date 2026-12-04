from snapsure.engine import Engine
from snapsure.twin import Simulator


def play(scenario):
    sim = Simulator(scenario)
    engine = Engine(mode="test")
    engine.load(sim.initial(), sim.t)
    failed_at = None
    for diff, t in sim.steps():
        if diff is None:
            failed_at = t
            assert engine.state()["recovery"]["needed"]
            sim.recover()
            continue
        engine.update(diff, t)
    return engine, failed_at


def test_healthy_machine_stays_healthy():
    engine, failed_at = play("healthy")
    state = engine.state()
    assert failed_at is None
    assert all(t["grade"] == "healthy" for t in state["tools"])
    assert not [f for f in state["findings"] if f["severity"] != "info"]
    assert not [e for e in engine.timeline if "Health" in e["text"]]


def test_weak_latch_is_flagged_hours_before_it_fails():
    engine, failed_at = play("story")
    warnings = [e for e in engine.timeline if e["tool"] == "T2" and "needs watching" in e["text"]]
    assert warnings and (failed_at - warnings[0]["t"]) / 3600 > 3
    service = [e for e in engine.timeline if e["tool"] == "T2" and "needs service" in e["text"]]
    assert service and service[0]["t"] < failed_at


def test_story_findings_name_the_right_causes():
    engine, _ = play("story")
    found = {(f["kind"], tuple(f["tools"])) for f in engine.state()["findings"]}
    assert ("latch", ("T2",)) in found
    assert ("pogo", ("T3",)) in found
    assert ("maintenance", ("T4",)) in found
    assert not any("T1" in tools for _, tools in found)


def test_state_survives_restart(tmp_path):
    engine, _ = play("story")
    path = tmp_path / "state.json"
    engine.save(path)
    fresh = Engine()
    assert fresh.restore(path)
    fresh.load(engine.tracker.status, engine.now)
    fresh.health["extruder1"].refresh()
    assert fresh.health["extruder1"].baseline == engine.health["extruder1"].baseline
    assert round(fresh.health["extruder1"].score) == round(engine.health["extruder1"].score)
