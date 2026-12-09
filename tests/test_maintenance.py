from snapsure.engine import VERIFY, Engine
from snapsure.record import record

from .conftest import play


def test_a_logged_fix_is_verified_once_the_toolhead_proves_it():
    engine, sim, _ = play("story")
    assert engine.health["extruder1"].score < 65
    entry = engine.log_service("extruder1", "latch")
    assert entry["status"] == "verifying" and entry["before"] < 65
    assert engine.state()["tools"][1]["grade"] == "healthy"
    sim.service("extruder1", "latch")
    sim.next_print(200, "next.gcode")
    for diff, t in sim.steps():
        engine.update(diff, t)
    done = engine.services[0]
    assert done["status"] == "fixed" and done["progress"] == VERIFY and done["after"] >= 85
    assert any(a["kind"] == "fixed" for a in engine.alerts)
    assert any(e["text"].startswith("Fix confirmed") for e in engine.timeline)


def test_a_fix_that_did_not_work_is_called_out():
    engine, sim, _ = play("story")
    engine.log_service("extruder1", "reseat")
    sim.next_print(200, "next.gcode")
    sim.profiles["extruder1"] = {**sim.profiles["extruder1"], "retry": lambda p: 0.3}
    for diff, t in sim.steps():
        engine.update(diff, t)
    entry = next(e for e in engine.services if e["tool"] == "T2")
    assert entry["status"] == "persists"
    assert any(a["title"] == "T2 still needs care" for a in engine.alerts)


def test_full_service_resets_wear_for_that_toolhead_only():
    engine, _, _ = play("story")
    before = {t: engine.health[t].since_maintenance() for t in engine.tools}
    engine.log_service("extruder3", "full")
    assert engine.health["extruder3"].since_maintenance() == 0
    assert engine.health["extruder"].since_maintenance() == before["extruder"]


def test_services_survive_a_restart(tmp_path):
    engine, _, _ = play("healthy", swaps=80)
    engine.log_service("extruder", "contacts")
    path = tmp_path / "state.json"
    engine.save(path)
    again = Engine()
    again.restore(path)
    assert again.services[0]["kind"] == "contacts"
    assert again.health["extruder"].service_mark == engine.health["extruder"].service_mark


def test_alerts_fire_for_care_pause_and_resume():
    engine, _, _ = play("story")
    kinds = [a["kind"] for a in engine.alerts]
    assert {"care", "pause"} <= set(kinds)
    titles = [a["title"] for a in engine.alerts]
    assert "Print paused: T2 couldn't latch" in titles and "Print resumed" in titles
    assert "T2 needs service" in titles


def test_print_start_runs_the_check():
    data = record(frames=12)
    assert data["frames"][0]["preflight"]["file"] == "snapsure_demo_4color.gcode"
    assert data["frames"][0]["preflight"]["verdict"] == "ready"
