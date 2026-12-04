import pytest

from snapsure.health import BASELINE_SAMPLES, PRIOR, ToolHealth, sample
from snapsure.model import MAINTENANCE_THRESHOLD


def learned(settle=0.33, n=BASELINE_SAMPLES):
    h = ToolHealth("extruder")
    for _ in range(n):
        h.add_switch(settle, 0, 0)
    return h


def test_new_toolhead_is_perfect():
    h = ToolHealth("extruder")
    h.refresh()
    assert h.score == 100
    assert h.summary()["grade"] == "healthy"


def test_baseline_is_learned_from_first_swaps():
    h = learned(0.4)
    assert h.baseline == pytest.approx(0.4)
    assert h.drift() == pytest.approx(0)


def test_slower_latch_costs_points_and_is_capped():
    h = learned(0.3)
    for _ in range(40):
        h.add_switch(0.45, 0, 0)
    assert h.drift() == pytest.approx(0.5)
    assert h.parts["latch"] == pytest.approx(20)
    for _ in range(40):
        h.add_switch(3.0, 0, 0)
    assert h.parts["latch"] == 25


def test_one_early_retry_cannot_crash_the_score():
    h = ToolHealth("extruder")
    h.firmware = {"switch_count": 3000, "retry_count": 1}
    for i in range(50):
        h.add_switch(0.33, 1 if i == 0 else 0, 0)
    assert h.retry_rate() < 4
    assert h.score > 85


def test_retry_rate_blends_with_firmware_prior():
    h = ToolHealth("extruder")
    h.firmware = {"switch_count": 1000, "retry_count": 0}
    for _ in range(PRIOR):
        h.add_switch(None, 1, 0)
    assert h.retry_rate() == pytest.approx(500)
    assert h.parts["retries"] == 40


def test_contact_drops_are_rated_per_printing_hour():
    h = ToolHealth("extruder")
    h.active_seconds = 2 * 3600
    for _ in range(4):
        h.add_glitch()
    assert h.glitch_rate() == pytest.approx(2)
    assert h.parts["contact"] == pytest.approx(20)


def test_wear_only_counts_after_seventy_percent():
    h = ToolHealth("extruder")
    h.firmware = {"switch_count": int(MAINTENANCE_THRESHOLD * 0.6), "last_maintenance_count": 0}
    h.refresh()
    assert h.parts["wear"] == 0
    h.firmware = {"switch_count": MAINTENANCE_THRESHOLD, "last_maintenance_count": 0}
    h.refresh()
    assert h.parts["wear"] == 15


def test_forecast_uses_maintenance_interval_when_stable():
    h = learned()
    h.firmware = {"switch_count": 20000, "last_maintenance_count": 0}
    f = h.forecast(switches_per_hour=200, share=0.5)
    assert f["reason"] == "maintenance"
    assert f["switches"] == MAINTENANCE_THRESHOLD - 20000
    assert f["hours"] == pytest.approx((MAINTENANCE_THRESHOLD - 20000) / 100, rel=0.01)


def test_forecast_follows_a_falling_trend():
    h = learned(0.3)
    h.firmware = {"switch_count": 1000, "last_maintenance_count": 0}
    for i in range(80):
        h.add_switch(0.3 + i * 0.003, 0, 0)
    f = h.forecast(switches_per_hour=200, share=0.5)
    assert f["reason"] == "trend"
    assert 0 < f["switches"] < 1000


def test_forecast_says_now_when_in_service():
    h = learned()
    h.firmware = {"switch_count": 1000, "retry_count": 0}
    for _ in range(100):
        h.add_switch(0.33, 1, 1)
    assert h.forecast(200, 0.5)["reason"] == "now"


def test_dump_and_restore_round_trip():
    h = learned(0.31)
    h.add_glitch()
    copy = ToolHealth("extruder")
    copy.restore(h.dump())
    assert copy.baseline == h.baseline
    assert copy.glitch_total == 1
    assert list(copy.history) == list(h.history)


def test_sample_keeps_ends_and_length():
    values = list(range(1000))
    out = sample(values, 72)
    assert len(out) == 72 and out[0] == 0 and out[-1] == 999
    assert sample([1, 2], 72) == [1, 2]
