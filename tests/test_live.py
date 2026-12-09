import asyncio

import aiohttp
from aiohttp import web

from snapsure.discover import discover
from snapsure.engine import Engine
from snapsure.moonraker import Moonraker
from snapsure.server import create_app
from snapsure.settings import Settings
from snapsure.twin_server import TwinPrinter, create_twin


async def start(app, port):
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    return runner


async def until(check, timeout=30.0):
    for _ in range(int(timeout / 0.05)):
        if check():
            return True
        await asyncio.sleep(0.05)
    return False


async def stack(port_factory, **twin):
    twin_port, app_port = port_factory(), port_factory()
    printer = TwinPrinter(**twin)
    twin_runner = await start(create_twin(printer), twin_port)
    engine = Engine()
    client = Moonraker(engine, "127.0.0.1", twin_port, retry=0.2)
    app_runner = await start(create_app(engine, client), app_port)
    task = asyncio.create_task(client.run())
    return printer, engine, f"http://127.0.0.1:{app_port}", (task, app_runner, twin_runner)


async def stop(parts):
    task, app_runner, twin_runner = parts
    task.cancel()
    await app_runner.cleanup()
    await twin_runner.cleanup()


async def test_end_to_end_against_digital_twin(unused_tcp_port_factory):
    _, engine, base, parts = await stack(unused_tcp_port_factory, scenario="story", speed=4000, loop=False)
    try:
        assert await until(lambda: engine.swaps >= 30)
        assert engine.connected
        async with aiohttp.ClientSession() as s:
            state = await (await s.get(f"{base}/api/state")).json()
            assert [t["id"] for t in state["tools"]] == ["T1", "T2", "T3", "T4"]
            async with s.ws_connect(f"{base}/api/live") as ws:
                assert (await ws.receive_json(timeout=5))["printer"]["swaps"] >= 30
    finally:
        await stop(parts)


async def test_guided_recovery_end_to_end(unused_tcp_port_factory):
    printer, engine, base, parts = await stack(unused_tcp_port_factory, scenario="story", speed=20000, loop=False, swaps=60)
    try:
        assert await until(lambda: engine.recovery()["needed"], 60)
        async with aiohttp.ClientSession() as s:
            r = await s.post(f"{base}/api/actions/resume")
            assert r.status == 409
            printer.sim.reseat()
            assert await until(lambda: engine.recovery()["ready"])
            r = await s.post(f"{base}/api/actions/resume")
            assert r.status == 200
        assert await until(lambda: any(e["text"].startswith("Recovered") for e in engine.timeline))
        assert engine.tracker.field("print_stats", "state") in ("printing", "complete")
    finally:
        await stop(parts)


async def test_reconnects_after_the_printer_restarts(unused_tcp_port_factory):
    port = unused_tcp_port_factory()
    engine = Engine()
    client = Moonraker(engine, "127.0.0.1", port, retry=0.1)
    task = asyncio.create_task(client.run())
    try:
        await asyncio.sleep(0.4)
        assert not engine.connected
        runner = await start(create_twin(TwinPrinter(speed=4000, loop=False)), port)
        assert await until(lambda: engine.connected, 10)
        await runner.cleanup()
        assert await until(lambda: not engine.connected, 10)
    finally:
        task.cancel()


async def test_print_start_check_and_file_check_against_the_twin(unused_tcp_port_factory):
    _, engine, base, parts = await stack(unused_tcp_port_factory, scenario="story", speed=4000, loop=False)
    try:
        assert await until(lambda: engine.preflight is not None, 20)
        assert engine.preflight["file"] == "snapsure_demo_4color.gcode"
        assert engine.preflight["swaps"] == 2401 and engine.preflight["verdict"] == "ready"
        assert any(e["text"].startswith("Print check:") for e in engine.timeline)
        async with aiohttp.ClientSession() as s:
            files = await (await s.get(f"{base}/api/files")).json()
            assert files["files"][0]["name"] == "snapsure_demo_4color.gcode"
            result = await (await s.post(f"{base}/api/check", json={"file": "snapsure_demo_4color.gcode"})).json()
            assert result["swaps"] == 2401 and len(result["tools"]) == 4
    finally:
        await stop(parts)


async def test_first_run_setup_finds_and_connects_the_printer(unused_tcp_port_factory, tmp_path):
    twin_port, app_port = unused_tcp_port_factory(), unused_tcp_port_factory()
    twin_runner = await start(create_twin(TwinPrinter(speed=4000, loop=False)), twin_port)
    engine = Engine()
    client = Moonraker(engine, None, retry=0.1)

    async def finder():
        return await discover(hosts=["127.0.0.1"], port=twin_port)

    settings = Settings(tmp_path / "settings.json")
    app_runner = await start(create_app(engine, client, settings=settings, finder=finder), app_port)
    task = asyncio.create_task(client.run())
    base = f"http://127.0.0.1:{app_port}"
    try:
        async with aiohttp.ClientSession() as s:
            assert (await (await s.get(f"{base}/api/state")).json())["setup"] is True
            found = (await (await s.get(f"{base}/api/discover")).json())["printers"]
            assert found == [{"address": f"127.0.0.1:{twin_port}", "name": "u1-digital-twin", "state": "ready"}]
            r = await s.put(f"{base}/api/settings", json={"printer": found[0]["address"]})
            assert r.status == 200
        assert await until(lambda: engine.connected and engine.swaps > 5, 20)
        assert engine.setup is False
    finally:
        task.cancel()
        await app_runner.cleanup()
        await twin_runner.cleanup()
