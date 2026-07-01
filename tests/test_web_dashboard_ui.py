#!/usr/bin/env python3
"""Clairvoyant-Optics v5.6.3 — Web Dashboard UI testit (FP-1).

Testaa oikeaa UI:ta: HTML-renderöinti, template-rakenne, staattiset
tiedostot, näkyvät elementit, semanttinen rakenne.

Kerros: E2E (HTTP-integraatio) — ei selaimta, mutta palvelimen
oikeaa vastauunta.
"""

import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC = REPO_ROOT / "src"
DASHBOARD = SRC / "desktop" / "clairvoyant_web_dashboard.py"
TEMPLATES = SRC / "web" / "templates"
STATIC = SRC / "web" / "static"


# ── Helperit ─────────────────────────────────────────────────────────────

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_for_server(port: int, timeout: float = 5.0) -> bool:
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
def server():
    """Käynnistä web-dashboard testiportissa."""
    port = _free_port()
    env = {
        **__import__("os").environ,
        "CLAIRVOYANT_WEB_HOST": "127.0.0.1",
        "CLAIRVOYANT_WEB_PORT": str(port),
    }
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
            pytest.fail(
                f"Web dashboard ei käynnistynyt portissa {port}\n"
                f"stdout: {stdout.decode(errors='replace')}\n"
                f"stderr: {stderr.decode(errors='replace')}"
            )
        yield port
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()


# ── Staattisten tiedostojen olemassaolo ──────────────────────────────────

def test_templates_directory_exists():
    """Template-hakemiston on oltava olemassa (FP-1)."""
    assert TEMPLATES.exists(), f"templates-hakemisto puuttuu: {TEMPLATES}"


def test_templates_directory_not_empty():
    """Template-hakemistossa on oltava oikeita .html-tiedostoja."""
    if not TEMPLATES.exists():
        pytest.skip("templates-hakemisto puuttuu — tätä testataan FP-1 RED-vaiheessa")
    html_files = list(TEMPLATES.glob("*.html"))
    assert len(html_files) > 0, f"templates-hakemisto on tyhjä: {TEMPLATES}"


def test_static_directory_exists():
    """Static-hakemiston on oltava olemassa."""
    assert STATIC.exists(), f"static-hakemisto puuttuu: {STATIC}"


def test_static_css_exists():
    """CSS-tiedoston on oltava static-hakemistossa."""
    if not STATIC.exists():
        pytest.skip("static-hakemisto puuttuu")
    css_files = list(STATIC.rglob("*.css"))
    assert len(css_files) > 0, "CSS-tiedostoja ei löydy static-hakemistosta"


def test_base_template_exists():
    """base.html-template täytyy olla (layout-perusta)."""
    if not TEMPLATES.exists():
        pytest.skip("templates-hakemisto puuttuu")
    assert (TEMPLATES / "base.html").exists(), "base.html puuttuu"


def test_index_template_exists():
    """index.html-template täytyy olla (dashboard-sivu)."""
    if not TEMPLATES.exists():
        pytest.skip("templates-hakemisto puuttuu")
    assert (TEMPLATES / "index.html").exists(), "index.html puuttuu"


# ── HTTP-vastaukset ──────────────────────────────────────────────────────

def test_index_returns_200(server):
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/", timeout=2) as r:
        assert r.status == 200


def test_index_returns_html(server):
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/", timeout=2) as r:
        ct = r.headers.get("Content-Type", "")
        assert "text/html" in ct, f"Content-Type ei ole HTML: {ct}"


def test_index_contains_doctype(server):
    """Vastauksessa on oltava <!DOCTYPE html> — validi HTML5."""
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/", timeout=2) as r:
        body = r.read().decode("utf-8")
        assert "<!DOCTYPE html>" in body or "<!doctype html>" in body.lower(), (
            "Vastauksesta puuttuu DOCTYPE — ei ole validi HTML5"
        )


def test_index_contains_dashboard_root(server):
    """UI:ssa on oltava tunnistettava root-elementti dashboardille."""
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/", timeout=2) as r:
        body = r.read().decode("utf-8")
        # Joko id="dashboard" tai class="dashboard" tai <main>-elementti
        has_root = (
            'id="dashboard"' in body
            or 'id="status-badge"' in body
            or "<main" in body
        )
        assert has_root, "Dashboard root -elementtiä ei löydy"


def test_index_contains_status_indicator(server):
    """UI:ssa on oltava tila-indikaattori."""
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/", timeout=2) as r:
        body = r.read().decode("utf-8")
        assert "status" in body.lower(), "Tila-indikaattoria ei löydy UI:sta"


def test_index_contains_camera_section(server):
    """UI:ssa on oltava kamerapaaneli."""
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/", timeout=2) as r:
        body = r.read().decode("utf-8")
        assert "camera" in body.lower(), "Kamerapaanellia ei löydy UI:sta"


def test_index_contains_version(server):
    """UI:n on näytettävä versio."""
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/", timeout=2) as r:
        body = r.read().decode("utf-8")
        # versionumero X.Y.Z
        import re
        assert re.search(r"5\.\d+\.\d+", body), "Versionumeroa ei löydy UI:sta"


def test_index_uses_template_files_not_inline_constants(server):
    """FP-1: HTML:n on tultava template-tiedostosta, ei olla monoliittinen vakio.

    Heuristiikka: palvelimen vastauksen pitäisi sisältää template-blokkeja
    ({% ... %}) TAI tiedoston polku -viittauksia (esim. base.html).
    """
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/", timeout=2) as r:
        body = r.read().decode("utf-8")
        # Joko Jinja2-blokkeja tai viittaus template-tiedostoon
        has_template = (
            "{%" in body
            or "{% extends" in body
            or "{% block" in body
            or "/static/" in body
        )
        assert has_template, (
            "HTML näyttää olevan monoliittinen vakio — "
            "FP-1 vaatii template-rakenteen (Jinja2 tai static-linkitys)"
        )


def test_health_endpoint(server):
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/health", timeout=2) as r:
        assert r.status == 200
        data = json.loads(r.read().decode("utf-8"))
        assert data.get("ok") is True


def test_404_returns_404(server):
    """Tuntematon polku palauttaa 404:n."""
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{server}/nonexistent", timeout=2)
        pytest.fail("Odotettiin 404:ää, sain vastauksen")
    except urllib.error.HTTPError as e:
        assert e.code == 404


# ── Static-tiedostojen tarjoilu ──────────────────────────────────────────

def test_static_css_served(server):
    """CSS-tiedosto on saatavilla /static/-polun kautta."""
    if not STATIC.exists():
        pytest.skip("static-hakemisto puuttuu")
    css_files = list(STATIC.rglob("*.css"))
    if not css_files:
        pytest.skip("CSS-tiedostoja ei ole")
    rel = css_files[0].relative_to(STATIC)
    url = f"http://127.0.0.1:{server}/static/{rel}"
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            assert r.status == 200
            ct = r.headers.get("Content-Type", "")
            assert "css" in ct or "text" in ct, f"CSS Content-Type väärä: {ct}"
    except urllib.error.HTTPError as e:
        pytest.fail(f"CSS-tiedosto {url} palautti {e.code}")


# ── Sisällön laatu (HIG-ystävällisyys) ──────────────────────────────────

def test_index_has_lang_attribute(server):
    """HTML:n on määritelty kieli (HIG: saavutettavuus)."""
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/", timeout=2) as r:
        body = r.read().decode("utf-8")
        assert "<html" in body and 'lang="' in body, (
            "HTML-elementissä ei ole lang-attribuuttia — saavutettavuuspuute"
        )


def test_index_has_viewport_meta(server):
    """Responsiivinen layout vaatii viewport-meta-tagin."""
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/", timeout=2) as r:
        body = r.read().decode("utf-8")
        assert "viewport" in body, "viewport-meta puuttuu — ei responsiivinen"


def test_index_supports_dark_mode(server):
    """UI:n on tuettava dark modea (HIG vaatimus macOS:lle)."""
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/", timeout=2) as r:
        body = r.read().decode("utf-8")
        has_dark = (
            "prefers-color-scheme" in body
            or "data-theme" in body
            or "dark" in body.lower()
        )
        assert has_dark, "Dark mode -tukea ei löydy"


def test_index_uses_sf_fonts(server):
    """macOS HIG: SF Pro / system-ui fontit."""
    with urllib.request.urlopen(f"http://127.0.0.1:{server}/", timeout=2) as r:
        body = r.read().decode("utf-8")
        has_sf = (
            "-apple-system" in body
            or "BlinkMacSystemFont" in body
            or "SF Pro" in body
            or "system-ui" in body
        )
        assert has_sf, "SF Pro / system-fontit puuttuvat — ei macOS-native"
