import json

from .engine import Engine
from .twin import Simulator


def record(scenario="story", seed=7, frames=48):
    sim = Simulator(scenario, seed)
    engine = Engine(mode="demo")
    engine.load(sim.initial(), sim.t)
    every = max(1, sim.total // frames)
    out = []
    captured = -1

    def capture(tag=None):
        state = engine.state()
        state["tag"] = tag
        out.append(state)

    capture("start")
    for diff, t in sim.steps():
        if diff is None:
            capture("fault")
            sim.recover()
            continue
        engine.update(diff, t)
        if out[-1]["tag"] == "fault" and engine.tracker.transition is None:
            capture("recovered")
        elif engine.swaps % every == 0 and engine.swaps != captured:
            captured = engine.swaps
            capture()
    capture("complete")
    return {"scenario": scenario, "seed": seed, "frames": out}


def write(path, **kwargs):
    data = record(**kwargs)
    with open(path, "w") as f:
        json.dump(data, f, separators=(",", ":"))
    return len(data["frames"])
