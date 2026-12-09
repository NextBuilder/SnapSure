import re

from .model import TOOLS, label

TOOL = re.compile(r"^\s*T([0-3])\s*(?:;|$)", re.I)
ACTIVATE = re.compile(r"^\s*ACTIVATE_EXTRUDER\s+EXTRUDER=(extruder[1-3]?)\b", re.I)
ESTIMATE = re.compile(r"^;\s*estimated printing time[^=]*=\s*(.+)$", re.I)
UNITS = {"d": 24, "h": 1, "m": 1 / 60, "s": 1 / 3600}
RANK = ("unused", "ok", "watch", "risk", "service")
VERDICT = {"unused": "ready", "ok": "ready", "watch": "watch", "risk": "fix", "service": "fix"}


def hours(text):
    parts = re.findall(r"(\d+(?:\.\d+)?)\s*([dhms])", text.lower())
    return round(sum(float(n) * UNITS[u] for n, u in parts), 2) if parts else None


class Scanner:
    def __init__(self):
        self.picks = dict.fromkeys(TOOLS, 0)
        self.parks = dict.fromkeys(TOOLS, 0)
        self.current = None
        self.swaps = 0
        self.estimate = None

    def feed(self, raw):
        line = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else raw
        if line.lstrip().startswith(";"):
            found = self.estimate is None and ESTIMATE.match(line.strip())
            if found:
                self.estimate = hours(found.group(1))
            return
        found = TOOL.match(line)
        tool = TOOLS[int(found.group(1))] if found else None
        if tool is None:
            found = ACTIVATE.match(line)
            tool = found.group(1).lower() if found else None
        if tool is None or tool == self.current:
            return
        self.picks[tool] += 1
        if self.current:
            self.parks[self.current] += 1
        self.swaps += 1
        self.current = tool

    def plan(self, name=""):
        return {
            "file": name,
            "swaps": self.swaps,
            "hours": self.estimate,
            "tools": {label(t): {"picks": self.picks[t], "uses": self.picks[t] + self.parks[t]} for t in TOOLS if self.picks[t]},
        }


def scan(lines, name=""):
    scanner = Scanner()
    for line in lines:
        scanner.feed(line)
    return scanner.plan(name)


def assess(plan, state):
    tools = []
    for t in state["tools"]:
        used = plan["tools"].get(t["id"], {"picks": 0, "uses": 0})
        f = t.get("forecast")
        need = used["picks"] if f and f["reason"] == "maintenance" else used["uses"]
        left = f["switches"] if f else None
        if not used["uses"]:
            status = "unused"
        elif t["grade"] == "service" or (f and f["reason"] == "now"):
            status = "service"
        elif left is not None and left < need:
            status = "risk"
        elif t["grade"] == "watch" or (left is not None and left < need * 1.5):
            status = "watch"
        else:
            status = "ok"
        tools.append(
            {
                "id": t["id"],
                "score": t["score"],
                "grade": t["grade"],
                "need": need,
                "left": left,
                "reason": f["reason"] if f else None,
                "status": status,
            }
        )
    worst = max((x["status"] for x in tools), key=RANK.index, default="ok")
    return {"file": plan["file"], "swaps": plan["swaps"], "hours": plan["hours"], "verdict": VERDICT[worst], "tools": tools}


def headline(result):
    flagged = [t for t in result["tools"] if t["status"] in ("service", "risk")]
    if result["verdict"] == "fix":
        names = " and ".join(t["id"] for t in flagged)
        return f"{names} may not finish {result['file'] or 'this print'}"
    if result["verdict"] == "watch":
        return f"{result['file'] or 'This print'} should finish, keep an eye on it"
    return f"{result['file'] or 'This print'} is ready to print"
