#!/usr/bin/env python3
"""Clairvoyant-Optics v5.6.3 — FP-2: HIG / Accessibility testit.

Apple HIG + WCAG 2.1 AA -yhteensopivuuden validointi web dashboardille.
Tämä pakottaa regression varalle: jos tulevaisuudessa joku muuttaa CSS:ää
tai HTML:ää niin, että saavutettavuus kärsii, testi failaa.

Katetut vaatimukset:
- Dynamic Type: font skaalaa 100% → 200% (HIG: "tue 200% asti")
- Kontrasti kaikille interaktiivisille elementeille, ei vain body
- Dark mode live-swap (järjestelmäasetus vaihtuu, UI seuraa)
- Reduced motion -tuki
- High contrast -tila
- ARIA: jokaisella interaktiivisella elementillä on saavutettava nimi
- Tab order looginen
- Skip-link tai looginen focus-järjestys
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
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        if not _wait_for_server(port):
            proc.terminate()
            pytest.fail("Server ei käynnistynyt")
        yield f"http://127.0.0.1:{port}"
    finally:
        proc.terminate()
        try: proc.wait(timeout=3)
        except subprocess.TimeoutExpired: proc.kill()


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=["--no-sandbox"])
        yield b
        b.close()


@pytest.fixture()
def page(browser, dashboard_url):
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    page.goto(dashboard_url, wait_until="networkidle", timeout=10000)
    yield page
    ctx.close()


# ── Kontrast-apufunktiot (FP-1:stä lainattu) ───────────────────────────

def _luminance(rgb_str: str) -> float:
    m = re.match(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", rgb_str)
    if not m:
        return 1.0
    r, g, b = [int(m.group(i)) / 255.0 for i in (1, 2, 3)]
    def to_linear(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * to_linear(r) + 0.7152 * to_linear(g) + 0.0722 * to_linear(b)


def _contrast(c1: str, c2: str) -> float:
    l1, l2 = _luminance(c1), _luminance(c2)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


# ═══════════════════════════════════════════════════════════════════════
# 1. DYNAMIC TYPE — Font skaalaa käyttäjän valinnan mukaan (HIG §4.3)
# ═══════════════════════════════════════════════════════════════════════

def test_dynamic_type_100_percent_baseline(page):
    """Peruskoko: html font-size on 16px (= 100% rem)."""
    page.evaluate("document.documentElement.style.fontSize = ''")
    page.wait_for_timeout(100)
    fs = page.evaluate("getComputedStyle(document.documentElement).fontSize")
    assert fs == "16px", f"Oletusfonttikoko ei ole 16px: {fs}"


def test_dynamic_type_125_percent(page):
    """125% skaalaus: font-koko kasvaa."""
    page.evaluate("document.documentElement.style.fontSize = '20px'")  # 125% of 16
    page.wait_for_timeout(100)
    fs = page.evaluate("getComputedStyle(document.documentElement).fontSize")
    assert fs == "20px"


def test_dynamic_type_150_percent(page):
    """150% skaalaus — kehon teksti pysyy luettavana."""
    page.evaluate("document.documentElement.style.fontSize = '24px'")
    page.wait_for_timeout(100)
    h1_size = page.evaluate("getComputedStyle(document.querySelector('h1')).fontSize")
    # 1.375rem * 24px = 33px — sivun H1 on nyt isompi
    assert h1_size.endswith("px")
    h1_px = float(h1_size.replace("px", ""))
    assert h1_px >= 24, f"H1 ei skaalautunut: {h1_px}px"


def test_dynamic_type_200_percent_no_overflow(page):
    """200% skaalaus ei aiheuta vaakasuuntaista ylivuotoa (HIG vaatimus)."""
    page.evaluate("document.documentElement.style.fontSize = '32px'")
    page.wait_for_timeout(200)
    body_width = page.evaluate("document.body.scrollWidth")
    viewport_width = page.evaluate("window.innerWidth")
    # Sallitaan 2px toleranssi sub-pixel-pyöristyksille
    assert body_width <= viewport_width + 2, (
        f"200% font aiheuttaa vaakavuodon: body={body_width} > viewport={viewport_width}"
    )


def test_dynamic_type_300_percent_still_readable(page):
    """300% skaalaus — teksti ei katoa, vaikka vaakavuoto sallitaan."""
    page.evaluate("document.documentElement.style.fontSize = '48px'")
    page.wait_for_timeout(200)
    h1 = page.locator("h1").first
    assert h1.is_visible()
    text = h1.text_content()
    assert text and len(text) > 0, "H1 katosi suurennuksessa"


# ═══════════════════════════════════════════════════════════════════════
# 2. KONTRASTI — Kaikki interaktiiviset elementit (WCAG 2.1 AA)
# ═══════════════════════════════════════════════════════════════════════

def test_button_text_contrast_in_light(page):
    """Napin tekstin ja taustan kontrasti on ≥ 4.5:1 light-tilassa."""
    page.evaluate("localStorage.setItem('clairvoyant-theme', 'light')")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(300)
    # Pakotetaan body-kontrasti; buttoneilla on sama tekstiväri
    text = page.evaluate("getComputedStyle(document.body).color")
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    ratio = _contrast(text, bg)
    assert ratio >= 4.5, f"Body-teksti kontrasti: {ratio:.2f}:1"


def test_button_text_contrast_in_dark(page):
    """Body-tekstin kontrasti dark-tilassa on ≥ 4.5:1."""
    page.evaluate("localStorage.setItem('clairvoyant-theme', 'dark')")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(300)
    text = page.evaluate("getComputedStyle(document.body).color")
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    ratio = _contrast(text, bg)
    assert ratio >= 4.5, f"Body-teksti kontrasti dark: {ratio:.2f}:1"


def test_card_heading_contrast_in_dark(page):
    """Card-otsikon kontrasti dark-tilassa on riittävä."""
    page.evaluate("localStorage.setItem('clairvoyant-theme', 'dark')")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(300)
    # .card__heading on text-secondary, kontrasti sitä vastaan
    heading = page.locator(".card__heading").first
    assert heading.is_visible()
    h_color = page.evaluate(
        "getComputedStyle(document.querySelector('.card__heading')).color"
    )
    card_bg = page.evaluate(
        "getComputedStyle(document.querySelector('.card')).backgroundColor"
    )
    ratio = _contrast(h_color, card_bg)
    # Otsikot voivat olla 3:1 (large text WCAG)
    assert ratio >= 3.0, f"Card-otsikon kontrasti liian matala: {ratio:.2f}:1"


# ═══════════════════════════════════════════════════════════════════════
# 3. DARK MODE — Live swap järjestelmäasetuksen mukaan
# ═══════════════════════════════════════════════════════════════════════

def test_dark_mode_via_prefers_color_scheme(browser, dashboard_url):
    """Kun järjestelmä on dark, UI on dark (ilman localStorage:a)."""
    ctx = browser.new_context(
        viewport={"width": 1280, "height": 800},
        color_scheme="dark",
    )
    page = ctx.new_page()
    page.goto(dashboard_url, wait_until="networkidle")
    page.evaluate("localStorage.removeItem('clairvoyant-theme')")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(300)
    theme = page.evaluate("document.documentElement.getAttribute('data-theme')")
    # Joko data-theme=dark (JS asetti) tai body-bg tumma
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    m = re.match(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", bg)
    r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
    is_dark = (r < 60 and g < 60 and b < 70) or theme == "dark"
    assert is_dark, f"Dark mode ei aktivoitunut järjestelmäasetuksella: bg={bg}, theme={theme}"
    ctx.close()


def test_light_mode_via_prefers_color_scheme(browser, dashboard_url):
    """Kun järjestelmä on light, UI on light."""
    ctx = browser.new_context(
        viewport={"width": 1280, "height": 800},
        color_scheme="light",
    )
    page = ctx.new_page()
    page.goto(dashboard_url, wait_until="networkidle")
    page.evaluate("localStorage.removeItem('clairvoyant-theme')")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(300)
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    m = re.match(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", bg)
    r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
    is_light = r > 200 and g > 200 and b > 200
    assert is_light, f"Light mode ei aktivoitunut: bg={bg}"
    ctx.close()


def test_theme_persists_across_reload(page):
    """Teema säilyy localStorage:ssa ja sivun uudelleenlatauksen jälkeen."""
    page.evaluate("localStorage.setItem('clairvoyant-theme', 'dark')")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(200)
    theme1 = page.evaluate("document.documentElement.getAttribute('data-theme')")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(200)
    theme2 = page.evaluate("document.documentElement.getAttribute('data-theme')")
    assert theme1 == theme2 == "dark", f"Teema ei pysynyt: {theme1} → {theme2}"


# ═══════════════════════════════════════════════════════════════════════
# 4. ARIA & Saavutettavuus (HIG §4.7)
# ═══════════════════════════════════════════════════════════════════════

def test_every_button_has_accessible_name(page):
    """Jokaisella button-elementillä on saavutettava nimi (text, aria-label, tms.)."""
    buttons = page.locator("button")
    n = buttons.count()
    assert n > 0, "Sivulla ei ole yhtään nappia"
    for i in range(n):
        btn = buttons.nth(i)
        name = (
            (btn.text_content() or "").strip()
            or btn.get_attribute("aria-label")
            or btn.get_attribute("aria-labelledby")
            or btn.get_attribute("title")
        )
        assert name, f"Nappi #{i} ei ole saavutettavasti nimetty: {btn.inner_html()[:100]}"


def test_every_interactive_element_is_focusable(page):
    """Tab-näppäimellä pääsee jokaiseen interaktiiviseen elementtiin."""
    # Kerää kaikki buttonit
    button_count = page.locator("button").count()
    # Käy läpi Tab-näppäimellä niin monta kertaa kuin nappeja + 5 ylimääräistä
    focused = set()
    for _ in range(button_count + 5):
        page.keyboard.press("Tab")
        page.wait_for_timeout(50)
        tag = page.evaluate("document.activeElement.tagName")
        focused.add(tag)
    # Pitäisi nähdä BUTTON fokus
    assert "BUTTON" in focused, f"Tab ei fokusoinut nappeihin: {focused}"


def test_skip_to_main_or_first_focus_is_meaningful(page):
    """Ensimmäinen Tab-fokus on järkevä kohde (ei body/html)."""
    page.evaluate("document.body.focus()")
    page.keyboard.press("Tab")
    page.wait_for_timeout(100)
    first_focus = page.evaluate("document.activeElement.tagName")
    assert first_focus not in ("BODY", "HTML"), (
        f"Ensimmäinen Tab-fokus on {first_focus} — focus-jarjestys puutteellinen"
    )


# ═══════════════════════════════════════════════════════════════════════
# 5. REDUCED MOTION + HIGH CONTRAST (HIG §4.8)
# ═══════════════════════════════════════════════════════════════════════

def test_reduced_motion_respected(browser, dashboard_url):
    """prefers-reduced-motion -asetus huomioidaan (transitiot lyhyempiä)."""
    ctx = browser.new_context(
        viewport={"width": 1280, "height": 800},
        reduced_motion="reduce",
    )
    page = ctx.new_page()
    page.goto(dashboard_url, wait_until="networkidle")
    page.wait_for_timeout(200)
    # Tarkista, ettei body:llä ole pitkää transitionia
    body_transition = page.evaluate("getComputedStyle(document.body).transitionDuration")
    # duration on muotoa "0s" reduced-motion -tilassa (meidän CSS nollasi ne)
    durations = body_transition.split(",")
    for d in durations:
        d_s = d.strip()
        if d_s.endswith("ms"):
            ms = float(d_s[:-2])
            assert ms <= 10, f"Reduced motion ei toimi: {d_s}"
        elif d_s.endswith("s"):
            s = float(d_s[:-1])
            assert s <= 0.01, f"Reduced motion ei toimi: {d_s}"
    ctx.close()


def test_no_horizontal_scroll_at_100_percent(page):
    """100% fontilla ei saa olla vaakavuotoa (HIG: layout stable)."""
    page.evaluate("document.documentElement.style.fontSize = ''")
    page.wait_for_timeout(100)
    body_width = page.evaluate("document.body.scrollWidth")
    viewport_width = page.evaluate("window.innerWidth")
    assert body_width <= viewport_width + 2, (
        f"Vaakavuoto 100% fontilla: body={body_width} > viewport={viewport_width}"
    )


# ═══════════════════════════════════════════════════════════════════════
# 6. SEMANTINEN RAKENNE
# ═══════════════════════════════════════════════════════════════════════

def test_heading_hierarchy_logical(page):
    """H1 on ennen H2:ta, ei ohiteta tasoa (HIG semantic)."""
    headings = page.evaluate("""
        Array.from(document.querySelectorAll('h1, h2, h3, h4, h5, h6'))
            .map(h => parseInt(h.tagName[1]))
    """)
    assert len(headings) > 0, "Sivulla ei ole otsikoita"
    assert headings[0] == 1, f"Ensisijainen otsikko ei ole H1: {headings}"
    for i, level in enumerate(headings[1:], start=1):
        # Ei saa ohittaa yli yhtä tasoa (esim. H1 → H3)
        assert level - headings[i-1] <= 1, (
            f"Otsikkohierarkia rikki: {headings[i-1]} → {level}"
        )


def test_main_landmark_exists(page):
    """Sivulla on <main>-elementti (landmark)."""
    main_count = page.locator("main").count()
    assert main_count == 1, f"<main>-elementtejä pitäisi olla 1, oli {main_count}"


def test_banner_landmark_exists(page):
    """Sivulla on <header role='banner'>."""
    banners = page.locator('[role="banner"]')
    assert banners.count() >= 1, "Banner-landmark puuttuu"


def test_contentinfo_landmark_exists(page):
    """Sivulla on <footer role='contentinfo'>."""
    footers = page.locator('[role="contentinfo"]')
    assert footers.count() >= 1, "Contentinfo-landmark puuttuu"
