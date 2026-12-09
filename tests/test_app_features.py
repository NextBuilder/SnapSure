import json
import os
import socket
import subprocess
import sys
import time

import pytest

from snapsure.preflight import assess, headline, scan
from snapsure.twin import Simulator
from tests.conftest import WEB
from tests.test_app import browser, free_port, open_page  # noqa: F401

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect

DEMO = json.loads((WEB / "demo.json").read_text())
FRAMES = DEMO["frames"]
FINISHED = next(i for i, f in enumerate(FRAMES) if f["tag"] == "finished")
SERVICED = next(i for i, f in enumerate(FRAMES) if f["tag"] == "serviced")
FIRST_ALERT = next(i for i, f in enumerate(FRAMES) if f["alerts"])

SAMPLES = [
    "; estimated printing time (normal mode) = 3h 12m 5s\nG28\nT0\nG1 X1\nT0\nT3 ; to black\n  t1\n;T2\n"
    "ACTIVATE_EXTRUDER EXTRUDER=extruder2\nT12\nT0\r\nM84",
    "G28\nG1 X10\nM84",
    "; estimated printing time = 1d 2h\nT1\nT2\nT1\nT2\nT3\n",
    Simulator("healthy", swaps=60).gcode(),
]


def go_frame(page, n):
    page.evaluate(f"snapsure.showFrame({n})")


@pytest.fixture
def demo(browser, site):  # noqa: F811
    page, errors = open_page(browser, site, 393, 852)
    yield page
    assert errors == []
    page.close()


@pytest.mark.parametrize("text", SAMPLES)
def test_app_reads_gcode_exactly_like_the_engine(demo, text):
    assert demo.evaluate("([t, n]) => snapsure.scanText(t, n)", [text, "part.gcode"]) == scan(text.splitlines(), "part.gcode")


@pytest.mark.parametrize("index", [0, 33, 49, FINISHED, SERVICED, len(FRAMES) - 1])
def test_app_judges_prints_exactly_like_the_engine(demo, index):
    state = FRAMES[index]
    plans = [*DEMO["plans"].values(), scan(SAMPLES[0].splitlines(), "a.gcode"), scan(SAMPLES[1].splitlines(), "b.gcode")]
    for plan in plans:
        expected = assess(plan, state)
        got = demo.evaluate("([p, s]) => { const r = snapsure.assess(p, s); return [r, snapsure.headline(r)]; }", [plan, state])
        assert got == [json.loads(json.dumps(expected)), headline(expected)]


def test_check_a_demo_print(demo):
    go_frame(demo, FINISHED)
    demo.keyboard.press("Escape")
    demo.click(".tabs a[data-tab='check']")
    expect(demo.locator("#view-check")).to_be_visible()
    demo.locator("#check-files [data-plan='snapsure_demo_followup.gcode']").click()
    expect(demo.locator("#check-out .verdict h2")).to_have_text("Service T2 first")
    expect(demo.locator("#check-out .trow")).to_have_count(4)
    demo.click("#ck-fix")
    expect(demo.locator("#view-fixes")).to_be_visible()


def test_check_a_file_from_this_device(demo, tmp_path):
    path = tmp_path / "cube.gcode"
    path.write_text(SAMPLES[3])
    demo.click(".tabs a[data-tab='check']")
    demo.set_input_files("#gfile", str(path))
    expect(demo.locator("#check-out .verdict h2")).to_have_text("Ready to print")
    swaps = scan(SAMPLES[3].splitlines())["swaps"]
    expect(demo.locator("#check-out .kpi b").first).to_have_text(f"{swaps}")


def test_binary_gcode_is_explained(demo, tmp_path):
    path = tmp_path / "part.bgcode"
    path.write_bytes(b"GCDE")
    demo.click(".tabs a[data-tab='check']")
    demo.set_input_files("#gfile", str(path))
    expect(demo.locator("#check-out")).to_contain_text("Binary G-code")


def test_print_finished_leads_to_logged_and_confirmed_fixes(demo):
    go_frame(demo, FINISHED)
    sheet = demo.locator("#done-sheet")
    expect(sheet).to_be_visible()
    expect(sheet.locator(".opt")).to_have_count(3)
    demo.click("#done-log")
    expect(sheet).to_be_hidden()
    demo.evaluate("snapsure.setPlaying(false)")
    go_frame(demo, SERVICED)
    demo.evaluate("snapsure.openTool('T2')")
    expect(demo.locator("#tool-body .svc")).to_contain_text("Checking the fix: 0 of 25 swaps")
    demo.keyboard.press("Escape")
    go_frame(demo, len(FRAMES) - 1)
    demo.evaluate("snapsure.openTool('T2')")
    expect(demo.locator("#tool-body .svc")).to_contain_text("Fixed. Health 16 → 87")


def test_check_next_print_from_the_finished_sheet(demo):
    go_frame(demo, FINISHED)
    demo.click("#done-check")
    expect(demo.locator("#view-check")).to_be_visible()
    expect(demo.locator("#check-out .verdict h2")).to_have_text("Service T2 first")


def test_maintenance_picker_suggests_the_right_fix(demo):
    go_frame(demo, 45)
    demo.locator("#heads .head").nth(1).click()
    demo.click("#th-log")
    suggested = demo.locator("#tool-body .opt", has=demo.locator(".chip"))
    expect(suggested).to_have_count(1)
    expect(suggested).to_contain_text("Cleaned and greased the latch")
    suggested.click()
    expect(demo.locator("#th-msg")).to_contain_text("logged when the print finishes")
    demo.click("#th-log")
    demo.keyboard.press("Escape")
    expect(demo.locator("#th-log")).to_be_visible()


def test_new_alerts_appear_as_a_banner(demo):
    go_frame(demo, FIRST_ALERT - 1)
    go_frame(demo, FIRST_ALERT)
    toast = demo.locator("#toast")
    expect(toast).to_be_visible()
    expect(toast).to_contain_text(FRAMES[FIRST_ALERT]["alerts"][0]["title"])
    toast.click()
    expect(demo.locator("#tool-sheet")).to_be_visible()


def test_demo_settings_explain_and_preview_alerts(demo):
    demo.click("#open-settings")
    expect(demo.locator("#set-sheet .note")).to_contain_text("This is the demo")
    assert demo.locator("#st-printer").is_disabled()
    demo.click("#st-test")
    expect(demo.locator("#set-sheet")).to_be_hidden()
    expect(demo.locator("#toast")).to_contain_text("T2 needs service")


def test_first_run_setup_connects_checks_and_saves_alerts(browser, tmp_path):  # noqa: F811
    twin_port, app_port = free_port(), free_port()
    env = {**os.environ, "PYTHONPATH": str(WEB.parent.parent)}
    snapsure = [sys.executable, "-m", "snapsure"]
    twin = subprocess.Popen([*snapsure, "twin", "--speed", "200", "--listen", f"127.0.0.1:{twin_port}"], env=env)
    core = subprocess.Popen([*snapsure, "run", "--listen", f"127.0.0.1:{app_port}", "--data", str(tmp_path / "state.json")], env=env)
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", app_port), 0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        page = browser.new_page(viewport={"width": 393, "height": 852})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{app_port}/")
        expect(page.locator("#view-setup")).to_be_visible()
        expect(page.locator(".dock")).to_be_hidden()
        page.fill("#su-addr", f"127.0.0.1:{twin_port}")
        page.click("#su-form button[type=submit]")
        page.wait_for_function("document.querySelectorAll('#heads .head').length === 4", timeout=20000)
        expect(page.locator("#view-setup")).to_be_hidden()
        expect(page.locator("#pf")).to_contain_text("This print", timeout=20000)
        page.click(".tabs a[data-tab='check']")
        page.locator("#check-files [data-file]").first.click()
        expect(page.locator("#check-out .kpi b").first).to_have_text("2,401", timeout=20000)
        page.click("#open-settings")
        page.fill("#st-topic", "snapsure-browser-test")
        page.click("#st-save")
        expect(page.locator("#st-msg")).to_have_text("Saved.")
        saved = json.loads((tmp_path / "settings.json").read_text())
        assert saved["printer"] == f"127.0.0.1:{twin_port}" and saved["alerts"]["topic"] == "snapsure-browser-test"
        assert errors == []
        page.close()
    finally:
        for proc in (core, twin):
            proc.terminate()
            proc.wait(10)
