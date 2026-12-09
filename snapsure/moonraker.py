import asyncio
import itertools
import json
import logging
import re
import time
from urllib.parse import quote

import aiohttp

from .model import TOOLS
from .preflight import Scanner

log = logging.getLogger("snapsure.moonraker")

WATCH = {
    "toolhead": ["extruder"],
    "print_stats": ["state", "filename", "print_duration"],
    "exception_manager": ["exceptions"],
    "webhooks": ["state"],
}


class Moonraker:
    def __init__(self, engine, host=None, port=7125, retry=3.0):
        self.engine = engine
        self.retry = retry
        self.ids = itertools.count(1)
        self.waiting = {}
        self.ws = None
        self.changed = asyncio.Event()
        self.target(host, port)

    def target(self, host, port=7125):
        self.host = host
        self.port = port
        self.base = f"http://{host}:{port}" if host else None
        self.url = f"ws://{host}:{port}/websocket" if host else None
        self.changed.set()
        if self.ws is not None and not self.ws.closed:
            asyncio.ensure_future(self.ws.close())

    @property
    def connected(self):
        return self.ws is not None and not self.ws.closed

    async def files(self):
        result = await self.call("server.files.list", {"root": "gcodes"})
        items = [f for f in result if str(f.get("path", "")).lower().endswith((".gcode", ".gco", ".g"))]
        return sorted(items, key=lambda f: f.get("modified", 0), reverse=True)

    async def plan(self, name):
        if not self.base:
            raise ConnectionError("Printer is not connected")
        scanner = Scanner()
        timeout = aiohttp.ClientTimeout(total=300, sock_read=30)
        async with aiohttp.ClientSession(timeout=timeout) as session, session.get(f"{self.base}/server/files/gcodes/{quote(name)}") as res:
            if res.status != 200:
                raise FileNotFoundError(f"The printer couldn't send {name}")
            async for line in res.content:
                scanner.feed(line)
        return scanner.plan(name)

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
                self.changed.clear()
                if not self.url:
                    await self.changed.wait()
                    continue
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
                if not self.changed.is_set():
                    try:
                        await asyncio.wait_for(self.changed.wait(), self.retry)
                    except asyncio.TimeoutError:
                        pass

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
