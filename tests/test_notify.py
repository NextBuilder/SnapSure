import asyncio

import pytest
from aiohttp import web

from snapsure.notify import Notifier
from snapsure.settings import Settings


@pytest.fixture
async def ntfy(unused_tcp_port):
    got = []

    async def publish(request):
        got.append(await request.json())
        return web.json_response({"id": "1"})

    app = web.Application()
    app.router.add_post("/", publish)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", unused_tcp_port).start()
    yield f"http://127.0.0.1:{unused_tcp_port}", got
    await runner.cleanup()


def alert(kind="care", title="T2 needs service", level="error"):
    return {"id": 1, "t": 0, "kind": kind, "tool": "T2", "title": title, "text": "Health 58/100.", "level": level}


async def until(check):
    for _ in range(100):
        if check():
            return True
        await asyncio.sleep(0.02)
    return False


async def test_alerts_are_published_to_ntfy(ntfy):
    server, got = ntfy
    n = Notifier(Settings(data={"alerts": {"server": server, "topic": "u1-test"}}))
    n(alert())
    assert await until(lambda: got)
    assert got[0] == {
        "topic": "u1-test",
        "title": "T2 needs service",
        "message": "Health 58/100.",
        "priority": 5,
        "tags": ["rotating_light"],
    }


async def test_repeats_are_held_back_and_events_are_filtered(ntfy):
    server, got = ntfy
    n = Notifier(Settings(data={"alerts": {"server": server, "topic": "u1-test", "events": ["care"]}}))
    n(alert())
    n(alert())
    n(alert(kind="pause", title="Print paused"))
    await asyncio.sleep(0.3)
    assert len(got) == 1


async def test_nothing_is_sent_without_a_topic(ntfy):
    server, got = ntfy
    n = Notifier(Settings(data={"alerts": {"server": server}}))
    n(alert())
    await asyncio.sleep(0.2)
    assert not got
    with pytest.raises(ValueError):
        await n.send("Hi", "there")


async def test_unreachable_server_is_reported(unused_tcp_port):
    n = Notifier(Settings(data={"alerts": {"server": f"http://127.0.0.1:{unused_tcp_port}", "topic": "x"}}))
    with pytest.raises(ConnectionError):
        await n.send("Hi", "there")
