import copy
import random

from .model import TOOLS

PARKED = {"state": "PARKED", "park_pin": True, "active_pin": False, "grab_valid_pin": False}
ATTACHED = {"state": "ACTIVATE", "park_pin": False, "active_pin": True, "grab_valid_pin": True}
SEATING = {"state": "UNKNOWN", "park_pin": True, "active_pin": True, "grab_valid_pin": True}
POGO = {"state": "UNKNOWN", "park_pin": False, "active_pin": False, "grab_valid_pin": True}
LOST = {"state": "UNKNOWN", "park_pin": False, "active_pin": False, "grab_valid_pin": False}


def healthy():
    return {"settle": lambda p: 0.33, "retry": lambda p: 0.0004, "glitch": lambda p: 0.0}


def weakening():
    return {
        "settle": lambda p: 0.33 + 1.1 * max(0.0, p - 0.35) ** 1.6,
        "retry": lambda p: 0.0004 + 0.12 * max(0.0, p - 0.55) ** 1.5,
        "glitch": lambda p: 0.0,
    }


def dirty_contacts():
    return {
        "settle": lambda p: 0.34,
        "retry": lambda p: 0.0004 + (0.004 if p > 0.7 else 0.0),
        "glitch": lambda p: 0.0 if p < 0.55 else 14.0 * (p - 0.55) / 0.45,
    }


SCENARIOS = {
    "healthy": {
        "swaps": 1200,
        "profiles": {t: healthy() for t in TOOLS},
        "start": {t: (1800 + 140 * i, 0) for i, t in enumerate(TOOLS)},
        "fail": None,
    },
    "story": {
        "swaps": 2400,
        "profiles": {"extruder": healthy(), "extruder1": weakening(), "extruder2": dirty_contacts(), "extruder3": healthy()},
        "start": {"extruder": (3210, 0), "extruder1": (2980, 0), "extruder2": (3105, 0), "extruder3": (24480, 3080)},
        "fail": "extruder1",
    },
}


class Simulator:
    def __init__(self, scenario="story", seed=7, swaps=None, filename="snapsure_demo_4color.gcode"):
        cfg = SCENARIOS[scenario]
        self.cfg = cfg
        self.rng = random.Random(seed)
        self.total = swaps or cfg["swaps"]
        self.t = 1000.0
        self.paused = False
        self.failed = None
        self.pending = []
        self.status = {
            "toolhead": {"extruder": "extruder"},
            "print_stats": {"state": "standby", "filename": filename, "print_duration": 0.0},
            "exception_manager": {"exceptions": []},
        }
        for tool in TOOLS:
            switches, maintenance = cfg["start"][tool]
            self.status[tool] = dict(
                PARKED,
                switch_count=switches,
                retry_count=int(switches * 0.0004),
                error_count=0,
                last_maintenance_count=maintenance,
                temperature=25.0,
                target=0.0,
            )

    def initial(self):
        return copy.deepcopy(self.status)

    def inject(self, diff):
        self.pending.append(diff)

    def reseat(self):
        if self.failed:
            self.inject({self.failed: dict(PARKED)})

    def recover(self):
        self.inject({"recover": True})

    def reset_maintenance(self):
        self.inject({t: {"last_maintenance_count": self.status[t]["switch_count"]} for t in TOOLS})

    def _set(self, diff, dt=0.0):
        while self.pending:
            extra = self.pending.pop(0)
            if "recover" not in extra:
                yield from self._apply(extra, 0.0)
        yield from self._apply(diff, dt)

    def _apply(self, diff, dt):
        self.t += dt
        for name, fields in diff.items():
            self.status[name].update(fields)
        yield copy.deepcopy(diff), round(self.t, 3)

    def _count(self, tool, key, n=1):
        return {key: self.status[tool][key] + n}

    def steps(self):
        heat = {t: {"temperature": 220.0, "target": 220.0} for t in TOOLS}
        yield from self._set(heat, 60.0)
        yield from self._set({"extruder": dict(ATTACHED), "print_stats": {"state": "printing"}}, 2.0)
        active = "extruder"
        for i in range(self.total):
            p = i / self.total
            yield from self._print(active, self.rng.uniform(6.0, 28.0), p)
            target = self.rng.choice([t for t in TOOLS if t != active])
            fail = bool(self.cfg["fail"]) and i == self.total - 1 and self.cfg["fail"] != active
            if fail:
                target = self.cfg["fail"]
            yield from self._swap(active, target, p, fail)
            active = target
        yield from self._print(active, 20.0, 1.0)
        yield from self._set({"print_stats": {"state": "complete"}, active: dict(PARKED)}, 3.0)

    def _profile(self, tool):
        return self.cfg["profiles"][tool]

    def _jitter(self, value, spread=0.12):
        return max(0.05, value * self.rng.uniform(1 - spread, 1 + spread))

    def _print(self, tool, seconds, p):
        rate = self._profile(tool)["glitch"](p)
        elapsed = 0.0
        if rate > 0 and self.rng.random() < rate * seconds / 3600:
            at = self.rng.uniform(0.5, seconds - 1.0)
            drop = self.rng.uniform(0.25, 0.6)
            yield from self._set({tool: dict(POGO)}, at)
            yield from self._set({tool: dict(ATTACHED)}, drop)
            elapsed = at + drop
        duration = self.status["print_stats"]["print_duration"] + seconds
        yield from self._set({"print_stats": {"print_duration": round(duration, 1)}}, seconds - elapsed)

    def _swap(self, source, target, p, fail):
        yield from self._set({source: dict(SEATING)}, self.rng.uniform(1.0, 1.3))
        yield from self._set({source: dict(PARKED)}, self._jitter(self._profile(source)["settle"](p)))
        yield from self._set({"toolhead": {"extruder": target}}, 0.05)
        settle = self._profile(target)["settle"]
        yield from self._set({target: dict(SEATING)}, self.rng.uniform(0.8, 1.1))
        attempts = 3 if fail else (2 if self.rng.random() < self._profile(target)["retry"](p) else 1)
        for _ in range(1, attempts):
            yield from self._set({target: dict(PARKED)}, self._jitter(settle(p)) * 2)
            yield from self._set({target: dict(SEATING, **self._count(target, "retry_count"))}, 0.6)
        if fail:
            yield from self._fail(target, settle(p))
            return
        yield from self._set({target: dict(ATTACHED, **self._count(target, "switch_count"))}, self._jitter(settle(p)))

    def _fail(self, tool, settle):
        message = f"SIMULATED: {tool} failed to latch after 3 attempts"
        error = {"id": 3, "index": 522, "code": 9001, "level": 2, "message": message}
        yield from self._set(
            {
                tool: dict(LOST, **self._count(tool, "error_count")),
                "print_stats": {"state": "paused"},
                "exception_manager": {"exceptions": [error]},
            },
            settle * 3,
        )
        self.paused = True
        self.failed = tool
        while not any("recover" in d for d in self.pending):
            yield None, self.t
            while self.pending and "recover" not in self.pending[0]:
                yield from self._apply(self.pending.pop(0), 0.0)
        self.pending = [d for d in self.pending if "recover" not in d]
        self.paused = False
        self.failed = None
        yield from self._set({tool: dict(PARKED)}, 45.0)
        yield from self._set({"print_stats": {"state": "printing"}, "exception_manager": {"exceptions": []}}, 8.0)
        yield from self._set({tool: dict(SEATING)}, 1.0)
        yield from self._set({tool: dict(ATTACHED, **self._count(tool, "switch_count"))}, self._jitter(0.33))
