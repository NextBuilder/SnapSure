import asyncio
import logging
import time

import aiohttp

log = logging.getLogger("snapsure.notify")

PRIORITY = {"error": 5, "warn": 4, "ok": 3, "info": 3}
TAGS = {"error": ["rotating_light"], "warn": ["warning"], "ok": ["white_check_mark"], "info": ["wrench"]}


class Notifier:
    def __init__(self, settings, cooldown=900.0):
        self.settings = settings
        self.cooldown = cooldown
        self.recent = {}
        self.tasks = set()
        self.sent = []

    def __call__(self, alert):
        cfg = self.settings.alerts
        if not cfg["topic"] or alert["kind"] not in cfg["events"]:
            return
        key = (alert["kind"], alert["tool"], alert["title"])
        now = time.monotonic()
        if now - self.recent.get(key, -self.cooldown) < self.cooldown:
            return
        self.recent[key] = now
        try:
            task = asyncio.get_running_loop().create_task(self.send(alert["title"], alert["text"], alert["level"]))
        except RuntimeError:
            return
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def send(self, title, text, level="info"):
        cfg = self.settings.alerts
        if not cfg["topic"]:
            raise ValueError("Add an alert topic first")
        body = {"topic": cfg["topic"], "title": title, "message": text, "priority": PRIORITY.get(level, 3), "tags": TAGS.get(level, [])}
        try:
            async with (
                aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session,
                session.post(cfg["server"], json=body) as res,
            ):
                if res.status >= 400:
                    raise ConnectionError(f"The alert server answered {res.status}")
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            log.warning("Alert not sent: %s", err)
            raise ConnectionError("Couldn't reach the alert server") from err
        self.sent.append(body)
        return body
