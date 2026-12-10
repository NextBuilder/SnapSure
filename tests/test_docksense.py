import asyncio
import socket

import pytest
from aiohttp import web

from snapsure.docksense import Docks, DockSenseLink
from snapsure.engine import Engine
from snapsure.record import record
from snapsure.settings import Settings
from snapsure.twin import DockTwin, Simulator
from snapsure.twin_server import TwinPrinter, create_dock_twin


def park(docks, dock, field, ms=180.0):
    return docks.ingest({"type": "event", "dock": dock, "kind": "park", "ms": ms, "b": field})


def test_docks_learn_a_baseline_before_scoring():
    docks = Docks()
    docks.ingest({"type": "hello", "device": "docksense-hub", "firmware": "1.0.0"})
    for _ in range(4):
        park(docks, 1, 40.0)
    view = docks.state()["docks"][0]
    assert view["learning"] and view["seat"] is None
    park(docks, 1, 40.0)
    view = docks.state()["docks"][0]
    assert not view["learning"] and view["seat"] == 100.0 and view["grade"] == "healthy"
    assert docks.state()["firmware"] == "1.0.0"


def test_shallow_seating_is_flagged_once_and_cleared():
    docks = Docks()
    for _ in range(10):
        park(docks, 2, 40.0)
    notes = []
    for _ in range(4):
        notes += park(docks, 2, 34.0)
    assert [n[0] for n in notes] == ["care"]
    assert docks.state()["docks"][1]["grade"] == "service"
    finding = docks.findings()[0]
    assert finding["kind"] == "seating" and finding["tools"] == ["T2"] and finding["severity"] == "critical"
    notes = park(docks, 2, 40.0)
    assert notes and notes[0][0] == "seated"


def test_slow_parking_is_a_warning():
    docks = Docks()
    for _ in range(10):
        park(docks, 3, 40.0, 180.0)
    for _ in range(5):
        park(docks, 3, 40.0, 320.0)
    assert docks.state()["docks"][2]["grade"] == "watch"
    assert docks.findings()[0]["kind"] == "parking"


def test_unknown_docks_and_messages_are_ignored():
    docks = Docks()
    assert docks.ingest({"type": "event", "dock": 9, "kind": "park", "b": 40}) == []
    assert docks.ingest({"type": "nonsense"}) == []
    assert docks.state() is None


def test_engine_alerts_and_persists_dock_baselines(tmp_path):
    engine = Engine()
    for _ in range(8):
        engine.dock_message({"type": "event", "dock": 2, "kind": "park", "ms": 180, "b": 40.0})
    for _ in range(3):
        engine.dock_message({"type": "event", "dock": 2, "kind": "park", "ms": 180, "b": 33.0})
    assert engine.alerts[0]["title"] == "T2 sits shallow on its dock"
    path = tmp_path / "state.json"
    engine.save(path)
    fresh = Engine()
    fresh.restore(path)
    assert fresh.docks.docks["extruder1"].reference == 40.0


def test_twin_reports_a_park_for_every_docking():
    sim = Simulator("healthy", seed=3, swaps=20)
    twin = DockTwin(sim)
    parks = picks = 0
    for diff, t in sim.steps():
        for message in twin.observe(diff, t):
            parks += message.get("kind") == "park"
            picks += message.get("kind") == "pick"
    assert parks >= 20 and picks >= 20


def test_story_demo_shows_t2_sinking_on_its_dock():
    frames = record()["frames"]
    before = next(f for f in frames if f["printer"]["swaps"] >= 600)["docksense"]["docks"][1]
    worst = min(f["docksense"]["docks"][1]["seat"] or 100 for f in frames)
    last = frames[-1]["docksense"]["docks"][1]
    assert before["seat"] > 98 and worst < 90 and last["seat"] > 98
    assert any(f["kind"] == "seating" for frame in frames for f in frame["findings"])


def test_settings_accept_a_hub_address():
    settings = Settings()
    settings.update({"docksense": "docksense.local"})
    assert settings.docksense == "docksense.local"
    with pytest.raises(ValueError):
        settings.update({"docksense": "not a host!"})


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def test_link_streams_the_dock_twin_into_the_engine():
    printer = TwinPrinter("healthy", speed=500, swaps=30, loop=False)
    runner = web.AppRunner(create_dock_twin(printer))
    await runner.setup()
    port = free_port()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    engine = Engine()
    link = DockSenseLink(engine, "127.0.0.1", port)
    task = asyncio.create_task(link.run())
    sim = asyncio.create_task(printer.run())
    try:
        for _ in range(100):
            state = engine.state()["docksense"]
            if state and state["connected"] and any(d["parks"] for d in state["docks"]):
                break
            await asyncio.sleep(0.05)
        state = engine.state()["docksense"]
        assert state["connected"] and state["source"] == "docksense-twin"
        assert any(d["parks"] for d in state["docks"])
    finally:
        for t in (task, sim):
            t.cancel()
        await runner.cleanup()
