import pytest
from aiohttp.test_utils import TestClient, TestServer

from snapsure.server import create_app
from snapsure.twin import PARKED

from .conftest import play


class FakePrinter:
    def __init__(self, error=None):
        self.sent = []
        self.error = error

    async def gcode(self, script):
        if self.error:
            raise RuntimeError(self.error)
        self.sent.append(script)
        return "ok"


async def client(engine, printer=None, saved=None):
    app = create_app(engine, printer, after_action=(saved.append if saved is not None else None))
    c = TestClient(TestServer(app))
    await c.start_server()
    return c


async def test_state_and_app_are_served(story):
    engine, _, _ = story
    c = await client(engine)
    try:
        state = await (await c.get("/api/state")).json()
        assert [t["id"] for t in state["tools"]] == ["T1", "T2", "T3", "T4"]
        assert {"printer", "overall", "findings", "timeline", "recovery"} <= set(state)
        page = await c.get("/")
        assert page.status == 200 and "SnapSure" in await page.text()
        for asset in ("/assets/u1-printer.webp", "/assets/u1-toolhead.webp", "/demo.json"):
            assert (await c.get(asset)).status == 200
    finally:
        await c.close()


async def test_live_socket_sends_state(story):
    engine, _, _ = story
    c = await client(engine)
    try:
        ws = await c.ws_connect("/api/live")
        first = await ws.receive_json(timeout=5)
        assert first["printer"]["swaps"] == engine.swaps
        await ws.close()
    finally:
        await c.close()


async def test_actions_need_a_printer(story):
    engine, _, _ = story
    c = await client(engine)
    try:
        r = await c.post("/api/actions/check")
        assert r.status == 409
        assert (await c.post("/api/actions/explode")).status == 404
    finally:
        await c.close()


async def test_resume_is_refused_until_every_toolhead_is_seated(paused):
    engine, sim, _ = paused
    printer = FakePrinter()
    c = await client(engine, printer)
    try:
        assert engine.recovery()["needed"] and not engine.recovery()["ready"]
        r = await c.post("/api/actions/resume")
        assert r.status == 409 and printer.sent == []
        engine.update({sim.failed: dict(PARKED)}, sim.t + 30)
        assert engine.recovery()["ready"]
        r = await c.post("/api/actions/resume")
        assert r.status == 200 and printer.sent == ["SNAPSURE_SAFE_RESUME"]
    finally:
        await c.close()


async def test_maintenance_reset_clears_signals_and_saves(story):
    engine, _, _ = story
    engine.signals["extruder2"]["pogo"] = 3
    printer, saved = FakePrinter(), []
    c = await client(engine, printer, saved)
    try:
        r = await c.post("/api/actions/reset-maintenance")
        assert r.status == 200
        assert printer.sent == ["RESET_EXTRUDER_MAINTENANCE_COUNT"]
        assert "pogo" not in engine.signals["extruder2"]
        assert saved == ["reset-maintenance"]
    finally:
        await c.close()


async def test_printer_errors_are_reported(story):
    engine, _, _ = story
    c = await client(engine, FakePrinter(error="Klippy not ready"))
    try:
        r = await c.post("/api/actions/check")
        body = await r.json()
        assert r.status == 502 and body == {"ok": False, "error": "Klippy not ready"}
    finally:
        await c.close()


@pytest.mark.parametrize("scenario", ["healthy", "story"])
async def test_state_is_json_safe_for_every_scenario(scenario):
    engine, _, _ = play(scenario, swaps=200)
    c = await client(engine)
    try:
        assert (await c.get("/api/state")).status == 200
    finally:
        await c.close()
