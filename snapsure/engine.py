import json
import os
from collections import deque

from .diagnose import ORDER, diagnose
from .docksense import Docks
from .health import ToolHealth
from .model import HEALTHY, TOOLS, grade, grip, label, sticky
from .preflight import headline
from .tracker import Fault, Glitch, Switch, Tracker


def contact_text(n):
    return "Lost carriage contact" if n == 1 else f"Lost carriage contact {n} times within an hour"


FIRMWARE_KEYS = ("switch_count", "retry_count", "error_count", "last_maintenance_count")
SERVICES = {
    "contacts": "Cleaned the pogo pins and contacts",
    "latch": "Cleaned and greased the latch",
    "full": "Full service",
    "reseat": "Reseated the toolhead",
}
VERIFY = 25
WORDS = {"healthy": "is back to healthy", "watch": "needs watching", "service": "needs service"}


class Engine:
    def __init__(self, name="Snapmaker U1", tools=TOOLS, mode="live"):
        self.name = name
        self.tools = tools
        self.mode = mode
        self.tracker = Tracker(tools)
        self.health = {t: ToolHealth(t) for t in tools}
        self.signals = {t: {} for t in tools}
        self.involved = dict.fromkeys(tools, 0)
        self.timeline = deque(maxlen=150)
        self.connected = False
        self.now = 0.0
        self.offset = 0.0
        self.swaps = 0
        self.fault = None
        self.marks = {}
        self.listeners = []
        self.services = deque(maxlen=100)
        self.alerts = deque(maxlen=20)
        self.alert_hooks = []
        self.file_hooks = []
        self.alert_count = 0
        self.preflight = None
        self.file = None
        self.setup = False
        self.docks = Docks(tools)

    def load(self, status, t):
        self.tracker.load(status, t)
        self.now = t
        self._sync()
        self._watch_file()
        self._emit()

    def update(self, diff, t):
        self.now = t
        events = self.tracker.update(diff, t)
        self._sync()
        for event in events:
            self._apply(event)
        if "print_stats" in diff:
            self._watch_file()
        if events or "print_stats" in diff or any(k in diff for k in self.tools):
            self._emit()
        return events

    def _watch_file(self):
        name = self.tracker.field("print_stats", "filename", "")
        if name and name != self.file:
            self.file = name
            for hook in list(self.file_hooks):
                hook(name)

    def alert(self, at, kind, tool, title, text, level):
        self.alert_count += 1
        entry = {
            "id": self.alert_count,
            "t": round(at + self.offset, 2),
            "kind": kind,
            "tool": label(tool) if tool else None,
            "title": title,
            "text": text,
            "level": level,
        }
        self.alerts.appendleft(entry)
        for hook in list(self.alert_hooks):
            hook(entry)

    def set_preflight(self, result):
        self.preflight = dict(result, at=round(self.now + self.offset, 2))
        level = {"ready": "ok", "watch": "warn", "fix": "error"}[result["verdict"]]
        self.note(self.now, None, level, f"Print check: {headline(result)}")
        if result["verdict"] != "ready":
            self.alert(self.now, "check", None, "Print check", headline(result), level)
        self._emit()

    def log_service(self, tool, kind):
        h = self.health[tool]
        before = round(h.score)
        h.serviced(kind)
        if kind in ("contacts", "full"):
            self.signals[tool].pop("pogo", None)
        if kind == "full":
            self.signals[tool].pop("collision", None)
        entry = {
            "at": round(self.now + self.offset, 2),
            "tool": label(tool),
            "kind": kind,
            "text": SERVICES[kind],
            "before": before,
            "after": None,
            "status": "verifying",
            "mark": h.switches,
            "progress": 0,
        }
        self.services.appendleft(entry)
        self.note(self.now, tool, "info", f"{SERVICES[kind]}, health was {before}")
        self._milestones(tool, h, self.now)
        self._emit()
        return entry

    def _verify(self, t, h, at):
        for e in self.services:
            if e["tool"] != label(t) or e["status"] != "verifying":
                continue
            e["progress"] = min(VERIFY, h.switches - e["mark"])
            if e["progress"] < VERIFY:
                continue
            e["after"] = round(h.score)
            if h.score >= HEALTHY:
                e["status"] = "fixed"
                self.note(at, t, "ok", f"Fix confirmed: health {e['before']} → {e['after']}")
                self.alert(at, "fixed", t, f"{label(t)} is fixed", f"{e['text']} worked. Health {e['before']} → {e['after']}.", "ok")
            else:
                e["status"] = "persists"
                self.note(at, t, "warn", f"Still below healthy after: {e['text'].lower()}")
                self.alert(
                    at,
                    "care",
                    t,
                    f"{label(t)} still needs care",
                    f"Health {e['after']}/100 after: {e['text'].lower()}. Try the next fix.",
                    "warn",
                )

    def dock_message(self, msg):
        for kind, tool, level, text, detail in self.docks.ingest(msg):
            self.note(self.now, tool, level, text)
            if kind == "care":
                self.alert(self.now, "care", tool, f"{label(tool)} sits shallow on its dock", detail, "warn")
        self._emit()

    def dock_link(self, connected):
        if self.docks.connected != connected:
            self.docks.connected = connected
            self._emit()

    def _emit(self):
        for listener in list(self.listeners):
            listener()

    def _sync(self):
        for t in self.tools:
            status = self.tracker.status.get(t, {})
            h = self.health[t]
            h.firmware = {k: status[k] for k in FIRMWARE_KEYS if k in status}
            h.active_seconds = self.tracker.active_seconds.get(t, 0.0)
            self.signals[t]["detached"] = status.get("state") == "UNKNOWN" and grip(status) == "detached"

    def note(self, t, tool, level, text, key=None):
        entry = {"t": round(t + self.offset, 2), "tool": label(tool) if tool else None, "level": level, "text": text}
        last = self.timeline[-1] if self.timeline else None
        if key and last and last.get("key") == key and last["tool"] == entry["tool"] and entry["t"] - last["since"] < 3600:
            last["count"] += 1
            last.update(t=entry["t"], text=text(last["count"]))
            return
        if key:
            entry.update(key=key, since=entry["t"], count=1, text=text(1))
        self.timeline.append(entry)

    def _apply(self, event):
        if isinstance(event, Switch):
            self._switch(event)
        elif isinstance(event, Glitch):
            if event.tool in self.health:
                self.health[event.tool].add_glitch()
                self._milestones(event.tool, self.health[event.tool], event.end)
                self.note(event.end, event.tool, "warn", contact_text, key="contact")
        elif isinstance(event, Fault):
            known = event.kind not in ("exception", "pogo") and self.fault is not None and abs(self.fault.at - event.at) < 1
            if known:
                return
            self.fault = event
            if event.tool in self.health:
                self.health[event.tool].add_fault()
            if event.kind == "pogo" and event.tool:
                self.signals[event.tool]["pogo"] = self.signals[event.tool].get("pogo", 0) + 1
            text = event.message if event.kind in ("exception", "pogo") else f"Tool change stopped: toolhead {event.kind}"
            self.note(event.at, event.tool, "error", text)
            title = f"Print paused: {label(event.tool)} couldn't latch" if event.tool else "Print paused"
            self.alert(event.at, "pause", event.tool, title, "Reseat the toolhead, then resume safely in SnapSure.", "error")

    def _switch(self, sw):
        if sw.target != sw.source and sw.target is not None:
            self.swaps += 1
        tools = {sw.source, sw.target} | {t for t, v in sw.retries.items() if v} | set(sw.settle)
        for t in tools:
            if t not in self.health:
                continue
            self.involved[t] += 1
            h = self.health[t]
            settle = sw.settle.get(t)
            h.add_switch(settle, sw.retries.get(t, 0), sw.errors.get(t, 0))
            self._verify(t, h, sw.end)
            if sw.retries.get(t):
                n = sw.retries[t]
                self.note(sw.end, t, "warn", f"Swap needed {n} {'retry' if n == 1 else 'retries'}")
            self._milestones(t, h, sw.end)
        if sw.multi:
            for t in sw.multi:
                self.signals[t]["collision"] = True
            self.note(sw.end, sw.target, "warn", "Two toolheads attached at once during a swap")
        if sw.faulted:
            self.fault = None
            self.note(sw.end, sw.target, "ok", f"Recovered after {sw.duration:.0f} s, print resumed")
            self.alert(sw.end, "pause", sw.target, "Print resumed", f"{label(sw.target)} latched and the print is running again.", "ok")

    def _milestones(self, t, h, at):
        seen = self.marks.setdefault(t, {"grade": "healthy", "drift": 0})
        current = sticky(h.score, seen["grade"])
        if current != seen["grade"]:
            words = {"healthy": "back to healthy", "watch": "needs watching", "service": "needs service"}
            level = {"healthy": "ok", "watch": "warn", "service": "error"}[current]
            self.note(at, t, level, f"Health {words[current]} ({round(h.score)}/100)")
            worse = ("healthy", "watch", "service").index(current) > ("healthy", "watch", "service").index(seen["grade"])
            seen["grade"] = current
            if worse:
                found = next((f for f in diagnose(self.health, self.signals) if label(t) in f["tools"]), None)
                reason = f" {found['title']}." if found else ""
                self.alert(at, "care", t, f"{label(t)} {WORDS[current]}", f"Health {round(h.score)}/100.{reason}", level)
        for step in (35, 70, 100, 150):
            if h.drift() * 100 >= step > seen["drift"]:
                self.note(at, t, "info", f"Latch time {step}% slower than baseline")
                seen["drift"] = step

    def save(self, path):
        data = {
            "version": 1,
            "swaps": self.swaps,
            "involved": self.involved,
            "marks": self.marks,
            "active_seconds": self.tracker.active_seconds,
            "print_seconds": self.tracker.print_seconds,
            "timeline": list(self.timeline),
            "services": list(self.services),
            "health": {t: h.dump() for t, h in self.health.items()},
            "docks": self.docks.dump(),
        }
        tmp = f"{path}.tmp"
        with open(tmp, "w") as f:
            json.dump(data, f)
        os.replace(tmp, path)

    def restore(self, path):
        if not os.path.exists(path):
            return False
        with open(path) as f:
            data = json.load(f)
        self.swaps = data.get("swaps", 0)
        self.involved.update(data.get("involved", {}))
        self.marks = data.get("marks", {})
        self.tracker.active_seconds.update(data.get("active_seconds", {}))
        self.tracker.print_seconds = data.get("print_seconds", 0.0)
        self.timeline.extend(data.get("timeline", []))
        self.services.extend(data.get("services", []))
        self.docks.restore(data.get("docks"))
        for t, h in data.get("health", {}).items():
            if t in self.health:
                self.health[t].restore(h)
        return True

    def reset_maintenance(self):
        for t in self.tools:
            self.signals[t].pop("pogo", None)
            self.signals[t].pop("collision", None)

    def recovery(self):
        tr = self.tracker
        needed = tr.paused() and (self.fault is not None or (tr.transition is not None and tr.transition.faulted))
        tools = tr.present()
        attached = [t for t in tools if tr.field(t, "state") == "ACTIVATE"]
        checks = [{"label": "One toolhead on the carriage", "ok": len(attached) <= 1}]
        for t in tools:
            state = tr.field(t, "state")
            ok = state == "PARKED" or (state == "ACTIVATE" and len(attached) == 1)
            where = "on the carriage" if state == "ACTIVATE" else "on its dock"
            checks.append({"label": f"{label(t)} {where if ok else 'not seated'}", "ok": ok, "tool": label(t)})
        return {
            "needed": needed,
            "ready": needed and all(c["ok"] for c in checks),
            "reason": self.fault.message if needed and self.fault else None,
            "tool": label(self.fault.tool) if needed and self.fault and self.fault.tool else None,
            "checks": checks,
        }

    def state(self):
        tr = self.tracker
        hours = tr.print_seconds / 3600
        rate = self.swaps / hours if hours > 0 else None
        tools = []
        for t in self.tools:
            status = tr.status.get(t)
            if status is None:
                continue
            h = self.health[t]
            share = self.involved[t] / self.swaps if self.swaps else 0.25
            summary = h.summary()
            summary["grade"] = self.marks.get(t, {}).get("grade", summary["grade"])
            summary.update(
                id=label(t),
                object=t,
                live={
                    "state": status.get("state"),
                    "grip": grip(status),
                    "temperature": round(status.get("temperature", 0.0), 1),
                    "target": round(status.get("target", 0.0), 1),
                    "active": tr.active() == t,
                },
                forecast=h.forecast(rate, share),
            )
            tools.append(summary)
        weakest = min((x["score"] for x in tools), default=100)
        return {
            "name": self.name,
            "mode": self.mode,
            "connected": self.connected,
            "now": round(self.now + self.offset, 2),
            "printer": {
                "state": tr.field("print_stats", "state", "standby"),
                "file": tr.field("print_stats", "filename", ""),
                "active": label(tr.active()) if tr.active() in self.tools else None,
                "swaps": self.swaps,
                "print_hours": round(hours, 2),
                "swaps_per_hour": round(rate, 1) if rate else None,
            },
            "overall": {"score": weakest, "grade": grade(weakest)},
            "tools": tools,
            "findings": sorted(diagnose(self.health, self.signals) + self.docks.findings(), key=lambda f: ORDER[f["severity"]]),
            "timeline": [dict(e) for e in reversed(self.timeline)][:40],
            "recovery": self.recovery(),
            "services": [dict(e) for e in self.services][:30],
            "alerts": [dict(e) for e in self.alerts][:5],
            "preflight": self.preflight,
            "setup": self.setup,
            "docksense": self.docks.state(),
        }
