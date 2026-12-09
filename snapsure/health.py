from collections import deque
from statistics import median

from .model import MAINTENANCE_THRESHOLD, SERVICE, grade

BASELINE_SAMPLES = 25
MIN_SETTLE = 0.1
WINDOW = 500
TREND = 160
HISTORY = 4000
PRIOR = 300


def sample(values, count):
    values = list(values)
    if len(values) <= count:
        return values
    step = (len(values) - 1) / (count - 1)
    return [values[round(i * step)] for i in range(count)]


class ToolHealth:
    def __init__(self, name):
        self.name = name
        self.settles = deque(maxlen=WINDOW)
        self.baseline_pool = []
        self.baseline = None
        self.involvements = deque(maxlen=WINDOW)
        self.glitches = deque(maxlen=200)
        self.scores = deque(maxlen=TREND)
        self.history = deque(maxlen=HISTORY)
        self.switches = 0
        self.retries = 0
        self.errors = 0
        self.faults = 0
        self.glitch_total = 0
        self.active_seconds = 0.0
        self.firmware = {}
        self.score = 100.0
        self.parts = {}
        self.service_mark = 0

    def add_switch(self, settle, retries, errors):
        self.switches += 1
        self.retries += retries
        self.errors += errors
        self.involvements.append((retries, errors))
        if settle is not None:
            self.settles.append(settle)
            if self.baseline is None:
                self.baseline_pool.append(settle)
                if len(self.baseline_pool) >= BASELINE_SAMPLES:
                    self.baseline = max(MIN_SETTLE, median(self.baseline_pool))
        self.refresh()
        self.scores.append(round(self.score, 1))
        self.history.append(round(self.score))

    def add_glitch(self):
        self.glitch_total += 1
        self.glitches.append(self.active_seconds)
        self.refresh()

    def add_fault(self):
        self.faults += 1
        self.refresh()

    def serviced(self, kind):
        if kind in ("latch", "full"):
            self.settles.clear()
            self.involvements.clear()
        if kind in ("contacts", "full"):
            self.glitches.clear()
        if kind == "full":
            self.service_mark = self.firmware.get("switch_count", 0)
        if kind != "reseat":
            self.scores.clear()
        self.refresh()

    def _rate(self, index, key):
        count = self.firmware.get("switch_count", 0)
        prior = self.firmware.get(key, 0) / count if count else 0.0
        observed = sum(x[index] for x in self.involvements)
        return 1000 * (observed + prior * PRIOR) / (len(self.involvements) + PRIOR)

    def retry_rate(self):
        return self._rate(0, "retry_count")

    def error_rate(self):
        return self._rate(1, "error_count")

    def recent_settle(self):
        if len(self.settles) < 10:
            return None
        return median(list(self.settles)[-40:])

    def drift(self):
        recent = self.recent_settle()
        if self.baseline is None or recent is None:
            return 0.0
        return recent / self.baseline - 1

    def glitch_rate(self):
        hours = self.active_seconds / 3600
        if hours <= 0:
            return 0.0
        window = 10 * 3600
        since = self.active_seconds - window
        recent = sum(1 for g in self.glitches if g >= since)
        return recent / min(hours, 10)

    def since_maintenance(self):
        last = max(self.firmware.get("last_maintenance_count", 0), self.service_mark)
        return max(0, self.firmware.get("switch_count", 0) - last)

    def wear(self):
        return self.since_maintenance() / MAINTENANCE_THRESHOLD

    def refresh(self):
        parts = {
            "retries": min(40.0, 4.0 * self.retry_rate()),
            "errors": min(30.0, 15.0 * self.error_rate()),
            "latch": min(25.0, max(0.0, self.drift()) * 40),
            "contact": min(35.0, 10.0 * self.glitch_rate()),
            "wear": min(15.0, max(0.0, self.wear() - 0.7) * 50),
        }
        self.parts = {k: round(v, 1) for k, v in parts.items()}
        self.score = max(0.0, 100.0 - sum(parts.values()))

    def forecast(self, switches_per_hour, share):
        options = []
        points = list(self.scores)[-120:]
        if len(points) >= 40 and self.score > SERVICE:
            n = len(points)
            xs = range(n)
            mx = (n - 1) / 2
            my = sum(points) / n
            slope = sum((x - mx) * (y - my) for x, y in zip(xs, points, strict=True)) / sum((x - mx) ** 2 for x in xs)
            if slope < -0.01:
                options.append(((self.score - SERVICE) / -slope, "trend"))
        remaining = MAINTENANCE_THRESHOLD - self.since_maintenance()
        if self.firmware:
            options.append((max(0, remaining), "maintenance"))
        if self.score <= SERVICE:
            options.append((0, "now"))
        if not options:
            return None
        switches, reason = min(options)
        hours = switches / (switches_per_hour * share) if switches_per_hour and share else None
        return {"switches": int(switches), "hours": round(hours, 1) if hours is not None else None, "reason": reason}

    def dump(self):
        return {
            "settles": list(self.settles),
            "baseline_pool": self.baseline_pool,
            "baseline": self.baseline,
            "involvements": [list(x) for x in self.involvements],
            "glitches": list(self.glitches),
            "scores": list(self.scores),
            "history": list(self.history),
            "switches": self.switches,
            "retries": self.retries,
            "errors": self.errors,
            "faults": self.faults,
            "glitch_total": self.glitch_total,
            "service_mark": self.service_mark,
        }

    def restore(self, data):
        self.settles.extend(data.get("settles", []))
        self.baseline_pool = data.get("baseline_pool", [])
        self.baseline = data.get("baseline")
        self.involvements.extend(tuple(x) for x in data.get("involvements", []))
        self.glitches.extend(data.get("glitches", []))
        self.scores.extend(data.get("scores", []))
        self.history.extend(data.get("history", []))
        for key in ("switches", "retries", "errors", "faults", "glitch_total", "service_mark"):
            setattr(self, key, data.get(key, 0))
        self.refresh()

    def summary(self):
        recent = self.recent_settle()
        return {
            "score": round(self.score),
            "grade": grade(self.score),
            "parts": self.parts,
            "switches": self.switches,
            "lifetime_switches": self.firmware.get("switch_count", 0),
            "retries_per_k": round(self.retry_rate(), 2),
            "errors_per_k": round(self.error_rate(), 2),
            "settle_s": round(recent, 2) if recent is not None else None,
            "baseline_s": round(self.baseline, 2) if self.baseline is not None else None,
            "drift_pct": round(self.drift() * 100),
            "glitches_per_h": round(self.glitch_rate(), 2),
            "glitches": self.glitch_total,
            "faults": self.faults,
            "since_maintenance": self.since_maintenance(),
            "maintenance_threshold": MAINTENANCE_THRESHOLD,
            "trend": sample(self.history, 72),
            "trend_span": len(self.history),
        }
