import asyncio
import json

from aiohttp import WSMsgType, web

from .twin import Simulator

SIM = web.AppKey("sim", asyncio.Task)


class TwinPrinter:
    def __init__(self, scenario="story", speed=20.0, seed=7, loop=True, swaps=None):
        self.scenario = scenario
        self.speed = speed
        self.seed = seed
        self.loop = loop
        self.swaps = swaps
        self.sim = Simulator(scenario, seed, swaps)
        self.sockets = set()

    def objects(self):
        return list(self.sim.status)

    async def broadcast(self, diff, eventtime):
        message = json.dumps({"jsonrpc": "2.0", "method": "notify_status_update", "params": [diff, eventtime]})
        await asyncio.gather(*(ws.send_str(message) for ws in list(self.sockets)), return_exceptions=True)

    async def run(self):
        while True:
            last = self.sim.t
            for diff, t in self.sim.steps():
                if diff is None:
                    await asyncio.sleep(0.5)
                    continue
                await asyncio.sleep(min(2.0, max(0.0, t - last) / self.speed))
                last = t
                await self.broadcast(diff, t)
            if not self.loop:
                return
            await asyncio.sleep(5)
            self.seed += 1
            status = self.sim.status
            self.sim = Simulator(self.scenario, self.seed, self.swaps)
            self.sim.t = last + 60
            for name in self.sim.status:
                if name.startswith("extruder"):
                    for key in ("switch_count", "retry_count", "error_count", "last_maintenance_count"):
                        self.sim.status[name][key] = status[name][key]
            await self.broadcast(self.sim.initial(), self.sim.t)

    def handle(self, method, params):
        if method == "server.info":
            return {"klippy_connected": True, "klippy_state": "ready", "moonraker_version": "snapsure-twin"}
        if method == "printer.info":
            return {"state": "ready", "hostname": "u1-digital-twin", "software_version": "twin"}
        if method == "printer.objects.list":
            return {"objects": self.objects()}
        if method in ("printer.objects.subscribe", "printer.objects.query"):
            wanted = params.get("objects", {})
            status = {k: v for k, v in self.sim.initial().items() if k in wanted}
            return {"eventtime": self.sim.t, "status": status}
        if method == "printer.gcode.script":
            script = params.get("script", "").strip().upper()
            if script.startswith(("SNAPSURE_SAFE_RESUME", "RESUME")):
                self.sim.recover()
            elif script.startswith("RESET_EXTRUDER_MAINTENANCE_COUNT"):
                self.sim.reset_maintenance()
            return "ok"
        raise KeyError(method)

    async def websocket(self, request):
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        self.sockets.add(ws)
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                data = json.loads(msg.data)
                reply = {"jsonrpc": "2.0", "id": data.get("id")}
                try:
                    reply["result"] = self.handle(data.get("method"), data.get("params") or {})
                except KeyError:
                    reply["error"] = {"code": -32601, "message": f"Method not found: {data.get('method')}"}
                await ws.send_json(reply)
        finally:
            self.sockets.discard(ws)
        return ws


def create_twin(printer):
    app = web.Application()
    app.router.add_get("/websocket", printer.websocket)

    async def start(app):
        app[SIM] = asyncio.create_task(printer.run())

    async def stop(app):
        app[SIM].cancel()

    async def close(app):
        await asyncio.gather(*(ws.close() for ws in list(printer.sockets)), return_exceptions=True)

    app.on_startup.append(start)
    app.on_shutdown.append(close)
    app.on_cleanup.append(stop)
    return app
