import asyncio
import itertools
import json
import logging
import re
import time

import aiohttp

from .model import TOOLS

log = logging.getLogger("snapsure.moonraker")

WATCH = {
    "toolhead": ["extruder"],
    "print_stats": ["state", "filename", "print_duration"],
    "exception_manager": ["exceptions"],
    "webhooks": ["state"],
}


class Moonraker:
    def __init__(self, engine, host, port=7125, retry=3.0):
        self.engine = engine
        self.url = f"ws://{host}:{port}/websocket"
        self.retry = retry
        self.ids = itertools.count(1)
        self.waiting = {}
        self.ws = None

    async def call(self, method, params=None, timeout=10.0):
        if self.ws is None or self.ws.closed:
            raise ConnectionError("Printer is not connected")
        rid = next(self.ids)
        future = asyncio.get_running_loop().create_future()
        self.waiting[rid] = future
        await self.ws.send_json({"jsonrpc": "2.0", "method": method, "params": params or {}, "id": rid})
        try:
            return await asyncio.wait_for(future, timeout)
        finally:
            self.waiting.pop(rid, None)

    async def gcode(self, script):
        return await self.call("printer.gcode.script", {"script": script}, timeout=120.0)

    async def run(self):
        async with aiohttp.ClientSession() as session:
            while True:
                try:
                    async with session.ws_connect(self.url, heartbeat=20) as ws:
                        self.ws = ws
                        reader = asyncio.create_task(self._read(ws))
                        await self._subscribe()
                        await reader
                except (aiohttp.ClientError, ConnectionError, asyncio.TimeoutError, OSError) as err:
                    log.warning("Connection to %s failed: %s", self.url, err)
                finally:
                    self.ws = None
                    self._set_connected(False)
                await asyncio.sleep(self.retry)

    async def _subscribe(self):
        listing = await self.call("printer.objects.list")
        names = listing.get("objects", [])
        tools = [n for n in names if re.fullmatch(r"extruder\d?", n) and n in TOOLS]
        objects = {n: None for n in tools}
        objects.update({k: v for k, v in WATCH.items() if k in names})
        result = await self.call("printer.objects.subscribe", {"objects": objects})
        self.engine.offset = time.time() - result.get("eventtime", 0.0)
        self.engine.load(result.get("status", {}), result.get("eventtime", 0.0))
        self._set_connected(True)
        log.info("Subscribed to %s", ", ".join(objects))

    def _set_connected(self, value):
        if self.engine.connected != value:
            self.engine.connected = value
            self.engine._emit()

    async def _read(self, ws):
        async for msg in ws:
            if msg.type != aiohttp.WSMsgType.TEXT:
                continue
            data = json.loads(msg.data)
            if "id" in data and data["id"] in self.waiting:
                future = self.waiting[data["id"]]
                if not future.done():
                    if "error" in data:
                        future.set_exception(RuntimeError(data["error"].get("message", "Moonraker error")))
                    else:
                        future.set_result(data.get("result"))
            elif data.get("method") == "notify_status_update":
                diff, eventtime = data["params"][0], data["params"][1]
                self.engine.update(diff, eventtime)
            elif data.get("method") == "notify_klippy_ready":
                asyncio.create_task(self._subscribe())
