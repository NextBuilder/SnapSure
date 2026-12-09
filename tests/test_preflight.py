import pytest

from snapsure.preflight import assess, headline, hours, scan
from snapsure.twin import Simulator

from .conftest import play


def state(*tools):
    return {"tools": [dict(id=i, score=s, grade=g, forecast=f) for i, s, g, f in tools]}


def test_counts_tool_changes_and_ignores_comments():
    gcode = [
        "; estimated printing time (normal mode) = 1d 2h 30m",
        "G28",
        "T0",
        "G1 X10",
        "T0 ; same tool, no swap",
        "T2",
        ";T3 commented out",
        "t1",
        "ACTIVATE_EXTRUDER EXTRUDER=extruder3",
        "T10",
        "T2",
    ]
    plan = scan(gcode, "cube.gcode")
    assert plan["file"] == "cube.gcode"
    assert plan["swaps"] == 5
    assert plan["hours"] == 26.5
    assert plan["tools"] == {
        "T1": {"picks": 1, "uses": 2},
        "T2": {"picks": 1, "uses": 2},
        "T3": {"picks": 2, "uses": 3},
        "T4": {"picks": 1, "uses": 2},
    }


def test_reads_bytes_and_estimates():
    assert scan([b"T1\n", b"T0\n"])["swaps"] == 2
    assert hours("2h 5m 30s") == 2.09
    assert hours("soon") is None


def test_twin_gcode_matches_the_print_it_simulates():
    sim = Simulator("healthy", swaps=200)
    plan = scan(sim.gcode().splitlines())
    engine, sim, _ = play("healthy", swaps=200)
    assert plan["swaps"] == 201
    assert sum(t["picks"] for t in plan["tools"].values()) == 201
    assert plan["hours"] == pytest.approx(sim.status["print_stats"]["print_duration"] / 3600, abs=0.02)


@pytest.mark.parametrize(
    ("tool", "status"),
    [
        (("T1", 99, "healthy", {"switches": 9000, "reason": "maintenance"}), "ok"),
        (("T1", 99, "healthy", {"switches": 120, "reason": "maintenance"}), "watch"),
        (("T1", 99, "healthy", {"switches": 90, "reason": "maintenance"}), "risk"),
        (("T1", 80, "watch", {"switches": 900, "reason": "trend"}), "watch"),
        (("T1", 80, "watch", {"switches": 150, "reason": "trend"}), "risk"),
        (("T1", 50, "service", {"switches": 0, "reason": "now"}), "service"),
        (("T1", 100, "healthy", None), "ok"),
    ],
)
def test_each_toolhead_is_judged_against_what_the_print_needs(tool, status):
    plan = {"file": "a.gcode", "swaps": 300, "hours": 3.0, "tools": {"T1": {"picks": 100, "uses": 200}}}
    result = assess(plan, state(tool))
    assert result["tools"][0]["status"] == status
    need = 100 if tool[3] and tool[3]["reason"] == "maintenance" else 200
    assert result["tools"][0]["need"] == need


def test_unused_toolheads_never_block_a_print():
    plan = {"file": "", "swaps": 2, "hours": None, "tools": {"T1": {"picks": 1, "uses": 1}}}
    result = assess(plan, state(("T1", 99, "healthy", None), ("T2", 10, "service", {"switches": 0, "reason": "now"})))
    assert [t["status"] for t in result["tools"]] == ["ok", "unused"]
    assert result["verdict"] == "ready"
    assert headline(result) == "This print is ready to print"


def test_verdict_and_headline_name_the_toolheads_at_risk():
    plan = {
        "file": "dragon.gcode",
        "swaps": 900,
        "hours": 9.0,
        "tools": {"T1": {"picks": 400, "uses": 800}, "T2": {"picks": 300, "uses": 600}},
    }
    result = assess(plan, state(("T1", 99, "healthy", None), ("T2", 60, "service", {"switches": 0, "reason": "now"})))
    assert result["verdict"] == "fix"
    assert headline(result) == "T2 may not finish dragon.gcode"


def test_story_flags_the_weak_toolhead_before_the_next_print():
    engine, sim, _ = play("story")
    plan = scan(Simulator("story").gcode().splitlines(), "next.gcode")
    result = assess(plan, engine.state())
    by_id = {t["id"]: t["status"] for t in result["tools"]}
    assert by_id["T2"] == "service"
    assert result["verdict"] == "fix"
