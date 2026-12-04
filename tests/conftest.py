import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from snapsure.engine import Engine
from snapsure.twin import ATTACHED, PARKED, Simulator

WEB = Path(__file__).resolve().parent.parent / "snapsure" / "web"


def play(scenario="story", swaps=None, stop_at_fault=False, seed=7):
    sim = Simulator(scenario, seed, swaps)
    engine = Engine(mode="test")
    engine.load(sim.initial(), sim.t)
    failed_at = None
    sim.stream = sim.steps()
    for diff, t in sim.stream:
        if diff is None:
            failed_at = t
            if stop_at_fault:
                return engine, sim, failed_at
            sim.recover()
            continue
        engine.update(diff, t)
    return engine, sim, failed_at


def printing_status():
    status = {"toolhead": {"extruder": "extruder"}, "print_stats": {"state": "printing"}, "exception_manager": {"exceptions": []}}
    for i, name in enumerate(("extruder", "extruder1", "extruder2", "extruder3")):
        status[name] = dict(ATTACHED if i == 0 else PARKED, switch_count=100, retry_count=0, error_count=0, last_maintenance_count=0)
    return status


@pytest.fixture
def story():
    return play("story")


@pytest.fixture
def paused():
    return play("story", swaps=120, stop_at_fault=True)


@pytest.fixture(scope="module")
def site():
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = functools.partial(Quiet, directory=str(WEB))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()
