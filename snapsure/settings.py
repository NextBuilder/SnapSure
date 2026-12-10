import copy
import json
import os
import re

EVENTS = ("care", "pause", "check", "fixed")
DEFAULTS = {
    "printer": "",
    "docksense": "",
    "name": "Snapmaker U1",
    "alerts": {"server": "https://ntfy.sh", "topic": "", "events": list(EVENTS)},
}
HOST = re.compile(r"^[A-Za-z0-9.-]{1,253}(:\d{1,5})?$")
TOPIC = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
URL = re.compile(r"^https?://[^\s/]+(/[^\s]*)?$")


def address(value, default_port):
    host, _, port = value.rpartition(":")
    return (host or "0.0.0.0", int(port or default_port)) if ":" in value else (value, default_port)


class Settings:
    def __init__(self, path=None, data=None):
        self.path = path
        self.data = copy.deepcopy(DEFAULTS)
        if data:
            self.update(data)

    @classmethod
    def load(cls, path):
        settings = cls(path)
        if path and os.path.exists(path):
            with open(path) as f:
                settings.update(json.load(f))
        return settings

    def save(self):
        if not self.path:
            return
        tmp = f"{self.path}.tmp"
        with open(tmp, "w") as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp, self.path)

    def update(self, patch):
        data = copy.deepcopy(self.data)
        if "printer" in patch:
            printer = str(patch["printer"]).strip()
            if printer and not HOST.match(printer):
                raise ValueError("Enter the printer's IP address, like 192.168.1.50")
            data["printer"] = printer
        if "docksense" in patch:
            hub = str(patch["docksense"]).strip()
            if hub and not HOST.match(hub):
                raise ValueError("Enter the DockSense Hub's address, like docksense.local or 192.168.1.60")
            data["docksense"] = hub
        if "name" in patch:
            name = str(patch["name"]).strip()
            if not 0 < len(name) <= 40:
                raise ValueError("Give the printer a name of up to 40 characters")
            data["name"] = name
        alerts = patch.get("alerts") or {}
        if "server" in alerts:
            server = str(alerts["server"]).strip().rstrip("/")
            if not URL.match(server):
                raise ValueError("The alert server must start with http:// or https://")
            data["alerts"]["server"] = server
        if "topic" in alerts:
            topic = str(alerts["topic"]).strip()
            if topic and not TOPIC.match(topic):
                raise ValueError("Use only letters, numbers, - and _ in the topic")
            data["alerts"]["topic"] = topic
        if "events" in alerts:
            events = [e for e in alerts["events"] if e in EVENTS]
            data["alerts"]["events"] = events
        self.data = data
        return self.data

    @property
    def printer(self):
        return self.data["printer"]

    @property
    def docksense(self):
        return self.data["docksense"]

    @property
    def alerts(self):
        return self.data["alerts"]
