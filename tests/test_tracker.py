from snapsure.tracker import Fault, Glitch, Switch, Tracker
from snapsure.twin import ATTACHED, LOST, PARKED, POGO, SEATING


def base():
    status = {"toolhead": {"extruder": "extruder"}, "print_stats": {"state": "printing"}}
    for i, name in enumerate(("extruder", "extruder1", "extruder2", "extruder3")):
        status[name] = dict(ATTACHED if i == 0 else PARKED, switch_count=10, retry_count=0, error_count=0)
    tracker = Tracker()
    tracker.load(status, 0.0)
    return tracker


def test_swap_measures_settle_per_toolhead():
    tr = base()
    assert tr.update({"extruder": dict(SEATING)}, 1.0) == []
    assert tr.update({"extruder": dict(PARKED), "toolhead": {"extruder": "extruder1"}}, 1.4) == []
    assert tr.update({"extruder1": dict(SEATING)}, 2.4) == []
    events = tr.update({"extruder1": dict(ATTACHED, switch_count=11)}, 3.1)
    assert len(events) == 1 and isinstance(events[0], Switch)
    sw = events[0]
    assert (sw.source, sw.target) == ("extruder", "extruder1")
    assert round(sw.settle["extruder"], 2) == 0.4
    assert round(sw.settle["extruder1"], 2) == 0.7
    assert round(sw.duration, 2) == 2.1


def test_all_docked_mid_print_is_not_a_finished_swap():
    tr = base()
    tr.update({"extruder": dict(SEATING)}, 1.0)
    assert tr.update({"extruder": dict(PARKED)}, 1.3) == []
    assert tr.transition is not None


def test_contact_drop_is_a_glitch():
    tr = base()
    tr.update({"extruder": dict(POGO)}, 5.0)
    events = tr.update({"extruder": dict(ATTACHED)}, 5.4)
    assert len(events) == 1 and isinstance(events[0], Glitch)
    assert events[0].kinds == ["pogo"]


def test_retries_are_attributed_to_the_toolhead():
    tr = base()
    tr.update({"extruder": dict(SEATING)}, 1.0)
    tr.update({"extruder": dict(PARKED), "toolhead": {"extruder": "extruder2"}}, 1.4)
    tr.update({"extruder2": dict(SEATING)}, 2.0)
    tr.update({"extruder2": dict(PARKED)}, 2.5)
    tr.update({"extruder2": dict(SEATING, retry_count=1)}, 3.0)
    events = tr.update({"extruder2": dict(ATTACHED, switch_count=11)}, 3.4)
    assert events[0].retries["extruder2"] == 1


def test_pause_after_failed_swap_raises_fault_then_recovers():
    tr = base()
    tr.update({"extruder": dict(SEATING)}, 1.0)
    tr.update({"extruder": dict(PARKED), "toolhead": {"extruder": "extruder1"}}, 1.4)
    events = tr.update(
        {
            "extruder1": dict(LOST, error_count=1),
            "print_stats": {"state": "paused"},
            "exception_manager": {"exceptions": [{"id": 3, "index": 522, "code": 1, "message": "extruder1 failed"}]},
        },
        3.0,
    )
    kinds = {type(e) for e in events}
    assert Fault in kinds
    exception = next(e for e in events if e.kind == "exception")
    assert exception.tool == "extruder1" and exception.code == "0003-0522-0001"
    tr.update({"extruder1": dict(PARKED)}, 40.0)
    tr.update({"print_stats": {"state": "printing"}, "exception_manager": {"exceptions": []}}, 45.0)
    tr.update({"extruder1": dict(SEATING)}, 46.0)
    events = tr.update({"extruder1": dict(ATTACHED, switch_count=11)}, 46.4)
    assert isinstance(events[-1], Switch) and events[-1].faulted
