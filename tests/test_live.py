import asyncio

import aiohttp
import pytest
from aiohttp import web

from snapsure.engine import Engine
from snapsure.moonraker import Moonraker
from snapsure.server import create_app
from snapsure.twin_server import TwinPrinter, create_twin


async def start(app, port):
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    return runner


@pytest.mark.asyncio
async def test_end_to_end_against_digital_twin(unused_tcp_port_factory):
    twin_port, app_port = unused_tcp_port_factory(), unused_tcp_port_factory()
    twin = await start(create_twin(TwinPrinter("story", speed=4000, loop=False)), twin_port)
    engine = Engine()
    printer = Moonraker(engine, "127.0.0.1", twin_port, retry=0.2)
    app = await start(create_app(engine, printer), app_port)
    task = asyncio.create_task(printer.run())
    try:
        async with aiohttp.ClientSession() as session:
            for _ in range(200):
                await asyncio.sleep(0.1)
                if engine.swaps >= 30:
                    break
            assert engine.connected and engine.swaps >= 30
            async with session.get(f"http://127.0.0.1:{app_port}/api/state") as r:
                state = await r.json()
            assert [t["id"] for t in state["tools"]] == ["T1", "T2", "T3", "T4"]
            async with session.ws_connect(f"http://127.0.0.1:{app_port}/api/live") as ws:
                first = await ws.receive_json(timeout=5)
                assert first["printer"]["swaps"] >= 30
            async with session.post(f"http://127.0.0.1:{app_port}/api/actions/resume") as r:
                assert r.status == 409
            async with session.get(f"http://127.0.0.1:{app_port}/") as r:
                assert r.status == 200
    finally:
        task.cancel()
        await app.cleanup()
        await twin.cleanup()
