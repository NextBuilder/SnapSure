import json
import struct

import pytest

from tests.conftest import WEB

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect

ISLAND = ":root { --sat: 59px; --sab: 34px; }"


@pytest.fixture(scope="module")
def pw():
    with playwright.sync_playwright() as p:
        yield p


@pytest.fixture(scope="module")
def safari(pw):
    try:
        b = pw.webkit.launch()
    except Exception:
        pytest.skip("WebKit is not installed")
    yield b
    b.close()


def open_page(pw, safari, url, device=None, **context):
    ctx = safari.new_context(**(pw.devices[device] if device else {}), **context)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_function("window.snapsure && document.querySelectorAll('#heads .head').length === 4")
    page.evaluate("snapsure.setPlaying(false)")
    return page, errors


def no_sideways_scroll(page):
    return page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", head[16:24])


def test_home_screen_app_metadata():
    html = (WEB / "index.html").read_text()
    for tag in (
        'name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"',
        'name="apple-mobile-web-app-capable" content="yes"',
        'name="apple-mobile-web-app-status-bar-style"',
        'name="apple-mobile-web-app-title" content="SnapSure"',
        'name="theme-color"',
        'rel="apple-touch-icon" href="assets/icon-180.png"',
        'rel="manifest" href="manifest.json"',
    ):
        assert tag in html
    manifest = json.loads((WEB / "manifest.json").read_text())
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "./"
    assert png_size(WEB / "assets/icon-180.png") == (180, 180)
    for icon in manifest["icons"]:
        w, h = png_size(WEB / icon["src"])
        assert f"{w}x{h}" == icon["sizes"]


def test_iphone_portrait(pw, safari, site):
    page, errors = open_page(pw, safari, site, "iPhone 15 Pro")
    assert no_sideways_scroll(page)
    for tab in page.locator(".tabs a").all():
        assert tab.bounding_box()["height"] >= 44
    page.locator("#heads .head").nth(1).tap()
    sheet = page.locator("#tool-sheet .sheet")
    expect(sheet).to_be_visible()
    sheet.evaluate("e => Promise.all(e.getAnimations().map(a => a.finished))")
    box = sheet.bounding_box()
    assert box["y"] >= 0 and box["y"] + box["height"] <= page.viewport_size["height"]
    assert not errors
    page.context.close()


def test_iphone_landscape(pw, safari, site):
    page, errors = open_page(pw, safari, site, "iPhone 15 Pro landscape")
    assert no_sideways_scroll(page)
    page.locator('.tabs a[data-tab="fixes"]').tap()
    expect(page.locator("#view-fixes")).to_be_visible()
    assert not errors
    page.context.close()


def test_dynamic_island_and_home_indicator_are_kept_clear(pw, safari, site):
    page, _ = open_page(pw, safari, site, "iPhone 15 Pro")
    page.add_style_tag(content=ISLAND)
    nav = page.locator(".nav").bounding_box()
    dock = page.locator(".dock").bounding_box()
    assert nav["y"] >= 59
    assert page.viewport_size["height"] - (dock["y"] + dock["height"]) >= 34
    assert page.evaluate("getComputedStyle(document.body, '::before').height") == "59px"
    page.locator("#heads .head").nth(1).tap()
    sheet = page.locator("#tool-sheet .sheet")
    sheet.evaluate("e => Promise.all(e.getAnimations().map(a => a.finished))")
    box = sheet.bounding_box()
    assert box["y"] >= 59 and box["y"] + box["height"] <= page.viewport_size["height"] - 34
    page.keyboard.press("Escape")
    page.evaluate("scrollTo(0, 900)")
    page.wait_for_function("scrollY > 0")
    assert page.locator(".nav").bounding_box()["y"] >= 59
    page.context.close()


def test_mac_safari(pw, safari, site):
    page, errors = open_page(pw, safari, site, viewport={"width": 1440, "height": 900}, device_scale_factor=2)
    assert no_sideways_scroll(page)
    layout = page.locator(".layout").evaluate("e => getComputedStyle(e).gridTemplateColumns.split(' ').length")
    assert layout == 2
    page.locator('.tabs a[data-tab="activity"]').click()
    expect(page.locator("#view-activity")).to_be_visible()
    assert not errors
    page.context.close()


def test_new_screens_fit_an_iphone(pw, safari, site):
    page, errors = open_page(pw, safari, site, "iPhone 15 Pro")
    page.add_style_tag(content=ISLAND)
    page.locator('.tabs a[data-tab="check"]').tap()
    expect(page.locator("#view-check")).to_be_visible()
    page.locator("#check-files [data-plan]").first.tap()
    expect(page.locator("#check-out .verdict")).to_be_visible()
    assert no_sideways_scroll(page)
    page.locator("#open-settings").tap()
    sheet = page.locator("#set-sheet .sheet")
    expect(sheet).to_be_visible()
    sheet.evaluate("e => Promise.all(e.getAnimations().map(a => a.finished))")
    box = sheet.bounding_box()
    assert box["y"] >= 59 and box["y"] + box["height"] <= page.viewport_size["height"] - 34
    page.locator("#st-test").tap()
    toast = page.locator("#toast")
    expect(toast).to_be_visible()
    toast.evaluate("e => Promise.all(e.getAnimations().map(a => a.finished))")
    assert toast.bounding_box()["y"] >= 59
    assert not errors
    page.context.close()
