import re
from dataclasses import dataclass, field

from .model import TOOLS, grip


@dataclass
class Switch:
    source: str | None
    target: str | None
    start: float
    end: float
    settle: dict
    retries: dict
    errors: dict
    faulted: bool = False
    multi: tuple = ()

    @property
    def duration(self):
        return self.end - self.start


@dataclass
class Glitch:
    tool: str
    start: float
    end: float
    kinds: list

    @property
    def duration(self):
        return self.end - self.start


@dataclass
class Fault:
    tool: str | None
    at: float
    kind: str
    message: str
    code: str | None = None


@dataclass
class Transition:
    source: str | None
    start: float
    switches: int
    retries: dict
    errors: dict
    entered: dict = field(default_factory=dict)
    settle: dict = field(default_factory=dict)
    kinds: dict = field(default_factory=dict)
    multi: set = field(default_factory=set)
    faulted: bool = False


class Tracker:
    def __init__(self, tools=TOOLS, fault_after=20.0):
        self.tools = tools
        self.fault_after = fault_after
        self.status = {}
        self.transition = None
        self.exceptions = set()
        self.active_seconds = dict.fromkeys(tools, 0.0)
        self.print_seconds = 0.0
        self.last = None

    def field(self, name, key, default=None):
        return self.status.get(name, {}).get(key, default)

    def present(self):
        return [t for t in self.tools if "state" in self.status.get(t, {})]

    def active(self):
        return self.field("toolhead", "extruder")

    def printing(self):
        return self.field("print_stats", "state") == "printing"

    def paused(self):
        return self.field("print_stats", "state") == "paused"

    def counts(self, key):
        return {t: self.field(t, key, 0) for t in self.present()}

    def steady(self):
        tools = self.present()
        if not tools:
            return True
        states = {t: self.field(t, "state") for t in tools}
        if all(s == "PARKED" for s in states.values()):
            return not self.printing()
        active = self.active()
        return states.get(active) == "ACTIVATE" and all(
            s == "PARKED" for t, s in states.items() if t != active
        )

    def load(self, status, t):
        self.status = {k: dict(v) for k, v in status.items()}
        self.last = t
        for item in self.field("exception_manager", "exceptions", []) or []:
            self.exceptions.add(self._key(item))

    def update(self, diff, t):
        events = []
        if self.last is not None and self.printing():
            dt = max(0.0, t - self.last)
            self.print_seconds += dt
            active = self.active()
            if active in self.active_seconds:
                self.active_seconds[active] += dt
        self.last = t
        before = self.active()
        for name, fields in diff.items():
            self.status.setdefault(name, {}).update(fields)
        events += self._new_exceptions(t)
        tr = self.transition
        if tr is None and (not self.steady() or self.active() != before):
            tr = self.transition = Transition(
                source=before,
                start=t,
                switches=sum(self.counts("switch_count").values()),
                retries=self.counts("retry_count"),
                errors=self.counts("error_count"),
            )
        if tr is None:
            return events
        self._track_settle(tr, t)
        if not tr.faulted and (t - tr.start > self.fault_after or self.paused()):
            tr.faulted = True
            tool = next((x for x, k in tr.kinds.items() if k), self.active())
            kinds = tr.kinds.get(tool) or []
            events.append(Fault(tool, t, kinds[-1] if kinds else "stalled", "Tool change did not complete"))
        if self.steady() and not self.paused():
            events.append(self._close(tr, t))
            self.transition = None
        return events

    def _track_settle(self, tr, t):
        attached = [x for x in self.present() if self.field(x, "state") == "ACTIVATE"]
        if len(attached) > 1:
            tr.multi.update(attached)
        for tool in self.present():
            unknown = self.field(tool, "state") == "UNKNOWN"
            if unknown and tool not in tr.entered:
                tr.entered[tool] = t
                tr.kinds.setdefault(tool, []).append(grip(self.status[tool]))
            elif unknown:
                kind = grip(self.status[tool])
                if tr.kinds[tool][-1] != kind:
                    tr.kinds[tool].append(kind)
            elif tool in tr.entered:
                tr.settle[tool] = tr.settle.get(tool, 0.0) + t - tr.entered.pop(tool)

    def _close(self, tr, t):
        for tool, since in list(tr.entered.items()):
            tr.settle[tool] = tr.settle.get(tool, 0.0) + t - since
        tr.entered.clear()
        retries = {k: v - tr.retries.get(k, 0) for k, v in self.counts("retry_count").items()}
        errors = {k: v - tr.errors.get(k, 0) for k, v in self.counts("error_count").items()}
        switched = sum(self.counts("switch_count").values()) > tr.switches
        target = self.active()
        if switched or target != tr.source or any(retries.values()) or tr.faulted:
            return Switch(tr.source, target, tr.start, t, tr.settle, retries, errors, tr.faulted, tuple(sorted(tr.multi)))
        kinds = [k for ks in tr.kinds.values() for k in ks]
        return Glitch(tr.source, tr.start, t, kinds)

    @staticmethod
    def _key(item):
        return (item.get("id"), item.get("index"), item.get("code"), item.get("message"))

    def _new_exceptions(self, t):
        events = []
        current = self.field("exception_manager", "exceptions", []) or []
        keys = set()
        for item in current:
            key = self._key(item)
            keys.add(key)
            if key not in self.exceptions:
                code = None
                if all(isinstance(item.get(k), int) for k in ("id", "index", "code")):
                    code = f"{item['id']:04d}-{item['index']:04d}-{item['code']:04d}"
                message = str(item.get("message", ""))
                kind = "pogo" if "pogopin" in message.lower() else "exception"
                found = re.search(r"\bextruder\d?\b", message)
                tool = found.group(0) if found and found.group(0) in self.tools else None
                events.append(Fault(tool, t, kind, message, code))
        self.exceptions = keys
        return events
