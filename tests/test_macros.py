import re
from pathlib import Path

import jinja2
import pytest

CFG = Path(__file__).resolve().parent.parent / "klipper" / "snapsure.cfg"


class KlipperError(Exception):
    pass


def macros():
    out, name, lines = {}, None, []
    for raw in CFG.read_text().splitlines():
        header = re.match(r"\[gcode_macro (\w+)\]", raw)
        if header:
            if name:
                out[name] = "\n".join(lines)
            name, lines = header.group(1), []
        elif name and raw.startswith("  "):
            lines.append(raw[2:])
    out[name] = "\n".join(lines)
    return out


def run(macro, printer):
    env = jinja2.Environment("{%", "%}", "{", "}")

    def action_raise_error(msg):
        raise KlipperError(msg)

    text = env.from_string(macros()[macro]).render(printer=printer, action_raise_error=action_raise_error)
    return [line.strip() for line in text.splitlines() if line.strip()]


def tool(state, **extra):
    pins = {"PARKED": (1, 0, 0), "ACTIVATE": (0, 1, 1), "UNKNOWN": (0, 0, 0)}[state]
    return {
        "state": state,
        "park_pin": pins[0],
        "active_pin": pins[1],
        "grab_valid_pin": pins[2],
        "switch_count": 10,
        "retry_count": 0,
        "error_count": 0,
        **extra,
    }


def machine(*states):
    return {f"extruder{'' if i == 0 else i}": tool(s) for i, s in enumerate(states)}


def test_both_macros_are_defined():
    assert set(macros()) == {"SNAPSURE_CHECK", "SNAPSURE_SAFE_RESUME"}


def test_safe_resume_resumes_when_seated():
    out = run("SNAPSURE_SAFE_RESUME", machine("ACTIVATE", "PARKED", "PARKED", "PARKED"))
    assert out[-1] == "RESUME"


def test_safe_resume_resumes_with_every_toolhead_docked():
    assert run("SNAPSURE_SAFE_RESUME", machine("PARKED", "PARKED", "PARKED", "PARKED"))[-1] == "RESUME"


def test_safe_resume_refuses_a_loose_toolhead():
    with pytest.raises(KlipperError, match="reseat extruder1"):
        run("SNAPSURE_SAFE_RESUME", machine("PARKED", "UNKNOWN", "PARKED", "PARKED"))


def test_safe_resume_refuses_two_on_the_carriage():
    with pytest.raises(KlipperError, match="more than one toolhead"):
        run("SNAPSURE_SAFE_RESUME", machine("ACTIVATE", "ACTIVATE", "PARKED", "PARKED"))


def test_safe_resume_handles_fewer_toolheads():
    assert run("SNAPSURE_SAFE_RESUME", machine("ACTIVATE", "PARKED"))[-1] == "RESUME"


def test_check_reports_every_toolhead():
    out = run("SNAPSURE_CHECK", machine("ACTIVATE", "PARKED", "PARKED", "UNKNOWN"))
    assert len(out) == 4
    assert out[0].startswith('RESPOND MSG="extruder: ACTIVATE')
    assert "swaps=10" in out[3]
