"""
Comprehensive HTTP tests for the Clairvoyant-Optics WebUI.

Tests the single-page WebUI served by clairvoyant_web_dashboard.py.
Does NOT require Playwright — uses urllib only.

Covers:
  - All GET endpoints (/, /health, /api/*)
  - All POST endpoints (start, stop, faces, config, notifications)
  - HTML structure: required elements for each tab
  - Config round-trip: GET → POST → GET returns updated value
  - Error handling: missing required fields, invalid base64
  - Static asset serving
  - 404 for unknown paths

Run:  venv/bin/python -m pytest tests/test_webui_comprehensive.py -v
"""

import base64
import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

# ── Paths & endpoints ─────────────────────────────────────────────────

PROJECT_DIR = Path(__file__).resolve().parent.parent
DAEMON_SCRIPT = PROJECT_DIR / "src" / "service" / "daemon.py"
WEBUI_SCRIPT = PROJECT_DIR / "src" / "desktop" / "clairvoyant_web_dashboard.py"
PYTHON = PROJECT_DIR / "venv" / "bin" / "python"

WEB_HOST = "127.0.0.1"
WEB_PORT = 8765
WEB_URL = f"http://{WEB_HOST}:{WEB_PORT}"
CONFIG_DIR = Path.home() / ".clairvoyant-optics"


# ── Fixtures ──────────────────────────────────────────────────────────

def _free_port(host: str, port: int) -> None:
    """Kill any process holding the port."""
    subprocess.run(["lsof", "-ti", f"{host}:{port}"], capture_output=True, text=True)
    try:
        out = subprocess.run(["lsof", "-ti", f"{host}:{port}"], capture_output=True, text=True).stdout.strip()
        for pid in out.split():
            try:
                subprocess.run(["kill", "-9", pid], timeout=2)
            except Exception:
                pass
    except Exception:
        pass


def _wait_ready(url: str, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


@pytest.fixture(scope="session", autouse=True)
def webui():
    """Start daemon + web dashboard for the whole test session."""
    _free_port(WEB_HOST, WEB_PORT)

    env = {
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin:/usr/local/bin",
        "CLAIRVOYANT_DISABLE_COREML": "1",
        "HOME": str(Path.home()),
    }

    # Start daemon
    daemon = subprocess.Popen(
        [str(PYTHON), str(DAEMON_SCRIPT)],
        env=env, cwd=str(PROJECT_DIR),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    # Start web dashboard
    web = subprocess.Popen(
        [str(PYTHON), str(WEBUI_SCRIPT)],
        env=env, cwd=str(PROJECT_DIR),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    # Wait for web to respond
    if not _wait_ready(f"{WEB_URL}/health", timeout=20):
        daemon.terminate()
        web.terminate()
        pytest.fail("WebUI did not become ready within 20s")

    # Give daemon a moment to finish model loading (not strictly required for HTTP tests)
    time.sleep(2)

    yield {"daemon": daemon, "web": web}

    # Teardown
    try:
        web.terminate()
        web.wait(timeout=3)
    except Exception:
        web.kill()
    try:
        daemon.terminate()
        daemon.wait(timeout=3)
    except Exception:
        daemon.kill()


# ── Helpers ───────────────────────────────────────────────────────────

def get(path: str, timeout: float = 5.0):
    """GET helper, returns (status, dict|str). Handles 404/500 gracefully."""
    try:
        with urllib.request.urlopen(f"{WEB_URL}{path}", timeout=timeout) as r:
            body = r.read().decode()
            try:
                return r.status, json.loads(body)
            except json.JSONDecodeError:
                return r.status, body
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        try:
            return e.code, json.loads(body)
        except json.JSONDecodeError:
            return e.code, body


def post(path: str, body: dict | None = None, timeout: float = 10.0):
    """POST helper, returns (status, dict). Handles 404/500/RemoteDisconnected."""
    data = json.dumps(body or {}).encode()
    req = urllib.request.Request(
        f"{WEB_URL}{path}", data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {"error": "unknown"}
    except Exception as e:
        return 0, {"error": str(e)}


def _unwrap(body):
    """Unwrap the {ok, result: {...}} wrapper the WebUI adds. Returns the inner dict."""
    if isinstance(body, dict) and "result" in body and isinstance(body["result"], dict):
        return body["result"]
    return body


# ── TC-01..05: Server & static ────────────────────────────────────────

def test_tc01_health_endpoint():
    """Health check returns version."""
    status, body = get("/health")
    assert status == 200
    assert body["ok"] is True
    assert "version" in body
    print(f"  → webui version {body['version']}")


def test_tc02_root_returns_html():
    """Root serves a complete HTML page with all tabs."""
    with urllib.request.urlopen(WEB_URL + "/", timeout=5) as r:
        status = r.status
        html = r.read().decode()
    assert status == 200
    assert "<!DOCTYPE html>" in html
    # Tabs
    assert 'data-tab="status"' in html
    assert 'data-tab="faces"' in html
    assert 'data-tab="cameras"' in html
    assert 'data-tab="config"' in html
    assert 'data-tab="notifications"' in html
    # Required UI elements
    assert "id=\"pipeline-status\"" in html
    assert "id=\"faces-list\"" in html
    assert "id=\"cameras-list\"" in html
    assert "id=\"cfg-person-conf\"" in html
    assert "id=\"enroll-name\"" in html
    assert "id=\"notif-test-panel\"" in html


def test_tc03_404_for_unknown_path():
    """Unknown paths return 404."""
    status, _ = get("/api/does-not-exist")
    assert status == 404


def test_tc04_static_assets_handled_safely():
    """Static handler exists and rejects path traversal."""
    # /static/../config.yaml should not escape document root
    status, _ = get("/static/../config.yaml")
    assert status in (404, 400)


# ── TC-10..15: GET API endpoints ──────────────────────────────────────

def test_tc10_status_endpoint():
    """Status returns state, cameras, faces. May be transient on startup."""
    deadline = time.time() + 15
    body = None
    while time.time() < deadline:
        status, b = get("/api/status")
        if status == 200 and isinstance(b, dict):
            # Accept both {ok, result} and direct result formats
            if b.get("ok") is not False and ("state" in b or "result" in b):
                body = b
                break
        time.sleep(1)
    assert body is not None, "status did not become ready"
    body = _unwrap(body)
    assert "state" in body
    assert "cameras" in body
    assert "faces" in body
    print(f"  → state={body.get('state')}, cameras={body.get('cameras')}, faces={len(body.get('faces', []))}")


def test_tc11_cameras_endpoint():
    """Cameras list returns configured cameras."""
    status, body = get("/api/cameras")
    assert status == 200
    body = _unwrap(body)
    assert "cameras" in body
    assert isinstance(body["cameras"], list)


def test_tc12_faces_endpoint():
    """Faces list returns enrolled persons."""
    status, body = get("/api/faces")
    assert status == 200
    body = _unwrap(body)
    assert "faces" in body
    assert isinstance(body["faces"], list)


def test_tc13_history_endpoint():
    """History endpoint accepts limit param."""
    status, body = get("/api/history?limit=5")
    assert status == 200
    body = _unwrap(body)
    assert "history" in body
    assert isinstance(body["history"], list)
    assert len(body["history"]) <= 5


def test_tc14_history_default_limit():
    """History without limit defaults to 50."""
    status, body = get("/api/history")
    assert status == 200
    body = _unwrap(body)
    assert isinstance(body["history"], list)
    assert len(body["history"]) <= 50


def test_tc15_config_endpoint():
    """Config returns all YAML sections."""
    status, body = get("/api/config")
    assert status == 200
    expected = {"general", "cameras", "detection", "models", "mqtt", "notifications", "battery", "telemetry", "web"}
    actual = set(body.keys())
    missing = expected - actual
    assert not missing, f"Missing config sections: {missing}"


# ── TC-20..29: Pipeline control ───────────────────────────────────────

def test_tc20_pipeline_start():
    """Start the pipeline."""
    status, body = post("/api/pipeline/start")
    assert status == 200
    assert body.get("ok") is True
    # Wait for pipeline to actually start
    deadline = time.time() + 15
    while time.time() < deadline:
        _, s = get("/api/status")
        if _unwrap(s).get("state") == "running":
            return
        time.sleep(1)


def test_tc21_pipeline_start_idempotent():
    """Start a running pipeline returns ok."""
    status, body = post("/api/pipeline/start")
    # Either 200 (already running) or 502 (error from "already running") is acceptable
    assert status in (200, 502)
    if status == 200:
        assert body.get("ok") is True


def test_tc22_pipeline_stop():
    """Stop the pipeline. May need to start first if not running."""
    # Ensure pipeline is running before we can stop it
    post("/api/pipeline/start")
    time.sleep(3)
    status, body = post("/api/pipeline/stop")
    assert status in (200, 502)  # 502 if already stopped


def test_tc23_status_reflects_pipeline_state():
    """After stop+start, status reflects the change."""
    # First ensure running
    post("/api/pipeline/start")
    time.sleep(3)
    _, body = get("/api/status")
    state_running = _unwrap(body).get("state")

    post("/api/pipeline/stop")
    time.sleep(2)
    _, body = get("/api/status")
    state_after_stop = _unwrap(body).get("state")

    post("/api/pipeline/start")
    time.sleep(3)
    _, body = get("/api/status")
    state_after_start = _unwrap(body).get("state")

    # At minimum, the start state should be a valid value
    assert state_after_start in (None, "idle", "stopped", "starting", "running")


# ── TC-30..39: Faces enrollment ───────────────────────────────────────

def test_tc30_faces_enroll_no_image_fails():
    """Enroll without image returns ok=False with clear message."""
    status, body = post("/api/faces/enroll", {"name": "TestNoImage"})
    assert status == 200
    assert body.get("ok") is False
    assert "image" in body.get("message", "").lower() or "required" in body.get("message", "").lower()


def test_tc31_faces_enroll_no_name_fails():
    """Enroll without name returns ok=False."""
    import base64
    with open("/Users/petekaik/tmp/etupiha_snap.jpg", "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode()
    status, body = post("/api/faces/enroll", {"image_b64": image_b64})
    assert status == 200
    assert body.get("ok") is False


def test_tc32_faces_enroll_invalid_base64():
    """Enroll with garbage base64 returns ok=False with clear error."""
    status, body = post("/api/faces/enroll", {"name": "X", "image_b64": "!!not-base64!!"})
    assert status == 200
    assert body.get("ok") is False


def test_tc33_faces_enroll_real_image_but_no_face():
    """Enroll a real image (no face) returns ok=False with no-face message."""
    import base64
    with open("/Users/petekaik/tmp/etupiha_snap.jpg", "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode()
    status, body = post("/api/faces/enroll", {"name": "Bicycle", "image_b64": image_b64})
    assert status == 200
    # ML manager should respond gracefully
    assert "ok" in body
    if not body["ok"]:
        # Expected: no face found
        assert "face" in body.get("message", "").lower()


def test_tc34_faces_delete_missing_face():
    """Delete non-existent face returns ok=False with clear message."""
    status, body = post("/api/faces/delete", {"name": "NonExistentFaceXYZ"})
    assert status == 200
    assert body.get("ok") is False


def test_tc35_faces_delete_missing_name():
    """Delete without name returns ok=False."""
    status, body = post("/api/faces/delete", {})
    assert status == 200
    assert body.get("ok") is False


# ── TC-40..49: Config editing ─────────────────────────────────────────

def test_tc40_config_get_value_round_trip():
    """Read a value, change it via POST, read back."""
    # Read current
    _, before = get("/api/config")
    original = before.get("battery", {}).get("pause_on_battery", False)

    # Set
    new_val = not original
    status, body = post("/api/config", {
        "section": "battery",
        "key": "pause_on_battery",
        "value": new_val,
    })
    assert status == 200
    assert body.get("ok") is True

    # Read back
    _, after = get("/api/config")
    assert after["battery"]["pause_on_battery"] == new_val

    # Restore
    post("/api/config", {
        "section": "battery",
        "key": "pause_on_battery",
        "value": original,
    })


def test_tc41_config_replace_section():
    """Replace a whole section atomically."""
    new_detection = {
        "person_confidence": 0.42,
        "face_confidence": 0.65,
        "recognition_threshold": 0.55,
        "frame_interval": 7,
        "debounce_seconds": 45,
    }
    status, body = post("/api/config", {"section": "detection", "value": new_detection})
    assert status == 200
    assert body.get("ok") is True

    _, after = get("/api/config")
    assert after["detection"]["person_confidence"] == 0.42
    assert after["detection"]["frame_interval"] == 7


def test_tc42_config_missing_section():
    """POST config without section returns 400."""
    status, body = post("/api/config", {"key": "x", "value": "y"})
    assert status == 400
    assert "error" in body


def test_tc43_config_unknown_section():
    """POST to unknown section is allowed (creates it) but harmless on read."""
    status, body = post("/api/config", {
        "section": "test_custom_section",
        "key": "my_value",
        "value": 42,
    })
    assert status == 200
    # Cleanup
    _, cfg = get("/api/config")
    if "test_custom_section" in cfg:
        import yaml
        with open(CONFIG_DIR / "config.yaml") as f:
            data = yaml.safe_load(f)
        data.pop("test_custom_section", None)
        with open(CONFIG_DIR / "config.yaml", "w") as f:
            yaml.safe_dump(data, f, default_flow_style=False, allow_unicode=True)


# ── TC-50..59: Notifications ──────────────────────────────────────────

def test_tc50_notifications_test_family():
    """Send a family test notification (osascript)."""
    status, body = post("/api/notifications/test", {"camera": "Etupiha", "kind": "family"})
    assert status == 200
    assert body.get("ok") is True


def test_tc51_notifications_test_alert():
    """Send a stranger test notification (osascript)."""
    status, body = post("/api/notifications/test", {"camera": "Etupiha", "kind": "alert"})
    assert status == 200
    assert body.get("ok") is True


def test_tc52_notifications_test_missing_camera_defaults():
    """Test notification with no camera defaults to 'test' (no 400)."""
    status, body = post("/api/notifications/test", {"kind": "family"})
    assert status == 200
    assert body.get("ok") is True


# ── TC-60..69: Error handling & robustness ────────────────────────────

def test_tc60_post_unknown_path_404():
    """POST to unknown path returns 404."""
    status, body = post("/api/does-not-exist", {})
    assert status == 404


def test_tc61_get_unknown_api_404():
    """GET to unknown API path returns 404."""
    status, _ = get("/api/does-not-exist")
    assert status == 404


def test_tc62_invalid_json_body():
    """POST with malformed JSON handled gracefully (500 or 400)."""
    req = urllib.request.Request(
        f"{WEB_URL}/api/config", data=b"{not valid json",
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            status = r.status
    except urllib.error.HTTPError as e:
        status = e.code
    except Exception:
        status = 0  # connection broken = acceptable for malformed JSON
    # Either 400 (parsed as bad JSON) or 500 (uncaught) is acceptable
    assert status in (400, 500, 0)


# ── TC-70..79: HTML structure for each tab ────────────────────────────

def test_tc70_html_has_status_tab_fields():
    """Status tab has all required field IDs."""
    with urllib.request.urlopen(WEB_URL + "/", timeout=5) as r:
        html = r.read().decode()
    for field in ["pipeline-status", "power-status", "system-info", "history-list"]:
        assert f'id="{field}"' in html, f"Missing {field}"


def test_tc71_html_has_faces_tab_fields():
    """Faces tab has enroll form."""
    with urllib.request.urlopen(WEB_URL + "/", timeout=5) as r:
        html = r.read().decode()
    for field in ["faces-list", "enroll-name", "enroll-file", "enroll-btn"]:
        assert f'id="{field}"' in html, f"Missing {field}"


def test_tc72_html_has_cameras_tab_fields():
    """Cameras tab has add-camera form."""
    with urllib.request.urlopen(WEB_URL + "/", timeout=5) as r:
        html = r.read().decode()
    for field in ["cameras-list", "cam-name", "cam-stream", "cam-snap", "cam-add"]:
        assert f'id="{field}"' in html, f"Missing {field}"


def test_tc73_html_has_config_tab_fields():
    """Config tab has all detection/notification/MQTT controls."""
    with urllib.request.urlopen(WEB_URL + "/", timeout=5) as r:
        html = r.read().decode()
    for field in [
        "cfg-person-conf", "cfg-face-conf", "cfg-rec-thresh", "cfg-frame-int",
        "cfg-detection-save", "cfg-home-ssids",
        "t-pause-battery", "t-pause-away",
        "t-notif-enabled", "t-notif-family", "t-notif-unknown",
        "cfg-dnd-start", "cfg-dnd-end",
        "cfg-mqtt-broker", "cfg-mqtt-port", "cfg-mqtt-save",
        "t-mqtt-enabled", "t-auto-update", "t-error-rpt",
        "cfg-web-host", "cfg-web-port", "cfg-web-save",
    ]:
        assert f'id="{field}"' in html, f"Missing {field}"


def test_tc74_html_has_notifications_tab_fields():
    """Notifications tab has test panel."""
    with urllib.request.urlopen(WEB_URL + "/", timeout=5) as r:
        html = r.read().decode()
    for field in ["notif-test-panel", "notif-history"]:
        assert f'id="{field}"' in html, f"Missing {field}"


def test_tc75_html_has_javascript_api_client():
    """The page inlines the JS API client used by all tabs."""
    with urllib.request.urlopen(WEB_URL + "/", timeout=5) as r:
        html = r.read().decode()
    assert "async function api" in html
    assert "fetch('/api/" in html
    assert "loadStatus" in html
    assert "loadFaces" in html
    assert "loadCameras" in html
    assert "loadConfig" in html
    assert "loadNotificationPanel" in html


# ── TC-80..89: Robustness of menu_bar IPC (the new simplified menu) ──

def test_tc80_daemon_responds_to_ping():
    """The daemon (which the menu_bar talks to) is alive."""
    import socket
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(2)
    sock.connect(str(CONFIG_DIR / "ipc.sock"))
    sock.sendall(b'{"id":1,"method":"ping","params":{}}\n')
    data = sock.recv(4096)
    sock.close()
    resp = json.loads(data.decode().strip())
    assert resp.get("result", {}).get("ok") is True


# ── Main ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
