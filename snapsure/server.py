import asyncio
import json
from pathlib import Path

from aiohttp import WSMsgType, web

WEB = Path(__file__).parent / "web"
PUMP = web.AppKey("pump", asyncio.Task)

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


def create_app(engine, printer=None, after_action=None):
    hub = Hub(engine)
    app = web.Application()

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
        if printer is None:
            return web.json_response({"ok": False, "error": "No printer connected"}, status=409)
        if name == "resume" and not engine.recovery()["ready"]:
            return web.json_response({"ok": False, "error": "Toolheads are not all seated yet"}, status=409)
        try:
            await printer.gcode(ACTIONS[name])
        except Exception as err:
            return web.json_response({"ok": False, "error": str(err)}, status=502)
        if name == "reset-maintenance":
            engine.reset_maintenance()
        if after_action:
            after_action(name)
        return web.json_response({"ok": True})

    async def start(app):
        app[PUMP] = asyncio.create_task(hub.pump())

    async def stop(app):
        app[PUMP].cancel()

    async def close(app):
        await asyncio.gather(*(ws.close() for ws in list(hub.sockets)), return_exceptions=True)

    app.router.add_get("/", index)
    app.router.add_get("/api/state", state)
    app.router.add_get("/api/live", live)
    app.router.add_post("/api/actions/{name}", action)
    app.router.add_static("/", WEB, show_index=False)
    app.on_startup.append(start)
    app.on_shutdown.append(close)
    app.on_cleanup.append(stop)
    return app
