from snapsure.diagnose import GUIDES, diagnose
from snapsure.health import ToolHealth
from snapsure.model import MAINTENANCE_THRESHOLD, TOOLS


def fleet():
    out = {}
    for t in TOOLS:
        h = ToolHealth(t)
        h.firmware = {"switch_count": 1000, "retry_count": 0, "error_count": 0, "last_maintenance_count": 0}
        h.refresh()
        out[t] = h
    return out


def kinds(found):
    return {(f["kind"], tuple(f["tools"])) for f in found}


def test_healthy_fleet_has_no_findings():
    assert diagnose(fleet(), {t: {} for t in TOOLS}) == []


def test_detached_toolhead_is_critical():
    found = diagnose(fleet(), {"extruder1": {"detached": True}})
    assert found[0]["kind"] == "detached" and found[0]["severity"] == "critical" and found[0]["tools"] == ["T2"]


def test_pogo_exception_triggers_contact_finding():
    assert ("pogo", ("T3",)) in kinds(diagnose(fleet(), {"extruder2": {"pogo": 1}}))


def test_latch_drift_thresholds():
    hs = fleet()
    hs["extruder"].baseline = 0.3
    hs["extruder"].settles.extend([0.42] * 40)
    found = diagnose(hs, {})
    assert ("latch", ("T1",)) in kinds(found)
    assert found[0]["severity"] == "warning"
    hs["extruder"].settles.extend([0.7] * 40)
    assert diagnose(hs, {})[0]["severity"] == "critical"


def test_retries_on_most_toolheads_point_to_the_machine():
    hs = fleet()
    for t in TOOLS[:3]:
        hs[t].firmware["retry_count"] = 5
    found = kinds(diagnose(hs, {}))
    assert ("machine", ("T1", "T2", "T3")) in found
    assert not any(k == "retries" for k, _ in found)


def test_collision_and_maintenance_findings():
    hs = fleet()
    hs["extruder3"].firmware = {"switch_count": int(MAINTENANCE_THRESHOLD * 0.9), "last_maintenance_count": 0}
    found = diagnose(hs, {"extruder": {"collision": True}, "extruder1": {"collision": True}})
    assert ("collision", ("T1", "T2")) in kinds(found)
    assert ("maintenance", ("T4",)) in kinds(found)


def test_findings_are_sorted_by_severity_and_carry_guides():
    hs = fleet()
    hs["extruder3"].firmware = {"switch_count": int(MAINTENANCE_THRESHOLD * 0.9), "last_maintenance_count": 0}
    found = diagnose(hs, {"extruder": {"detached": True}})
    assert [f["severity"] for f in found] == ["critical", "info"]
    for f in found:
        assert f["steps"] and f["link"].startswith("https://wiki.snapmaker.com/")


def test_every_guide_is_complete():
    for guide in GUIDES.values():
        assert guide["title"] and guide["cause"] and len(guide["steps"]) >= 3 and guide["link"].startswith("https://")
