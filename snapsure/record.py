import json

from .engine import Engine
from .preflight import assess, scan
from .twin import DockTwin, Simulator

FOLLOWUP = ("snapsure_demo_followup.gcode", 480)
REPAIRS = (("extruder1", "latch"), ("extruder2", "contacts"), ("extruder3", "full"))


def record(scenario="story", seed=7, frames=48):
    sim = Simulator(scenario, seed)
    engine = Engine(mode="demo")
    plans = {}

    def plan_for(name):
        if name not in plans:
            plans[name] = scan(sim.gcode().splitlines(), name)
        return plans[name]

    engine.file_hooks.append(lambda name: engine.set_preflight(assess(plan_for(name), engine.state())))
    engine.load(sim.initial(), sim.t)
    docks = DockTwin(sim, seed)
    for message in docks.hello(sim.t):
        engine.dock_message(message)
    engine.dock_link(True)
    out = []
    captured = -1

    def capture(tag=None):
        state = engine.state()
        state["tag"] = tag
        out.append(state)

    def play(every):
        nonlocal captured
        for diff, t in sim.steps():
            if diff is None:
                capture("fault")
                sim.recover()
                continue
            engine.update(diff, t)
            for message in docks.observe(diff, t):
                engine.dock_message(message)
            if out[-1]["tag"] == "fault" and engine.tracker.transition is None:
                capture("recovered")
            elif engine.swaps % every == 0 and engine.swaps != captured:
                captured = engine.swaps
                capture()

    capture("start")
    play(max(1, sim.total // frames))
    capture("finished" if scenario == "story" else "complete")
    if scenario == "story":
        name, swaps = FOLLOWUP
        sim.next_print(swaps, name)
        for tool, kind in REPAIRS:
            engine.log_service(tool, kind)
            sim.service(tool, kind)
        plan_for(name)
        capture("serviced")
        play(max(1, swaps // 12))
        capture("complete")
    return {"scenario": scenario, "seed": seed, "plans": plans, "frames": out}


def write(path, **kwargs):
    data = record(**kwargs)
    with open(path, "w") as f:
        json.dump(data, f, separators=(",", ":"))
    return len(data["frames"])
