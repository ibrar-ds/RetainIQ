"""Optional local Chrome checks. Run with the project venv and Playwright installed."""

from contextlib import contextmanager
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.components.shell import PAGES
from app.db import database
from app.demo import SAMPLE
from app.services import auth, history_csv, inventory


def check(page, secret):
    page.set_default_timeout(20000)

    def theme(name, color):
        control = page.get_by_role("button", name="Theme", exact=True)
        control.click()
        panel = page.get_by_role("group", name="Appearance")
        panel.get_by_role("button", name=name, exact=True).click()
        panel.wait_for(state="hidden")
        page.wait_for_function("""color => getComputedStyle(
            document.querySelector('[data-testid="stApp"]')).backgroundColor === color""",
            arg=color)

    page.get_by_label("Username", exact=True).wait_for()
    page.locator(".riq-mark").wait_for()
    for width in (390, 1366):
        page.set_viewport_size(dict(width=width, height=768))
        page.wait_for_timeout(350)
        form = page.locator(".st-key-access_panel").bounding_box()
        assert form and form["width"] <= min(465, width), (width, form)
        assert abs(form["x"] + form["width"]/2 - width/2) < 15, (width, form)
    def check_field_focus():
        for label in ("Username", "Password"):
            field = page.get_by_label(label, exact=True)
            field.click()
            assert field.evaluate("e => getComputedStyle(e).outlineStyle === 'none'"), label
            page.wait_for_function("""label => {
                const field = document.activeElement;
                return field.getAttribute('aria-label') === label &&
                    getComputedStyle(field.parentElement).borderColor !==
                    getComputedStyle(document.querySelector('input:not(:focus)[data-testid="stTextInputField"]').parentElement).borderColor;
            }""", arg=label)

    check_field_focus()
    theme("White", "rgb(255, 255, 255)")
    check_field_focus()
    theme("Black", "rgb(0, 0, 0)")
    check_field_focus()
    page.reload()
    page.wait_for_function("document.documentElement.dataset.riq === 'Black'")
    theme("Default", "rgb(12, 21, 35)")
    assert not page.get_by_test_id("stAppDeployButton").is_visible()
    assert not page.locator(".st-key-riq_tools").count()
    page.get_by_label("Username", exact=True).fill("Owner")
    field = page.get_by_label("Password", exact=True)
    field.fill(secret)
    field.press("Enter")
    page.get_by_role("heading", name="Dashboard", exact=True).wait_for()
    sidebar = page.locator('[data-testid="stSidebar"]')
    assert page.get_by_test_id("stApp").evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(12, 21, 35)"
    theme("Black", "rgb(0, 0, 0)")
    assert page.get_by_test_id("stDateInputField").first.evaluate(
        "e => getComputedStyle(e).backgroundColor") == "rgb(20, 20, 20)"
    theme("Default", "rgb(12, 21, 35)")

    def open_tool(name, text):
        page.get_by_role("button", name=name, exact=True).click()
        page.get_by_text(text, exact=True).first.wait_for()

    open_tool("Alerts", "Stock alerts")
    page.keyboard.press("Escape")
    open_tool("Recent activity", "Signed in")
    page.keyboard.press("Escape")
    open_tool("Quick settings", "Save my settings")
    page.get_by_text("Compare periods by default", exact=True).click()
    page.get_by_role("button", name="Save my settings").click()
    page.get_by_text("Your defaults were saved.", exact=True).wait_for()
    page.keyboard.press("Escape")
    page.wait_for_function("""() => document.querySelector(
        'input[aria-label="Compare periods"]')?.checked === false""")
    mark = sidebar.locator(".riq-mark")
    mark.wait_for()
    assert mark.bounding_box()["width"] >= 40
    assert mark.evaluate("""async e => {
        const image = new Image();
        image.src = getComputedStyle(e).backgroundImage.slice(5, -2);
        await image.decode();
        return image.naturalWidth > 0;
    }""")
    page.get_by_role("button", name="Theme", exact=True).click()
    page.wait_for_function("document.activeElement.value === 'Default'")
    page.keyboard.press("ArrowDown")
    assert page.evaluate("document.activeElement.value") == "White"
    page.keyboard.press("Escape")
    page.locator("#riq-options").wait_for(state="hidden")
    assert page.locator("h1").first.evaluate("e => getComputedStyle(e, '::before').content") == "none"
    for selector in ("button p", 'button [data-has-shortcut] [data-testid="stIconMaterial"]'):
        positions = sidebar.locator(selector).evaluate_all(
            "els => els.map(e => Math.round(e.getBoundingClientRect().left))")
        assert len(positions) >= len(PAGES) and len(set(positions)) == 1, positions
    skip = sidebar.get_by_role("link", name="Skip to page content")
    skip.focus()
    assert skip.bounding_box()["width"] > 10
    button = sidebar.get_by_role("button", name="Inventory", exact=True)
    button.focus()
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.innerText.includes('Sales entry')")
    page.keyboard.press("Enter")
    page.get_by_role("heading", name="Sales entry", exact=True).wait_for()
    print("Keyboard login, Tab and Enter OK", flush=True)
    page.set_viewport_size(dict(width=390, height=800))
    theme("Black", "rgb(0, 0, 0)")
    theme("Default", "rgb(12, 21, 35)")
    open_tool("Recent activity", "Dashboard defaults saved")
    page.keyboard.press("Escape")
    for name in PAGES:
        page.set_viewport_size(dict(width=1366, height=768))
        sidebar.get_by_role("button", name=name, exact=True).click()
        page.get_by_role("heading", name=name, exact=True).wait_for()
        page.wait_for_timeout(400)
        if name == "Dashboard":
            page.locator(".st-key-report_filters [data-testid='stSelectbox']").first.click()
            page.get_by_role("option", name="CSV history").click()
            page.get_by_role("button", name="Latest activity", exact=False).click()
            peak = page.locator(".riq-peak")
            peak.wait_for()
            assert "£23.00" in peak.inner_text() and "10 May" in peak.inner_text()
        if name == "Inventory":
            page.locator(".st-key-stock_show_Low button").click()
            page.locator(".st-key-stock_clear button").wait_for()
            page.get_by_role("button", name="Adjust stock").click()
            dialog = page.get_by_role("dialog")
            apply = dialog.get_by_role("button", name="Apply adjustment")
            assert apply.is_disabled()
            field = dialog.get_by_label("Quantity change", exact=True)
            field.fill("2")
            field.press("Enter")
            dialog.locator("[data-testid='stSelectbox']").click()
            page.get_by_role("option", name="Stock received").click()
            apply.click()
            page.get_by_text("Stock updated. New balance · 3", exact=True).wait_for()
        for width in (1366, 390):
            page.set_viewport_size(dict(width=width, height=800))
            page.wait_for_timeout(350)
            assert not page.locator('[data-testid="stException"]').count(), name
            heading = page.locator(".st-key-page_heading")
            assert heading.evaluate("""el => {
                const title = el.querySelector("h1").getBoundingClientRect();
                const caption = el.querySelector('[data-testid="stCaptionContainer"] p').getBoundingClientRect();
                const icon = el.querySelector('[data-testid="stMarkdownContainer"] p').getBoundingClientRect();
                return caption.top >= title.bottom && icon.width >= 40 && icon.right <= title.left;
            }"""), (name, width, "page heading")
            if name in ("Users and settings", "Help Center"):
                assert page.get_by_role("tablist").first.evaluate(
                    "el => el.scrollWidth <= el.clientWidth + 2"), (name, width, "tabs")
            if name == "Dashboard":
                cards = page.locator(".st-key-sales_summary [data-testid='stMetric']")
                assert cards.count() == 5
                boxes = cards.evaluate_all("els => els.map(e => e.getBoundingClientRect().toJSON())")
                assert len({round(box["top"]) for box in boxes}) == (1 if width == 1366 else 3)
                assert all(0 <= box["left"] < box["right"] <= width + 1 for box in boxes)
            if name == "Inventory":
                tiles = page.locator(".st-key-stock_shortcuts button")
                assert tiles.count() == 4
                tops = tiles.evaluate_all("els => els.map(e => Math.round(e.getBoundingClientRect().top))")
                assert len(set(tops)) == (1 if width == 1366 else 2)
            assert page.evaluate("""() => {
                const main = document.querySelector('[data-testid="stMain"]');
                return main.scrollWidth <= main.clientWidth + 2;
            }"""), (name, width)
        print("LAYOUT", name, flush=True)
    page.set_viewport_size(dict(width=1366, height=768))
    theme("White", "rgb(255, 255, 255)")
    sidebar.locator(".riq-account .riq-avatar").wait_for()
    sidebar.get_by_role("button", name="Sign out", exact=True).click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name="Cancel", exact=True).click()
    dialog.wait_for(state="hidden")
    sidebar.get_by_role("button", name="Sign out", exact=True).click()
    dialog.get_by_role("button", name="Yes, sign out", exact=True).click()
    page.get_by_label("Username", exact=True).wait_for()


def check_touch_and_keyboard(browser, url, secret):
    """Exercise a touch viewport, keyboard sign-in and a half-width reflow check."""
    page = browser.new_page(viewport=dict(width=390, height=844), has_touch=True,
                            is_mobile=True, device_scale_factor=2)
    page.set_default_timeout(20000)
    try:
        page.goto(url)
        username = page.get_by_role("textbox", name="Username", exact=True)
        username.wait_for()
        for _ in range(16):
            page.keyboard.press("Tab")
            if username.evaluate("el => el === document.activeElement"):
                break
        assert username.evaluate("el => el === document.activeElement")
        page.keyboard.type("Owner")
        page.keyboard.press("Tab")
        assert page.get_by_label("Password", exact=True).evaluate("el => el === document.activeElement")
        page.keyboard.type(secret)
        page.keyboard.press("Enter")
        page.get_by_role("heading", name="Dashboard", exact=True).wait_for()
        page.get_by_role("button", name="Theme", exact=True).tap()
        page.get_by_role("group", name="Appearance").get_by_role("button", name="White").tap()
        page.wait_for_function("document.documentElement.dataset.riq === 'White'")
        page.locator(".st-key-report_filters [data-testid='stSelectbox']").first.tap()
        page.get_by_role("option", name="CSV history").tap()
        page.get_by_role("button", name="Latest activity", exact=False).tap()
        page.locator(".riq-peak").wait_for()
        chart = page.locator(".st-key-sales_plot .js-plotly-plot").first
        chart.wait_for()
        for width, height in ((390, 844), (683, 384), (320, 640)):
            page.set_viewport_size(dict(width=width, height=height))
            page.wait_for_timeout(600)
            assert page.evaluate("innerWidth") == width
            assert chart.evaluate("""el => {
                const box = el.getBoundingClientRect();
                const labels = [...el.querySelectorAll('text')].filter(t => t.textContent.trim());
                return box.left >= 0 && box.right <= innerWidth+1 && labels.length > 0 &&
                    labels.every(t => {
                        const rect = t.getBoundingClientRect();
                        return rect.left >= 0 && rect.right <= innerWidth+1;
                    });
            }"""), width
            assert not page.get_by_test_id("stException").count()
        print("Keyboard sign-in, touch and chart reflow passed", flush=True)
    finally:
        page.close()


@contextmanager
def demo_directory():
    """Allow Windows to release pending file handles after the demo server exits."""
    folder = TemporaryDirectory(dir=ROOT)
    try:
        yield folder.name
    finally:
        for attempt in range(21):
            try:
                folder.cleanup()
                break
            except PermissionError as exc:
                if getattr(exc, "winerror", None) != 32 or attempt == 20:
                    raise
                time.sleep(0.25)


def run():
    with demo_directory() as temp, socket.socket() as probe:
        folder = Path(temp)
        path = folder / "demo.sqlite3"
        engine = database.engine_for(path)
        database.migrate(engine)
        secret = secrets.token_urlsafe()
        auth.create_admin(engine, "Owner", secret)
        token = auth.login(engine, "Owner", secret)
        history_csv.process(engine, token, SAMPLE, commit=True)
        inventory.save(engine, token, dict(code="A01", name="Milk", category="Dairy",
                       selling="2.20", unit="pack", opening=1, reorder_level=5, lead_days=2))
        auth.logout(engine, token)
        engine.dispose()
        script = folder / "demo.py"
        script.write_text("""from contextlib import contextmanager
from pathlib import Path
from app.db import database
from app.services import contact_mail, forecast, churn
from app.main import main
base = Path(__file__).parent
database.DATABASE = base / 'demo.sqlite3'
contact_mail.ROOT = base
forecast.FOLDER = base / 'forecast'
churn.MODELS = base / 'churn' / 'h90'
main()
""", encoding="utf-8")
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        url = f"http://127.0.0.1:{port}"
        started = time.perf_counter()
        proc = subprocess.Popen([sys.executable, "-m", "streamlit", "run", str(script),
                                 "--server.address=127.0.0.1", f"--server.port={port}",
                                 "--server.headless=true", "--server.fileWatcherType=none"],
                                cwd=ROOT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            for _ in range(80):
                if proc.poll() is not None:
                    raise RuntimeError("Demo server stopped")
                try:
                    with urlopen(url+"/_stcore/health", timeout=1) as response:
                        if response.read() == b"ok":
                            print(f"Streamlit health check passed in {time.perf_counter()-started:.2f}s", flush=True)
                            break
                except OSError:
                    time.sleep(0.25)
            else:
                raise TimeoutError("Demo server not ready")
            with sync_playwright() as driver:
                browser = driver.chromium.launch(channel="chrome", headless=True)
                try:
                    page = browser.new_page(viewport=dict(width=1366, height=768))
                    page.goto(url)
                    check(page, secret)
                    check_touch_and_keyboard(browser, url, secret)
                    print("Chrome", browser.version, "passed", flush=True)
                finally:
                    browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=15)


if __name__ == "__main__":
    run()
