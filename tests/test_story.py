from snapsure.engine import Engine

from .conftest import play


def test_healthy_machine_stays_healthy():
    engine, _, failed_at = play("healthy")
    state = engine.state()
    assert failed_at is None
    assert all(t["grade"] == "healthy" for t in state["tools"])
    assert not [f for f in state["findings"] if f["severity"] != "info"]
    assert not [e for e in engine.timeline if "Health" in e["text"]]


def test_weak_latch_is_flagged_hours_before_it_fails(story):
    engine, _, failed_at = story
    warnings = [e for e in engine.timeline if e["tool"] == "T2" and "needs watching" in e["text"]]
    assert warnings and (failed_at - warnings[0]["t"]) / 3600 > 3
    service = [e for e in engine.timeline if e["tool"] == "T2" and "needs service" in e["text"]]
    assert service and service[0]["t"] < failed_at


def test_story_findings_name_the_right_causes(story):
    engine, _, _ = story
    found = {(f["kind"], tuple(f["tools"])) for f in engine.state()["findings"]}
    assert ("latch", ("T2",)) in found
    assert ("pogo", ("T3",)) in found
    assert ("maintenance", ("T4",)) in found
    assert not any("T1" in tools for _, tools in found)


def test_pause_shows_recovery_then_records_it(paused):
    engine, sim, _ = paused
    rec = engine.recovery()
    assert rec["needed"] and not rec["ready"] and rec["tool"] == "T2"
    assert any(not c["ok"] and c.get("tool") == "T2" for c in rec["checks"])
    sim.recover()
    for diff, t in sim.stream:
        if diff is None:
            break
        engine.update(diff, t)
    assert not engine.recovery()["needed"]
    assert any(e["text"].startswith("Recovered") for e in engine.timeline)


def test_contact_drops_are_grouped_in_the_timeline(story):
    engine, _, _ = story
    contact = [e for e in engine.timeline if e.get("key") == "contact"]
    assert contact and any(e["count"] > 1 for e in contact)


def test_state_survives_restart(story, tmp_path):
    engine, _, _ = story
    path = tmp_path / "state.json"
    engine.save(path)
    fresh = Engine()
    assert fresh.restore(path)
    fresh.load(engine.tracker.status, engine.now)
    fresh.health["extruder1"].refresh()
    assert fresh.health["extruder1"].baseline == engine.health["extruder1"].baseline
    assert round(fresh.health["extruder1"].score) == round(engine.health["extruder1"].score)
    assert fresh.swaps == engine.swaps


def test_restore_without_a_file_is_harmless(tmp_path):
    assert Engine().restore(tmp_path / "missing.json") is False
