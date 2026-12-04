import argparse
import asyncio
import logging
from pathlib import Path

from aiohttp import web

from . import __version__
from .engine import Engine
from .moonraker import Moonraker
from .record import write
from .server import create_app
from .twin_server import TwinPrinter, create_twin


def address(value, default_port):
    host, _, port = value.rpartition(":")
    return (host or "0.0.0.0", int(port or default_port)) if ":" in value else (value, default_port)


async def serve(args):
    engine = Engine(name=args.name)
    store = Path(args.data).expanduser()
    store.parent.mkdir(parents=True, exist_ok=True)
    engine.restore(store)
    host, port = address(args.printer, 7125)
    printer = Moonraker(engine, host, port)
    app = create_app(engine, printer, after_action=lambda name: engine.save(store))
    runner = web.AppRunner(app)
    await runner.setup()
    listen_host, listen_port = address(args.listen, 7130)
    await web.TCPSite(runner, listen_host, listen_port).start()
    logging.info("SnapSure %s on http://%s:%s watching %s:%s", __version__, listen_host, listen_port, host, port)

    async def autosave():
        while True:
            await asyncio.sleep(60)
            engine.save(store)

    try:
        await asyncio.gather(printer.run(), autosave())
    finally:
        engine.save(store)
        await runner.cleanup()


async def twin(args):
    printer = TwinPrinter(args.scenario, args.speed, args.seed)
    runner = web.AppRunner(create_twin(printer))
    await runner.setup()
    host, port = address(args.listen, 7125)
    await web.TCPSite(runner, host, port).start()
    logging.info("U1 digital twin (%s, %sx) on ws://%s:%s/websocket", args.scenario, args.speed, host, port)
    await asyncio.Event().wait()


def main():
    parser = argparse.ArgumentParser(prog="snapsure", description="Tool-change health for the Snapmaker U1")
    parser.add_argument("--version", action="version", version=f"snapsure {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="watch a U1 and serve the SnapSure app")
    run.add_argument("--printer", required=True, help="U1 address, e.g. 192.168.1.50 or 192.168.1.50:7125")
    run.add_argument("--listen", default="0.0.0.0:7130", help="where the app is served")
    run.add_argument("--name", default="Snapmaker U1")
    run.add_argument("--data", default="~/.snapsure/state.json")

    tw = sub.add_parser("twin", help="run the U1 digital twin (a simulated Moonraker)")
    tw.add_argument("--scenario", default="story", choices=["story", "healthy"])
    tw.add_argument("--speed", type=float, default=20.0)
    tw.add_argument("--seed", type=int, default=7)
    tw.add_argument("--listen", default="127.0.0.1:7125")

    rec = sub.add_parser("record", help="record a demo from the digital twin")
    rec.add_argument("--scenario", default="story", choices=["story", "healthy"])
    rec.add_argument("--seed", type=int, default=7)
    rec.add_argument("--out", default=str(Path(__file__).parent / "web" / "demo.json"))

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if args.command == "record":
        count = write(args.out, scenario=args.scenario, seed=args.seed)
        print(f"Recorded {count} frames to {args.out}")
        return
    try:
        asyncio.run(serve(args) if args.command == "run" else twin(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
