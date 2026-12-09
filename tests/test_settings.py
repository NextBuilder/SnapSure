import json

import pytest

from snapsure.settings import Settings, address


def test_defaults_and_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    s = Settings.load(path)
    assert s.printer == "" and s.alerts["server"] == "https://ntfy.sh" and s.alerts["topic"] == ""
    s.update({"printer": "192.168.1.50", "name": "Workshop U1", "alerts": {"topic": "kishan-u1", "events": ["pause", "nope"]}})
    s.save()
    again = Settings.load(path)
    assert again.printer == "192.168.1.50" and again.data["name"] == "Workshop U1"
    assert again.alerts["topic"] == "kishan-u1" and again.alerts["events"] == ["pause"]
    assert json.loads(path.read_text())["printer"] == "192.168.1.50"


@pytest.mark.parametrize(
    ("patch", "message"),
    [
        ({"printer": "http://bad address"}, "IP address"),
        ({"name": ""}, "name"),
        ({"alerts": {"topic": "has spaces"}}, "topic"),
        ({"alerts": {"server": "ftp://x"}}, "http"),
    ],
)
def test_bad_values_are_rejected_without_changing_anything(patch, message):
    s = Settings()
    with pytest.raises(ValueError, match=message):
        s.update(patch)
    assert s.printer == "" and s.data["name"] == "Snapmaker U1"


def test_address_parsing():
    assert address("192.168.1.50", 7125) == ("192.168.1.50", 7125)
    assert address("192.168.1.50:7126", 7125) == ("192.168.1.50", 7126)
    assert address(":7130", 7130) == ("0.0.0.0", 7130)
