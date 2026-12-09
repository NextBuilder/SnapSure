import asyncio
import ipaddress
import socket

import aiohttp


def local_hosts():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
    except OSError:
        return []
    network = ipaddress.ip_network(f"{ip}/24", strict=False)
    return [str(h) for h in network.hosts()]


async def probe(session, host, port, gate):
    async with gate:
        try:
            async with session.get(f"http://{host}:{port}/printer/info") as res:
                if res.status != 200:
                    return None
                info = (await res.json(content_type=None)).get("result", {})
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, OSError):
            return None
    address = host if port == 7125 else f"{host}:{port}"
    return {"address": address, "name": info.get("hostname") or host, "state": info.get("state", "")}


async def discover(hosts=None, port=7125, timeout=0.8):
    hosts = local_hosts() if hosts is None else hosts
    gate = asyncio.Semaphore(128)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
        found = await asyncio.gather(*(probe(session, h, port, gate) for h in hosts))
    return [f for f in found if f]
