import asyncio
import json
import logging
from pathlib import Path

import aiohttp
from aiohttp import WSMsgType, web

from . import __version__
from .discover import discover
from .docksense import PORT as DOCK_PORT
from .engine import SERVICES
from .model import label
from .preflight import assess
from .settings import Settings, address

WEB = Path(__file__).parent / "web"
PUMP = web.AppKey("pump", asyncio.Task)
log = logging.getLogger("snapsure.server")

ACTIONS = {
    "resume": "SNAPSURE_SAFE_RESUME",
    "reset-maintenance": "RESET_EXTRUDER_MAINTENANCE_COUNT",
    "check": "SNAPSURE_CHECK",
}


class Hub:
    def __init__(self, engine, interval=0.5):
        self.engine = engine
        self.interval = interval
        self.sockets = set()
        self.dirty = asyncio.Event()
        engine.listeners.append(self.dirty.set)

    async def pump(self):
        while True:
            await self.dirty.wait()
            self.dirty.clear()
            if self.sockets:
                payload = json.dumps(self.engine.state())
                await asyncio.gather(*(ws.send_str(payload) for ws in list(self.sockets)), return_exceptions=True)
            await asyncio.sleep(self.interval)


def fail(message, status=409):
    return web.json_response({"ok": False, "error": message}, status=status)


def clean_plan(plan):
    tools = {}
    for name, used in dict(plan.get("tools", {})).items():
        if name in ("T1", "T2", "T3", "T4"):
            tools[name] = {"picks": max(0, int(used.get("picks", 0))), "uses": max(0, int(used.get("uses", 0)))}
    hours = plan.get("hours")
    return {
        "file": str(plan.get("file", ""))[:200],
        "swaps": max(0, int(plan.get("swaps", 0))),
        "hours": round(float(hours), 2) if hours is not None else None,
        "tools": tools,
    }


async def body_of(request):
    try:
        data = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise web.HTTPBadRequest(text="Send JSON") from None
    if not isinstance(data, dict):
        raise web.HTTPBadRequest(text="Send a JSON object")
    return data


def create_app(engine, printer=None, after_action=None, settings=None, notifier=None, finder=discover, docks=None):
    settings = settings or Settings()
    hub = Hub(engine)
    app = web.Application()
    tasks = set()
    engine.setup = printer is not None and not settings.printer

    def saved(name):
        if after_action:
            after_action(name)

    def background(coro):
        task = asyncio.ensure_future(coro)
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    async def check_print(name):
        try:
            plan = await printer.plan(name)
        except (OSError, aiohttp.ClientError, asyncio.TimeoutError) as err:
            log.info("Print check skipped for %s: %s", name, err)
            return
        engine.set_preflight(assess(plan, engine.state()))

    if printer is not None:
        engine.file_hooks.append(lambda name: background(check_print(name)))
    if notifier is not None:
        engine.alert_hooks.append(notifier)

    async def index(request):
        return web.FileResponse(WEB / "index.html")

    async def state(request):
        return web.json_response(engine.state())

    async def live(request):
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        hub.sockets.add(ws)
        await ws.send_str(json.dumps(engine.state()))
        try:
            async for msg in ws:
                if msg.type == WSMsgType.ERROR:
                    break
        finally:
            hub.sockets.discard(ws)
        return ws

    async def action(request):
        name = request.match_info["name"]
        if name not in ACTIONS:
            raise web.HTTPNotFound()
        if printer is None or not engine.connected:
            return fail("No printer connected")
        if name == "resume" and not engine.recovery()["ready"]:
            return fail("Toolheads are not all seated yet")
        try:
            await printer.gcode(ACTIONS[name])
        except Exception as err:
            return fail(str(err), 502)
        if name == "reset-maintenance":
            engine.reset_maintenance()
        saved(name)
        return web.json_response({"ok": True})

    def settings_view():
        return dict(settings.data, version=__version__, connected=engine.connected, live=printer is not None)

    async def get_settings(request):
        return web.json_response(settings_view())

    async def put_settings(request):
        body = await body_of(request)
        before, hub_before = settings.printer, settings.docksense
        try:
            settings.update(body)
        except ValueError as err:
            return fail(str(err), 400)
        settings.save()
        engine.name = settings.data["name"]
        if printer is not None and settings.printer != before:
            printer.target(*address(settings.printer, 7125) if settings.printer else (None,))
        if docks is not None and settings.docksense != hub_before:
            docks.target(*address(settings.docksense, DOCK_PORT) if settings.docksense else (None,))
        engine.setup = printer is not None and not settings.printer
        engine._emit()
        return web.json_response({"ok": True, "settings": settings_view()})

    async def test_alert(request):
        if notifier is None:
            return fail("Alerts are not available in the demo")
        try:
            await notifier.send("SnapSure alerts are on", f"You'll hear from {engine.name} here when a toolhead needs care.", "ok")
        except ValueError as err:
            return fail(str(err), 400)
        except ConnectionError as err:
            return fail(str(err), 502)
        return web.json_response({"ok": True})

    async def find(request):
        return web.json_response({"printers": await finder()})

    async def files(request):
        if printer is None or not engine.connected:
            return fail("No printer connected")
        try:
            items = await printer.files()
        except Exception as err:
            return fail(str(err), 502)
        return web.json_response(
            {"files": [{"name": f["path"], "size": f.get("size", 0), "modified": f.get("modified", 0)} for f in items[:50]]}
        )

    async def check(request):
        body = await body_of(request)
        if isinstance(body.get("plan"), dict):
            try:
                plan = clean_plan(body["plan"])
            except (TypeError, ValueError, AttributeError):
                return fail("That print plan isn't valid", 400)
        elif isinstance(body.get("file"), str):
            if printer is None or not engine.connected:
                return fail("No printer connected")
            try:
                plan = await printer.plan(body["file"])
            except FileNotFoundError as err:
                return fail(str(err), 404)
            except (OSError, aiohttp.ClientError, asyncio.TimeoutError) as err:
                return fail(f"Couldn't read the file from the printer: {err}", 502)
        else:
            return fail("Send a file name or a print plan", 400)
        return web.json_response(assess(plan, engine.state()))

    async def service(request):
        body = await body_of(request)
        tools = {label(t): t for t in engine.tools if t in engine.tracker.status}
        tool, kind = tools.get(body.get("tool")), body.get("kind")
        if tool is None or kind not in SERVICES:
            return fail("Choose a toolhead and what you did", 400)
        entry = engine.log_service(tool, kind)
        saved("service")
        return web.json_response({"ok": True, "entry": entry})

    async def start(app):
        app[PUMP] = asyncio.create_task(hub.pump())

    async def stop(app):
        app[PUMP].cancel()
        for task in list(tasks):
            task.cancel()

    async def close(app):
        await asyncio.gather(*(ws.close() for ws in list(hub.sockets)), return_exceptions=True)

    app.router.add_get("/", index)
    app.router.add_get("/api/state", state)
    app.router.add_get("/api/live", live)
    app.router.add_post("/api/actions/{name}", action)
    app.router.add_get("/api/settings", get_settings)
    app.router.add_put("/api/settings", put_settings)
    app.router.add_post("/api/alerts/test", test_alert)
    app.router.add_get("/api/discover", find)
    app.router.add_get("/api/files", files)
    app.router.add_post("/api/check", check)
    app.router.add_post("/api/services", service)
    app.router.add_static("/", WEB, show_index=False)
    app.on_startup.append(start)
    app.on_shutdown.append(close)
    app.on_cleanup.append(stop)
    return app
