#!/usr/bin/env python3
"""Clairvoyant-Optics v5.6.3 — Web Dashboard Playwright UI testit (FP-1).

Oikea selaimrenderöinti: näkyvyys, klikkaus, kontrasti, dark mode,
responsiivisuus, saavutettavuus. WCAG 2.1 AA -vaatimusten mukaisesti.

Vaatii: playwright + chromium asennettu (venv/bin/python -m playwright install chromium).
"""

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD = REPO_ROOT / "src" / "desktop" / "clairvoyant_web_dashboard.py"


# ── Server fixture ───────────────────────────────────────────────────────

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_for_server(port: int, timeout: float = 5.0) -> bool:
    import urllib.request
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=0.5) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.1)
    return False


@pytest.fixture(scope="module")
def dashboard_url():
    port = _free_port()
    env = {**os.environ, "CLAIRVOYANT_WEB_HOST": "127.0.0.1", "CLAIRVOYANT_WEB_PORT": str(port)}
    proc = subprocess.Popen(
        [sys.executable, str(DASHBOARD)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        if not _wait_for_server(port):
            proc.terminate()
            stdout, stderr = proc.communicate(timeout=2)
            pytest.fail(f"Server ei käynnistynyt: stderr={stderr.decode(errors='replace')}")
        yield f"http://127.0.0.1:{port}"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        yield browser
        browser.close()


@pytest.fixture()
def page(browser, dashboard_url):
    """Fresh context per test (state isolation)."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    page.goto(dashboard_url, wait_until="networkidle", timeout=10000)
    yield page
    ctx.close()


# ── Peruskäännös testit ──────────────────────────────────────────────────

def test_page_loads_with_200(page):
    """HEAD-pyyntö palvelimelle on 200."""
    response = page.request.get(page.url)
    assert response.status == 200


def test_dashboard_title(page):
    """Sivun <title> on järkevä."""
    title = page.title()
    assert "Clairvoyant" in title


def test_h1_visible(page):
    """Sivulla on näkyvä H1-otsikko."""
    h1 = page.locator("h1")
    assert h1.is_visible(), "H1-otsikko ei näy"
    text = h1.text_content() or ""
    assert "Clairvoyant" in text


def test_status_indicator_rendered(page):
    """Status-badge on renderöity ja näkyvissä (aloitus disconnected-tilassa)."""
    badge = page.locator('[data-testid="status-badge"]')
    assert badge.is_visible(), "Status-badge ei näy"
    # Anna JS-aikaa täyttää badge
    page.wait_for_timeout(500)
    text = badge.text_content() or ""
    assert len(text) > 0, "Status-badge on tyhjä"


def test_system_status_card_visible(page):
    """System Status -kortti on näkyvissä."""
    card = page.locator('[data-testid="system-status-card"]')
    assert card.is_visible()


def test_cameras_card_visible(page):
    """Cameras-kortti on näkyvissä."""
    card = page.locator('[data-testid="cameras-card"]')
    assert card.is_visible()


def test_actions_card_visible(page):
    """Actions-kortti (theme toggle, refresh) on näkyvissä."""
    card = page.locator('[data-testid="actions-card"]')
    assert card.is_visible()


# ── Dark mode -testi (HIG) ───────────────────────────────────────────────

def test_theme_toggle_button_exists(page):
    """Theme-toggle-nappi on olemassa."""
    btn = page.locator('[data-testid="theme-toggle"]')
    assert btn.count() == 1
    assert btn.is_visible()


def test_theme_toggle_changes_attribute(page):
    """Theme-toggle vaihtaa data-theme-attribuutin."""
    page.evaluate("localStorage.removeItem('clairvoyant-theme')")
    page.reload(wait_until="networkidle")
    initial = page.evaluate("document.documentElement.getAttribute('data-theme')")
    btn = page.locator('[data-testid="theme-toggle"]')
    btn.click()
    page.wait_for_timeout(200)
    after = page.evaluate("document.documentElement.getAttribute('data-theme')")
    assert initial != after, f"Theme ei vaihtunut: {initial} == {after}"


def test_theme_toggle_updates_aria_pressed(page):
    """ARIA aria-pressed päivittyy dark/light -tilan mukaan (saavutettavuus)."""
    page.evaluate("localStorage.setItem('clairvoyant-theme', 'light')")
    page.reload(wait_until="networkidle")
    btn = page.locator('[data-testid="theme-toggle"]')
    initial_pressed = btn.get_attribute("aria-pressed")
    btn.click()
    page.wait_for_timeout(200)
    after_pressed = btn.get_attribute("aria-pressed")
    assert initial_pressed != after_pressed, "aria-pressed ei päivittynyt"


def test_dark_mode_uses_dark_colors(page):
    """Dark mode -tilassa body-tausta on tumma."""
    page.evaluate("localStorage.setItem('clairvoyant-theme', 'dark')")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(300)
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    # rgb()-muoto: tummat värit r,g,b kaikki < 60
    m = re.match(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", bg)
    assert m, f"Body bg ei ole rgb(): {bg}"
    r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
    assert r < 60 and g < 60 and b < 70, f"Dark mode -tausta ei ole tumma: {bg}"


def test_light_mode_uses_light_colors(page):
    """Light mode -tilassa body-tausta on vaalea."""
    page.evaluate("localStorage.setItem('clairvoyant-theme', 'light')")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(300)
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    m = re.match(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", bg)
    assert m
    r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
    assert r > 200 and g > 200 and b > 200, f"Light mode -tausta ei ole vaalea: {bg}"


# ── Kontrasti (WCAG 2.1 AA) ─────────────────────────────────────────────

def _luminance(rgb_str: str) -> float:
    """WCAG luminance rgb()-stringille."""
    m = re.match(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", rgb_str)
    if not m:
        return 1.0
    r, g, b = [int(m.group(i)) / 255.0 for i in (1, 2, 3)]
    def to_linear(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * to_linear(r) + 0.7152 * to_linear(g) + 0.0722 * to_linear(b)


def _contrast(c1: str, c2: str) -> float:
    """WCAG contrast ratio kahden värin välillä."""
    l1, l2 = _luminance(c1), _luminance(c2)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def test_text_contrast_meets_wcag_aa_in_dark(page):
    """Tekstin ja taustan kontrasti on ≥ 4.5:1 dark mode -tilassa (WCAG AA)."""
    page.evaluate("localStorage.setItem('clairvoyant-theme', 'dark')")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(300)
    text_color = page.evaluate("getComputedStyle(document.body).color")
    bg_color = page.evaluate("getComputedStyle(document.body).backgroundColor")
    ratio = _contrast(text_color, bg_color)
    assert ratio >= 4.5, f"Kontrasti liian matala dark: {ratio:.2f}:1 (teksti={text_color}, bg={bg_color})"


def test_text_contrast_meets_wcag_aa_in_light(page):
    """Kontrasti light mode -tilassa on ≥ 4.5:1."""
    page.evaluate("localStorage.setItem('clairvoyant-theme', 'light')")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(300)
    text_color = page.evaluate("getComputedStyle(document.body).color")
    bg_color = page.evaluate("getComputedStyle(document.body).backgroundColor")
    ratio = _contrast(text_color, bg_color)
    assert ratio >= 4.5, f"Kontrasti liian matala light: {ratio:.2f}:1"


# ── Responsiivisuus ──────────────────────────────────────────────────────

def test_responsive_mobile_viewport(browser, dashboard_url):
    """Mobiilikoossa layout ei hajoa."""
    ctx = browser.new_context(viewport={"width": 375, "height": 667})
    page = ctx.new_page()
    page.goto(dashboard_url, wait_until="networkidle", timeout=10000)
    page.wait_for_timeout(300)
    # Ei saa olla vaakasuuntaista ylivuotoa
    body_width = page.evaluate("document.body.scrollWidth")
    viewport_width = page.evaluate("window.innerWidth")
    assert body_width <= viewport_width + 2, f"Vaakavuoto mobiilissa: {body_width} > {viewport_width}"
    ctx.close()


def test_responsive_tablet_viewport(browser, dashboard_url):
    """Tablettikoko toimii."""
    ctx = browser.new_context(viewport={"width": 768, "height": 1024})
    page = ctx.new_page()
    page.goto(dashboard_url, wait_until="networkidle", timeout=10000)
    page.wait_for_timeout(300)
    # H1 näkyy
    assert page.locator("h1").is_visible()
    ctx.close()


def test_responsive_desktop_viewport(browser, dashboard_url):
    """Desktop-näkymä toimii (1280x800)."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    page.goto(dashboard_url, wait_until="networkidle", timeout=10000)
    page.wait_for_timeout(300)
    cards = page.locator(".card")
    assert cards.count() >= 3
    ctx.close()


# ── Interaktiot ──────────────────────────────────────────────────────────

def test_refresh_button_is_clickable(page):
    """Refresh-nappi on klikattavissa eikä kaada UI:ta."""
    btn = page.locator('[data-testid="refresh-btn"]')
    assert btn.is_visible()
    assert btn.is_enabled()
    btn.click()
    page.wait_for_timeout(500)
    # UI ei saa kaatua — H1 yhä näkyvissä
    assert page.locator("h1").is_visible()


def test_keyboard_focus_visible(page):
    """Tab-näppäimellä fokus liikkuu ja focus-visible näkyy."""
    page.keyboard.press("Tab")
    page.wait_for_timeout(100)
    # Jokin elementti on fokusoituna
    focused = page.evaluate("document.activeElement.tagName")
    assert focused not in ("BODY", "HTML"), f"Tab ei siirtänyt fokusta: {focused}"


def test_aria_labels_present(page):
    """Interaktiivisilla elementeillä on aria-label (saavutettavuus)."""
    theme_btn = page.locator('[data-testid="theme-toggle"]')
    refresh_btn = page.locator('[data-testid="refresh-btn"]')
    assert theme_btn.get_attribute("aria-label"), "Theme buttonilta puuttuu aria-label"
    assert refresh_btn.get_attribute("aria-label"), "Refresh buttonilta puuttuu aria-label"


# ── HTML:n validiteetti ─────────────────────────────────────────────────

def test_page_has_doctype(page):
    """Sivulla on HTML5 DOCTYPE."""
    doctype = page.evaluate("document.doctype.name")
    assert doctype == "html", f"DOCTYPE ei ole html: {doctype}"


def test_page_has_lang_attribute(page):
    """HTML-elementillä on lang-attribuutti."""
    lang = page.evaluate("document.documentElement.lang")
    assert lang, "lang-attribuutti puuttuu"


def test_no_console_errors_on_load(browser, dashboard_url):
    """Sivun latauksessa ei tule JS-virheitä (FP-1 laadunvarmistus)."""
    ctx = browser.new_context()
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.goto(dashboard_url, wait_until="networkidle", timeout=10000)
    page.wait_for_timeout(500)
    # Salli vain fetch-epäonnistumiset (daemon ei käynnissä testissä)
    real_errors = [e for e in errors if "Failed to fetch" not in e and "fetch" not in e.lower()]
    assert not real_errors, f"JS-virheitä latauksessa: {real_errors}"
    ctx.close()
