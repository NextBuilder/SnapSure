import asyncio
import json
import logging
import statistics
from collections import deque

import aiohttp

from .diagnose import finding
from .model import TOOLS, label

log = logging.getLogger("snapsure.docksense")

PORT = 80
LEARN = 5
REFERENCE = 20
HEALTHY_SEAT = 95
SERVICE_SEAT = 88
SLOW_PARK = 1.5
SHALLOW_RUN = 3


class Dock:
    def __init__(self, tool):
        self.tool = tool
        self.ok = False
        self.state = "unknown"
        self.field = None
        self.refs = []
        self.seats = deque(maxlen=60)
        self.parks = deque(maxlen=60)
        self.picks = deque(maxlen=60)
        self.first = []
        self.shallow = 0
        self.flagged = False

    @property
    def reference(self):
        return statistics.median(self.refs) if len(self.refs) >= LEARN else None

    def seat(self, field):
        ref = self.reference
        return None if ref is None or field is None else round(min(110.0, 100.0 * field / ref), 1)

    def park(self, field, ms):
        if len(self.refs) < REFERENCE:
            self.refs.append(field)
        seat = self.seat(field)
        self.parks.append(round(ms, 1))
        if len(self.first) < REFERENCE:
            self.first.append(round(ms, 1))
        if seat is not None:
            self.seats.append(seat)
            self.shallow = self.shallow + 1 if seat < SERVICE_SEAT else 0
        return seat

    def baseline_ms(self):
        return statistics.median(self.first) if len(self.first) >= LEARN else None

    def grade(self):
        if not self.seats:
            return "healthy"
        recent = statistics.median(list(self.seats)[-5:])
        base, last = self.baseline_ms(), statistics.median(list(self.parks)[-5:])
        if self.shallow >= SHALLOW_RUN or recent < SERVICE_SEAT:
            return "service"
        if recent < HEALTHY_SEAT or (base and last > SLOW_PARK * base):
            return "watch"
        return "healthy"

    def view(self):
        parks, picks = list(self.parks), list(self.picks)
        seat = self.seats[-1] if self.seats else None
        live = self.seat(self.field) if self.state == "docked" else None
        return {
            "id": label(self.tool),
            "ok": self.ok,
            "state": self.state,
            "field_mT": None if self.field is None else round(self.field, 1),
            "seat": live if live is not None else seat,
            "learning": self.reference is None,
            "park_ms": parks[-1] if parks else None,
            "pick_ms": picks[-1] if picks else None,
            "park_ms_typical": round(statistics.median(parks[-20:])) if parks else None,
            "park_ms_baseline": None if self.baseline_ms() is None else round(self.baseline_ms()),
            "seat_trend": list(self.seats)[-30:],
            "parks": len(parks),
            "grade": self.grade(),
        }

    def dump(self):
        return {"refs": self.refs, "first": self.first}

    def restore(self, data):
        self.refs = list(data.get("refs", []))[:REFERENCE]
        self.first = list(data.get("first", []))[:REFERENCE]


class Docks:
    def __init__(self, tools=TOOLS):
        self.docks = {t: Dock(t) for t in tools}
        self.order = list(tools)
        self.seen = False
        self.connected = False
        self.firmware = None
        self.source = None

    def _dock(self, number):
        try:
            return self.docks[self.order[int(number) - 1]]
        except (ValueError, TypeError, IndexError):
            return None

    def ingest(self, msg):
        kind = msg.get("type")
        notes = []
        if kind == "hello":
            self.seen = True
            self.firmware = msg.get("firmware")
            self.source = msg.get("device", "docksense-hub")
        elif kind == "sample":
            self.seen = True
            for entry in msg.get("docks", []):
                d = self._dock(entry.get("dock"))
                if d is None:
                    continue
                d.ok = bool(entry.get("ok", True))
                d.field = entry.get("b")
                d.state = entry.get("state", d.state)
        elif kind == "event":
            d = self._dock(msg.get("dock"))
            if d is None:
                return notes
            self.seen = True
            if msg.get("kind") == "park":
                d.state, d.field = "docked", msg.get("b")
                seat = d.park(float(msg.get("b", 0.0)), float(msg.get("ms", 0.0)))
                notes += self._check(d, seat)
            elif msg.get("kind") == "pick":
                d.state = "empty"
                d.picks.append(round(float(msg.get("ms", 0.0)), 1))
        return notes

    def _check(self, d, seat):
        if seat is None:
            return []
        if d.shallow >= SHALLOW_RUN and not d.flagged:
            d.flagged = True
            alert = f"Measured {seat:.0f}% seated by DockSense. Check the dock for debris and clean the steel balls."
            return [("care", d.tool, "warn", f"Sits shallow on its dock, {seat:.0f}% seated", alert)]
        if d.flagged and seat >= HEALTHY_SEAT:
            d.flagged = False
            return [("seated", d.tool, "ok", f"Seats fully on its dock again, {seat:.0f}%", None)]
        return []

    def findings(self):
        out = []
        for d in self.docks.values():
            if d.grade() == "healthy" or not d.seats:
                continue
            recent = statistics.median(list(d.seats)[-5:])
            if recent < HEALTHY_SEAT:
                sev = "critical" if d.grade() == "service" else "warning"
                evidence = f"Seated {recent:.0f}% on its dock over the last parks, measured by DockSense"
                out.append(finding("seating", [d.tool], sev, evidence))
            else:
                base, last = d.baseline_ms(), statistics.median(list(d.parks)[-5:])
                out.append(finding("parking", [d.tool], "warning", f"Parks in {last:.0f} ms against a baseline of {base:.0f} ms"))
        return out

    def state(self):
        if not self.seen:
            return None
        return {
            "connected": self.connected,
            "firmware": self.firmware,
            "source": self.source,
            "docks": [self.docks[t].view() for t in self.order],
        }

    def dump(self):
        return {t: d.dump() for t, d in self.docks.items()}

    def restore(self, data):
        for t, d in (data or {}).items():
            if t in self.docks:
                self.docks[t].restore(d)


class DockSenseLink:
    def __init__(self, engine, host=None, port=PORT, retry=3.0):
        self.engine = engine
        self.retry = retry
        self.changed = asyncio.Event()
        self.ws = None
        self.target(host, port)

    def target(self, host, port=PORT):
        self.url = f"ws://{host}:{port}/ws" if host else None
        self.changed.set()
        if self.ws is not None and not self.ws.closed:
            asyncio.ensure_future(self.ws.close())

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
                        self.engine.dock_link(True)
                        async for msg in ws:
                            if msg.type == aiohttp.WSMsgType.TEXT:
                                self.engine.dock_message(json.loads(msg.data))
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError, json.JSONDecodeError) as err:
                    log.warning("DockSense at %s: %s", self.url, err)
                finally:
                    self.ws = None
                    self.engine.dock_link(False)
                if not self.changed.is_set():
                    try:
                        await asyncio.wait_for(self.changed.wait(), self.retry)
                    except asyncio.TimeoutError:
                        pass
