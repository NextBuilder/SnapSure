import pytest
from aiohttp.test_utils import TestClient, TestServer

from snapsure.server import create_app
from snapsure.settings import Settings
from snapsure.twin import PARKED

from .conftest import play


class FakePrinter:
    def __init__(self, error=None):
        self.sent = []
        self.error = error
        self.targets = []

    def target(self, host, port=7125):
        self.targets.append((host, port))

    async def files(self):
        return [{"path": "dragon.gcode", "size": 2048, "modified": 1.0}]

    async def plan(self, name):
        if name != "dragon.gcode":
            raise FileNotFoundError(f"The printer couldn't send {name}")
        return {"file": name, "swaps": 3000, "hours": 20.0, "tools": {"T2": {"picks": 1500, "uses": 3000}}}

    async def gcode(self, script):
        if self.error:
            raise RuntimeError(self.error)
        self.sent.append(script)
        return "ok"


async def client(engine, printer=None, saved=None, **kwargs):
    engine.connected = printer is not None
    app = create_app(engine, printer, after_action=(saved.append if saved is not None else None), **kwargs)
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


async def test_check_a_plan_from_the_browser(story):
    engine, _, _ = story
    c = await client(engine)
    try:
        plan = {"file": "x.gcode", "swaps": "10", "hours": 1, "tools": {"T1": {"picks": 5, "uses": 10}, "T9": {"picks": 1, "uses": 1}}}
        r = await c.post("/api/check", json={"plan": plan})
        body = await r.json()
        assert r.status == 200 and body["swaps"] == 10 and body["verdict"] == "ready"
        assert [t["status"] for t in body["tools"]] == ["ok", "unused", "unused", "unused"]
        assert (await c.post("/api/check", json={"plan": {"swaps": "lots"}})).status == 400
        assert (await c.post("/api/check", json={})).status == 400
        assert (await c.post("/api/check", data="not json")).status == 400
        assert (await c.post("/api/check", json={"file": "dragon.gcode"})).status == 409
    finally:
        await c.close()


async def test_check_a_file_on_the_printer(story):
    engine, _, _ = story
    c = await client(engine, FakePrinter())
    try:
        files = await (await c.get("/api/files")).json()
        assert files["files"][0]["name"] == "dragon.gcode"
        r = await c.post("/api/check", json={"file": "dragon.gcode"})
        body = await r.json()
        assert body["verdict"] == "fix" and body["tools"][1]["status"] == "service"
        assert (await c.post("/api/check", json={"file": "missing.gcode"})).status == 404
    finally:
        await c.close()


async def test_log_maintenance(story):
    engine, _, _ = story
    saved = []
    c = await client(engine, saved=saved)
    try:
        r = await c.post("/api/services", json={"tool": "T2", "kind": "latch"})
        body = await r.json()
        assert r.status == 200 and body["entry"]["status"] == "verifying"
        assert saved == ["service"]
        state = await (await c.get("/api/state")).json()
        assert state["services"][0]["tool"] == "T2"
        assert (await c.post("/api/services", json={"tool": "T9", "kind": "latch"})).status == 400
        assert (await c.post("/api/services", json={"tool": "T2", "kind": "polish"})).status == 400
    finally:
        await c.close()


async def test_settings_change_the_printer_and_name(story, tmp_path):
    engine, _, _ = story
    printer = FakePrinter()
    settings = Settings(tmp_path / "settings.json")
    c = await client(engine, printer, settings=settings)
    try:
        first = await (await c.get("/api/settings")).json()
        assert first["printer"] == "" and first["live"] and "version" in first
        assert (await (await c.get("/api/state")).json())["setup"] is True
        r = await c.put("/api/settings", json={"printer": "192.168.1.77", "name": "Desk U1"})
        assert r.status == 200
        assert printer.targets == [("192.168.1.77", 7125)]
        state = await (await c.get("/api/state")).json()
        assert state["setup"] is False and state["name"] == "Desk U1"
        assert (tmp_path / "settings.json").exists()
        bad = await c.put("/api/settings", json={"printer": "not an address!"})
        assert bad.status == 400 and "IP address" in (await bad.json())["error"]
        assert settings.printer == "192.168.1.77"
    finally:
        await c.close()


async def test_discover_and_test_alert_without_a_notifier(story):
    engine, _, _ = story

    async def finder():
        return [{"address": "192.168.1.50", "name": "u1", "state": "ready"}]

    c = await client(engine, finder=finder)
    try:
        found = await (await c.get("/api/discover")).json()
        assert found["printers"][0]["address"] == "192.168.1.50"
        assert (await c.post("/api/alerts/test")).status == 409
    finally:
        await c.close()
