"""
End-to-end tests that hit the BUNDLED .app at
/Applications/Clairvoyant-Optics.app.

These tests verify the bundle is genuinely self-contained — that the
launcher scripts (Contents/MacOS/*) actually work and the daemon
inside the bundle can find all its dependencies (site-packages, src/,
ML models).

Run AFTER build_app.sh:
    venv/bin/python -m pytest tests/test_bundled_app.py -v

This test launches the bundled daemon and web-dashboard in a fixture,
then exercises the HTTP API the same way test_webui_comprehensive.py
does. The point is not to re-test the API (that's the other suite)
but to confirm the bundle is wired correctly.
"""

import os
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

BUNDLE = Path("/Applications/Clairvoyant-Optics.app")
RESOURCES = BUNDLE / "Contents" / "Resources"
SITE_PACKAGES = RESOURCES / "lib" / "python3.12" / "site-packages"
SYSTEM_PY = "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12"

WEB_URL = "http://127.0.0.1:8765"
DAEMON_SOCK = "/Users/petekaik/.clairvoyant-optics/ipc.sock"


# ── Bundled asset existence ───────────────────────────────────────────

class TestBundleStructure:
    """The bundle must contain the right files in the right places."""

    def test_bundle_exists(self):
        assert BUNDLE.exists(), f"{BUNDLE} not found"
        assert BUNDLE.is_dir()

    def test_info_plist_version(self):
        import plistlib
        with open(BUNDLE / "Contents" / "Info.plist", "rb") as f:
            plist = plistlib.load(f)
        assert plist["CFBundleShortVersionString"] == "5.8.0"
        assert plist["CFBundleVersion"] == "580"
        assert plist["CFBundleIdentifier"] == "fi.kaikkonen.clairvoyant-optics"
        assert plist["LSUIElement"] is True

    def test_bundled_daemon_is_up_to_date(self):
        """Bundled src/service/daemon.py must use src.version.VERSION (no duplicate)."""
        text = (SITE_PACKAGES / "src" / "service" / "daemon.py").read_text()
        assert 'VERSION = "5.' not in text, "daemon.py has hardcoded VERSION — should import from src.version"
        assert "from src.version import VERSION" in text

    def test_bundled_version_is_current(self):
        v = (SITE_PACKAGES / "src" / "version.py").read_text()
        assert 'VERSION = "5.8.0"' in v

    def test_bundled_web_dashboard_has_no_jinja(self):
        """Single-page WebUI: no Jinja2 templates, just a DASHBOARD_HTML constant."""
        text = (SITE_PACKAGES / "src" / "desktop" / "clairvoyant_web_dashboard.py").read_text()
        assert "DASHBOARD_HTML = r'''" in text or "DASHBOARD_HTML = r\"\"\"" in text
        # No Jinja
        assert "from jinja2 import" not in text or "Jinja2" not in text.split("def main")[0]

    def test_bundled_menu_bar_simplified(self):
        """menu_bar.py should not have _on_start/_on_settings (only Open Web UI)."""
        text = (SITE_PACKAGES / "src" / "desktop" / "menu_bar.py").read_text()
        assert "def _on_start" not in text
        assert "def _on_settings" not in text
        assert "Open Web Dashboard" in text

    def test_no_swiftui_settings_app_bundled(self):
        """SwiftUI Settings.app should not be in the bundle."""
        assert not (RESOURCES / "Settings.app").exists()

    def test_no_old_web_templates_bundled(self):
        """Jinja2 templates directory must not exist in the bundle."""
        assert not (RESOURCES / "lib" / "python3.12" / "site-packages" / "src" / "web").exists()

    def test_launchers_present(self):
        for name in ("Clairvoyant-Optics", "clairvoyantd", "menu_bar", "webui"):
            p = BUNDLE / "Contents" / "MacOS" / name
            assert p.exists(), f"launcher {name} missing"
            assert os.access(p, os.X_OK), f"launcher {name} not executable"

    def test_models_present(self):
        models_dir = RESOURCES / "Models"
        assert models_dir.exists()
        # At least yolov8n
        assert (models_dir / "yolov8n.onnx").exists()

    def test_assets_present(self):
        assets = RESOURCES / "assets"
        assert assets.exists()
        for f in ("eye_22.png", "eye_44.png", "eye_88.png", "icon.icns"):
            assert (assets / f).exists(), f"missing asset: {f}"

    def test_appicon_icns_present(self):
        assert (RESOURCES / "AppIcon.icns").exists()

    def test_site_packages_have_key_modules(self):
        """Critical third-party modules must be in the bundle."""
        for mod in ("onnxruntime", "rumps", "cv2", "yaml", "numpy", "requests",
                    "insightface", "ultralytics", "torch"):
            has_mod = (
                (SITE_PACKAGES / mod.replace(".", "/") / "__init__.py").exists()
                or (SITE_PACKAGES / f"{mod}.dist-info").exists()
                or (SITE_PACKAGES / mod).exists()
            )
            assert has_mod, f"module {mod} not bundled"


# ── Live integration: launch the bundled daemon + web-dashboard ───────

def _kill_all():
    os.system("pkill -9 -f daemon.py 2>/dev/null")
    os.system("pkill -9 -f clairvoyant_web_dashboard 2>/dev/null")
    os.system("lsof -ti:8765 | xargs kill -9 2>/dev/null")


def _wait_sock(path: str, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if os.path.exists(path):
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(1)
                s.connect(path)
                s.close()
                return True
            except (ConnectionRefusedError, FileNotFoundError, OSError):
                pass
        time.sleep(0.3)
    return False


def _wait_port(host: str, port: int, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(1)
            s.connect((host, port))
            s.close()
            return True
        except (ConnectionRefusedError, OSError):
            time.sleep(0.3)
    return False


def _ipc_call(method: str, params: dict | None = None) -> dict:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(10)
    s.connect(DAEMON_SOCK)
    msg = '{"id":1,"method":"' + method + '","params":' + json.dumps(params or {}) + '}\n'
    s.sendall(msg.encode())
    data = b""
    while True:
        chunk = s.recv(8192)
        if not chunk:
            break
        data += chunk
        if b"\n" in data:
            break
    s.close()
    return json.loads(data.decode().strip().split("\n")[0])


import json  # placed after helpers for readability


@pytest.fixture(scope="module")
def bundled_stack():
    """Launch the bundled daemon and bundled web-dashboard for the test module."""
    _kill_all()
    time.sleep(1)

    env = {
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin:/usr/local/bin",
        "PYTHONPATH": str(SITE_PACKAGES),
        "CLAIRVOYANT_DISABLE_COREML": "1",
    }

    daemon = subprocess.Popen(
        [SYSTEM_PY, str(SITE_PACKAGES / "src" / "service" / "daemon.py")],
        env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    assert _wait_sock(DAEMON_SOCK, timeout=20), "bundled daemon did not start"

    web = subprocess.Popen(
        [SYSTEM_PY, str(SITE_PACKAGES / "src" / "desktop" / "clairvoyant_web_dashboard.py")],
        env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    assert _wait_port("127.0.0.1", 8765, timeout=20), "bundled web-dashboard did not bind 8765"

    yield

    web.terminate()
    daemon.terminate()
    time.sleep(1)
    web.kill()
    daemon.kill()


# ── Live tests against the bundled stack ──────────────────────────────

class TestBundledLive:
    """Confirm the bundled daemon and WebUI actually respond."""

    def test_bundled_daemon_ping(self, bundled_stack):
        r = _ipc_call("ping")
        assert r["result"]["version"] == "5.8.0"

    def test_bundled_daemon_can_start_pipeline(self, bundled_stack):
        r = _ipc_call("start")
        assert "result" in r
        # Pipeline takes ~5s to come up
        time.sleep(8)
        status = _ipc_call("status")
        assert status["result"]["state"] in ("running", "starting")
        _ipc_call("stop")

    def test_bundled_web_health(self, bundled_stack):
        with urllib.request.urlopen(WEB_URL + "/health", timeout=5) as r:
            data = json.loads(r.read().decode())
        assert data["version"] == "5.8.0"
        assert data["ok"] is True

    def test_bundled_web_status(self, bundled_stack):
        with urllib.request.urlopen(WEB_URL + "/api/status", timeout=5) as r:
            data = json.loads(r.read().decode())
        # wrapped or direct, both shapes have "result" with state
        body = data.get("result", data)
        assert "state" in body
        assert "version" in body
        assert body["version"] == "5.8.0"

    def test_bundled_web_config(self, bundled_stack):
        with urllib.request.urlopen(WEB_URL + "/api/config", timeout=5) as r:
            data = json.loads(r.read().decode())
        # All sections present
        for section in ("cameras", "detection", "notifications", "battery", "web"):
            assert section in data, f"section {section} missing"

    def test_bundled_web_html(self, bundled_stack):
        """The HTML served by the bundle has all 5 tabs."""
        with urllib.request.urlopen(WEB_URL + "/", timeout=5) as r:
            html = r.read().decode()
        for tab in ("status", "faces", "cameras", "config", "notifications"):
            assert f'data-tab="{tab}"' in html, f"tab {tab} missing"


# ── Live UI UAT: open the bundled WebUI in Safari and take screenshots ─

@pytest.fixture(scope="module")
def safari_screenshots(bundled_stack):
    """Open the WebUI in Safari (via the bundle's URL) and capture each tab."""
    import subprocess as sp

    os.system("pkill -9 -f Safari 2>/dev/null")
    time.sleep(2)

    results = {}
    for tab in ("status", "faces", "cameras", "config", "notifications"):
        url = f"{WEB_URL}/?t={int(time.time())}#{tab}"
        sp.run(["open", "-a", "Safari", url], capture_output=True, timeout=5)
        time.sleep(5)
        out = f"/Users/petekaik/tmp/peekaboo/2026-07-05/bundled-{tab}.png"
        os.makedirs(os.path.dirname(out), exist_ok=True)
        r = sp.run(
            ["/tmp/peekaboo-macos-universal/peekaboo", "image",
             "--mode", "screen", "--path", out],
            capture_output=True, text=True, timeout=15,
        )
        results[tab] = out if os.path.exists(out) else None
        os.system("caffeinate -u -t 30 < /dev/null > /dev/null 2>&1 &")
        time.sleep(1)

    yield results
    os.system("pkill -9 -f Safari 2>/dev/null")


class TestBundledUATScreenshots:
    """Each tab in the bundled WebUI must render successfully."""

    @pytest.mark.parametrize("tab", ["status", "faces", "cameras", "config", "notifications"])
    def test_tab_screenshot_exists(self, safari_screenshots, tab):
        path = safari_screenshots.get(tab)
        assert path, f"no screenshot for tab {tab}"
        assert os.path.exists(path), f"screenshot missing: {path}"
        # File should be > 50KB (real Safari render, not blank)
        size = os.path.getsize(path)
        assert size > 50_000, f"screenshot too small ({size} bytes): {path}"
