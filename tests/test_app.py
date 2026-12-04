import functools
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect
WEB = Path(__file__).resolve().parent.parent / "snapsure" / "web"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            path = os.environ.get("SNAPSURE_CHROME", "/usr/bin/google-chrome")
            if not Path(path).exists():
                pytest.skip("No Chromium available for browser tests")
            b = p.chromium.launch(executable_path=path, args=["--no-sandbox"])
        yield b
        b.close()


@pytest.fixture(scope="module")
def site():
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = functools.partial(Quiet, directory=str(WEB))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


def open_page(browser, url, width=1366, height=860):
    page = browser.new_page(viewport={"width": width, "height": height})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "404" not in m.text else None)
    page.goto(url)
    page.wait_for_function("window.snapsure && document.querySelectorAll('#heads .head').length === 4")
    page.evaluate("snapsure.setPlaying(false)")
    return page, errors


def frame(page, n):
    page.evaluate(f"snapsure.showFrame({n})")


def last_fault(page):
    return page.evaluate("fetch('demo.json').then(r => r.json()).then(d => d.frames.findIndex(f => f.tag === 'fault'))")


def test_demo_renders_device_and_toolheads(browser, site):
    page, errors = open_page(browser, site)
    frame(page, 30)
    assert page.locator("#heads .head").count() == 4
    assert page.locator("#stage .pin").count() == 4
    assert page.locator("#conn").inner_text().strip() == "Demo"
    assert page.locator("#big").inner_text().isdigit()
    assert page.locator("#attention .row").count() >= 1
    assert page.locator("#trend svg path").count() == 2
    assert page.evaluate("document.querySelector('#stage img').naturalWidth") > 0
    assert errors == []
    page.close()


def test_tabs_switch_views(browser, site):
    page, errors = open_page(browser, site)
    frame(page, 40)
    page.click(".tabs a[data-tab='fixes']")
    expect(page.locator("#view-fixes")).to_be_visible()
    expect(page.locator("#view-device")).to_be_hidden()
    assert page.locator("#fixes details").count() >= 1
    page.locator("#fixes details summary").first.click()
    assert page.locator("#fixes details[open] .steps li").count() >= 3
    page.click(".tabs a[data-tab='activity']")
    expect(page.locator("#view-activity")).to_be_visible()
    assert page.locator("#feed li").count() >= 1
    page.click(".tabs a[data-tab='device']")
    expect(page.locator("#view-device")).to_be_visible()
    assert errors == []
    page.close()


def test_toolhead_sheet_opens_and_closes(browser, site):
    page, errors = open_page(browser, site)
    frame(page, 40)
    page.locator("#heads .head").nth(1).click()
    sheet = page.locator("#tool-sheet")
    assert sheet.is_visible()
    assert page.locator("#th-title").inner_text() == "Toolhead 2"
    assert page.locator("#tool-body .m").count() == 4
    page.keyboard.press("Escape")
    assert not sheet.is_visible()
    page.locator("#stage .pin").nth(2).click()
    assert page.locator("#th-title").inner_text() == "Toolhead 3"
    page.click("#th-close")
    assert not sheet.is_visible()
    assert errors == []
    page.close()


def test_attention_row_opens_its_fix(browser, site):
    page, errors = open_page(browser, site)
    frame(page, 40)
    page.locator("#attention .row").first.click()
    expect(page.locator("#view-fixes")).to_be_visible()
    expect(page.locator("#fixes details[open]")).to_have_count(1)
    assert errors == []
    page.close()


def test_guided_recovery_in_demo(browser, site):
    page, errors = open_page(browser, site)
    frame(page, last_fault(page))
    sheet = page.locator("#rec-sheet")
    assert sheet.is_visible()
    assert page.locator("#rec-resume").is_disabled()
    assert page.locator("#rec-checks li").filter(has_text="T2 not seated").count() == 1
    page.click("#rec-fix")
    assert page.locator("#rec-resume").is_enabled()
    page.click("#rec-resume")
    assert not sheet.is_visible()
    page.evaluate("snapsure.setPlaying(false)")
    assert errors == []
    page.close()


def test_phone_layout_has_no_horizontal_scroll(browser, site):
    page, errors = open_page(browser, site, 375, 812)
    frame(page, 40)
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    page.locator("#heads .head").first.click()
    assert page.locator("#tool-sheet").is_visible()
    assert errors == []
    page.close()


def test_live_mode_against_digital_twin(browser, tmp_path):
    twin_port, app_port = free_port(), free_port()
    env = {**os.environ, "PYTHONPATH": str(WEB.parent.parent)}
    snapsure = [sys.executable, "-m", "snapsure"]
    twin = subprocess.Popen([*snapsure, "twin", "--speed", "200", "--listen", f"127.0.0.1:{twin_port}"], env=env)
    run = ["run", "--printer", f"127.0.0.1:{twin_port}", "--listen", f"127.0.0.1:{app_port}", "--data", str(tmp_path / "state.json")]
    core = subprocess.Popen([*snapsure, *run], env=env)
    try:
        url = f"http://127.0.0.1:{app_port}/"
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", app_port), 0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        page = browser.new_page(viewport={"width": 1366, "height": 860})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.wait_for_function("document.querySelectorAll('#heads .head').length === 4", timeout=20000)
        page.wait_for_function("document.getElementById('conn').innerText.includes('Live')", timeout=20000)
        assert page.locator("#player").is_hidden()
        assert errors == []
        page.close()
    finally:
        for proc in (core, twin):
            proc.terminate()
            proc.wait(10)
