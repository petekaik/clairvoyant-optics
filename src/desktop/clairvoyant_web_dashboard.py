#!/usr/bin/env python3
"""Clairvoyant-Optics v5.8.0 — WebUI (single-page app).

Modern, dependency-free web UI served by stdlib http.server.
All state is fetched from the daemon over IPC (Unix domain socket).

Architecture:
  - One process, one port (default 127.0.0.1:8765)
  - HTML/CSS/JS embedded as constants (no Jinja, no build step)
  - Reads daemon status, drives pipeline, edits config, manages faces
  - Spawned by menu_bar.py or by daemon (auto-start if web.enabled=true)

Endpoints:
  GET  /                       → HTML dashboard
  GET  /static/<path>          → static asset (icon, etc.)
  GET  /api/status             → {state, version, cameras[], faces[], optimizer}
  GET  /api/faces              → [{name, samples, last_seen}]
  GET  /api/history            → [{name, camera, confidence, when}] (limit=N)
  GET  /api/cameras            → [{name, stream_url, snap_url, connected, fps}]
  GET  /api/snapshot/<name>    → {image: data:image/jpeg;base64,...}
  GET  /api/config             → full config.yaml as nested dict
  POST /api/config             → {section, key?, value} — set a value or whole section
  POST /api/pipeline/start     → start pipeline
  POST /api/pipeline/stop      → stop pipeline
  POST /api/faces/enroll       → {name, image_b64} — enroll a face from base64 image
  POST /api/faces/delete       → {name} — delete an enrolled face
  POST /api/notifications/test → {camera, kind: "family"|"alert"} — fire test notification
  POST /api/notifications/dnd  → {enabled: bool} — toggle Do Not Disturb
  GET  /health                 → {ok, version}
"""

import base64
import json
import logging
import os
import sys
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs

VERSION = "5.8.0"
CONFIG_DIR = Path.home() / ".clairvoyant-optics"


# ── IPC client ─────────────────────────────────────────────────────────

def _ipc_call(method: str, params: dict | None = None, timeout: float = 10.0) -> dict | None:
    """Send a request to the daemon over the Unix domain socket IPC."""
    import socket
    sock_path = str(CONFIG_DIR / "ipc.sock")
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect(sock_path)
        msg = json.dumps({"id": "web", "method": method, "params": params or {}})
        s.sendall(msg.encode() + b"\n")
        data = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
            if b"\n" in data:
                break
        s.close()
        if data:
            return json.loads(data.decode().strip().split("\n")[0])
    except (ConnectionRefusedError, FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    return None


# ── Config helpers ─────────────────────────────────────────────────────

def _read_config_yaml() -> dict:
    """Read raw config.yaml as a dict."""
    import yaml
    config_file = CONFIG_DIR / "config.yaml"
    if not config_file.exists():
        return {}
    with open(config_file) as f:
        return yaml.safe_load(f) or {}


def _write_config_yaml(data: dict) -> None:
    """Atomically write config.yaml. Triggers daemon SIGHUP reload."""
    import yaml
    import tempfile
    import os
    config_file = CONFIG_DIR / "config.yaml"
    config_file.parent.mkdir(parents=True, exist_ok=True)

    # Atomic write: tmp + rename
    fd, tmp_path = tempfile.mkstemp(dir=config_file.parent, suffix=".yaml.tmp")
    try:
        with os.fdopen(fd, "w") as f:
            yaml.safe_dump(data, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
        os.rename(tmp_path, config_file)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise

    # Signal daemon to reload
    import signal
    pidfile = CONFIG_DIR / "daemon.pid"
    if pidfile.exists():
        try:
            pid = int(pidfile.read_text().strip())
            os.kill(pid, signal.SIGHUP)
        except (ValueError, ProcessLookupError, PermissionError):
            pass


# ── HTTP handler ───────────────────────────────────────────────────────

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Clairvoyant-Optics</title>
<style>
:root {
  --bg: #0e0e10;
  --card: #1c1c1e;
  --card-2: #252527;
  --text: #f5f5f7;
  --text-2: #98989d;
  --accent: #0a84ff;
  --green: #30d158;
  --red: #ff453a;
  --yellow: #ffd60a;
  --border: #38383a;
}
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif;
  background: var(--bg);
  color: var(--text);
  min-height: 100vh;
  font-size: 14px;
}
header {
  background: var(--card);
  padding: 16px 24px;
  border-bottom: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  position: sticky;
  top: 0;
  z-index: 10;
}
header h1 { font-size: 20px; font-weight: 700; }
header .version { font-size: 12px; color: var(--text-2); margin-left: 8px; }
.tabs { display: flex; gap: 4px; }
.tab {
  background: transparent;
  color: var(--text-2);
  border: 1px solid transparent;
  padding: 6px 14px;
  border-radius: 6px;
  font-size: 13px;
  cursor: pointer;
  font-weight: 500;
}
.tab:hover { color: var(--text); }
.tab.active { background: var(--accent); color: #fff; }
main { max-width: 1100px; margin: 0 auto; padding: 24px; }
.section { display: none; }
.section.active { display: block; }
.card {
  background: var(--card);
  border-radius: 10px;
  padding: 20px;
  margin-bottom: 16px;
  border: 1px solid var(--border);
}
.card h2 {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-2);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-bottom: 16px;
}
.row { display: flex; gap: 16px; }
.col { flex: 1; }
.stat { padding: 6px 0; display: flex; justify-content: space-between; font-size: 14px; }
.stat-label { color: var(--text-2); }
.stat-value { font-weight: 500; }
.badge {
  display: inline-block; padding: 2px 8px; border-radius: 10px;
  font-size: 11px; font-weight: 600; text-transform: uppercase;
}
.badge-green { background: var(--green); color: #000; }
.badge-yellow { background: var(--yellow); color: #000; }
.badge-red { background: var(--red); color: #fff; }
.badge-gray { background: var(--text-2); color: #fff; }
.btn {
  background: var(--accent); color: #fff; border: none;
  padding: 8px 16px; border-radius: 6px; font-size: 13px; cursor: pointer;
  font-weight: 500;
}
.btn:hover { opacity: 0.9; }
.btn:disabled { opacity: 0.5; cursor: not-allowed; }
.btn-green { background: var(--green); color: #000; }
.btn-red { background: var(--red); color: #fff; }
.btn-gray { background: var(--text-2); color: #fff; }
.btn-sm { padding: 4px 10px; font-size: 12px; }
input, select, textarea {
  background: var(--card-2);
  color: var(--text);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 6px 10px;
  font-size: 13px;
  font-family: inherit;
  width: 100%;
}
input:focus, select:focus, textarea:focus {
  outline: none;
  border-color: var(--accent);
}
label { display: block; font-size: 12px; color: var(--text-2); margin-bottom: 4px; }
.field { margin-bottom: 12px; }
.row-fields { display: flex; gap: 12px; }
.row-fields > div { flex: 1; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 8px 4px; border-bottom: 1px solid var(--border); }
th { color: var(--text-2); font-weight: 500; font-size: 12px; }
tr:last-child td { border-bottom: none; }
.empty { text-align: center; color: var(--text-2); padding: 24px; font-size: 13px; }
.toast {
  position: fixed; bottom: 24px; right: 24px; padding: 12px 20px;
  background: var(--card); border: 1px solid var(--border); border-radius: 8px;
  font-size: 13px; z-index: 100; display: none; max-width: 400px;
}
.toast.show { display: block; }
.toast.success { border-color: var(--green); }
.toast.error { border-color: var(--red); }
.toggle {
  display: inline-block; width: 36px; height: 20px; background: var(--border);
  border-radius: 10px; position: relative; cursor: pointer; transition: 0.2s;
}
.toggle.on { background: var(--green); }
.toggle::after {
  content: ''; position: absolute; left: 2px; top: 2px; width: 16px; height: 16px;
  background: #fff; border-radius: 50%; transition: 0.2s;
}
.toggle.on::after { left: 18px; }
.toolbar { display: flex; gap: 8px; margin-bottom: 16px; align-items: center; }
.toolbar input { max-width: 280px; }
.face-card {
  display: flex; align-items: center; gap: 12px; padding: 12px;
  background: var(--card-2); border-radius: 8px; margin-bottom: 8px;
}
.face-icon {
  width: 40px; height: 40px; border-radius: 50%; background: var(--accent);
  display: flex; align-items: center; justify-content: center;
  font-weight: 700; font-size: 16px; color: #fff; flex-shrink: 0;
}
.face-info { flex: 1; }
.face-name { font-weight: 600; margin-bottom: 2px; }
.face-meta { font-size: 12px; color: var(--text-2); }
.snapshot-img {
  max-width: 100%; max-height: 200px; border-radius: 6px;
  border: 1px solid var(--border); margin-top: 8px;
}
.kv-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 16px; }
</style>
</head>
<body>
<header>
  <div>
    <h1>👁 Clairvoyant-Optics</h1>
    <span class="version" id="version-badge">v—</span>
  </div>
  <div class="tabs">
    <button class="tab active" data-tab="status">Status</button>
    <button class="tab" data-tab="faces">Faces</button>
    <button class="tab" data-tab="cameras">Cameras</button>
    <button class="tab" data-tab="config">Config</button>
    <button class="tab" data-tab="notifications">Notifications</button>
  </div>
</header>

<main>

<!-- STATUS TAB -->
<div class="section active" id="sec-status">
  <div class="row">
    <div class="col">
      <div class="card">
        <h2>Pipeline</h2>
        <div id="pipeline-status">Loading…</div>
      </div>
      <div class="card">
        <h2>Power & Network</h2>
        <div id="power-status">Loading…</div>
      </div>
    </div>
    <div class="col">
      <div class="card">
        <h2>System</h2>
        <div id="system-info">Loading…</div>
      </div>
      <div class="card">
        <h2>Recent Detections</h2>
        <div id="history-list">Loading…</div>
      </div>
    </div>
  </div>
</div>

<!-- FACES TAB -->
<div class="section" id="sec-faces">
  <div class="card">
    <h2>Enrolled Persons</h2>
    <div id="faces-list">Loading…</div>
  </div>
  <div class="card">
    <h2>Add Sample Image</h2>
    <p style="color:var(--text-2); font-size:12px; margin-bottom:12px;">
      Choose a clear, well-lit photo (JPEG/PNG). Add 3-5 samples per person for best accuracy.
    </p>
    <div class="row-fields">
      <div>
        <label>Person name</label>
        <input id="enroll-name" placeholder="e.g. John Doe">
      </div>
      <div>
        <label>Sample image</label>
        <input type="file" id="enroll-file" accept="image/*">
      </div>
      <div style="flex:0; align-self:flex-end;">
        <button class="btn btn-green" id="enroll-btn">Add to Gallery</button>
      </div>
    </div>
    <div id="enroll-preview"></div>
  </div>
</div>

<!-- CAMERAS TAB -->
<div class="section" id="sec-cameras">
  <div class="card">
    <h2>Configured Cameras</h2>
    <div id="cameras-list">Loading…</div>
  </div>
  <div class="card">
    <h2>Add Camera</h2>
    <div class="row-fields">
      <div>
        <label>Name</label>
        <input id="cam-name" placeholder="Etupiha">
      </div>
      <div>
        <label>Stream URL (HLS .m3u8)</label>
        <input id="cam-stream" placeholder="http://192.0.2.20:8888/etupiha/index.m3u8">
      </div>
      <div>
        <label>Snap URL (JPEG)</label>
        <input id="cam-snap" placeholder="http://192.0.2.131/snap.jpeg">
      </div>
    </div>
    <button class="btn" id="cam-add">Add Camera</button>
  </div>
</div>

<!-- CONFIG TAB -->
<div class="section" id="sec-config">
  <div class="card">
    <h2>Detection Thresholds</h2>
    <div class="row-fields">
      <div>
        <label>Person confidence (0.0 - 1.0)</label>
        <input type="number" step="0.05" min="0" max="1" id="cfg-person-conf">
      </div>
      <div>
        <label>Face confidence (0.0 - 1.0)</label>
        <input type="number" step="0.05" min="0" max="1" id="cfg-face-conf">
      </div>
      <div>
        <label>Recognition threshold (0.0 - 1.0)</label>
        <input type="number" step="0.05" min="0" max="1" id="cfg-rec-thresh">
      </div>
      <div>
        <label>Frame interval (seconds between snapshots)</label>
        <input type="number" step="1" min="1" id="cfg-frame-int">
      </div>
    </div>
    <button class="btn" id="cfg-detection-save">Save Detection Settings</button>
  </div>

  <div class="card">
    <h2>Power Optimization</h2>
    <div class="kv-grid">
      <div>
        <label>Pause on battery</label>
        <div class="toggle" id="t-pause-battery" data-key="battery.pause_on_battery"></div>
      </div>
      <div>
        <label>Pause when away from home WiFi</label>
        <div class="toggle" id="t-pause-away" data-key="battery.pause_when_away"></div>
      </div>
    </div>
    <div class="field" style="margin-top:12px;">
      <label>Home WiFi SSIDs (comma-separated)</label>
      <input id="cfg-home-ssids" placeholder="kotiwifi, Home-5G">
      <button class="btn btn-sm" id="cfg-ssids-save" style="margin-top:8px;">Save SSIDs</button>
    </div>
  </div>

  <div class="card">
    <h2>Notifications</h2>
    <div class="kv-grid">
      <div>
        <label>Notifications enabled</label>
        <div class="toggle" id="t-notif-enabled" data-key="notifications.enabled"></div>
      </div>
      <div>
        <label>Notify on family match</label>
        <div class="toggle" id="t-notif-family" data-key="notifications.notify_on_family"></div>
      </div>
      <div>
        <label>Notify on unknown person</label>
        <div class="toggle" id="t-notif-unknown" data-key="notifications.notify_on_unknown"></div>
      </div>
      <div>
        <label>Sound on family match</label>
        <div class="toggle" id="t-sound-family" data-key="notifications.sound_family"></div>
      </div>
      <div>
        <label>Sound on alert</label>
        <div class="toggle" id="t-sound-alert" data-key="notifications.sound_alert"></div>
      </div>
    </div>
    <div class="row-fields" style="margin-top:12px;">
      <div>
        <label>Do Not Disturb from (HH:MM)</label>
        <input type="time" id="cfg-dnd-start">
      </div>
      <div>
        <label>Do Not Disturb to (HH:MM)</label>
        <input type="time" id="cfg-dnd-end">
      </div>
    </div>
    <button class="btn" id="cfg-notif-save">Save Notification Settings</button>
  </div>

  <div class="card">
    <h2>MQTT</h2>
    <div class="row-fields">
      <div>
        <label>Broker</label>
        <input id="cfg-mqtt-broker" placeholder="192.0.2.50">
      </div>
      <div>
        <label>Port</label>
        <input type="number" id="cfg-mqtt-port" value="1883">
      </div>
      <div>
        <label>Username</label>
        <input id="cfg-mqtt-user">
      </div>
      <div>
        <label>Password</label>
        <input type="password" id="cfg-mqtt-pass">
      </div>
      <div>
        <label>Topic prefix</label>
        <input id="cfg-mqtt-topic" placeholder="clairvoyant">
      </div>
    </div>
    <label style="margin-top:8px; display:inline-flex; align-items:center; gap:6px;">
      <div class="toggle" id="t-mqtt-enabled" data-key="mqtt.enabled"></div>
      Enable MQTT publishing
    </label>
    <div style="margin-top:12px;">
      <button class="btn" id="cfg-mqtt-save">Save MQTT Settings</button>
    </div>
  </div>

  <div class="card">
    <h2>Telemetry</h2>
    <div class="kv-grid">
      <div>
        <label>Auto-update check</label>
        <div class="toggle" id="t-auto-update" data-key="telemetry.auto_update"></div>
      </div>
      <div>
        <label>Error reporting</label>
        <div class="toggle" id="t-error-rpt" data-key="telemetry.error_reporting"></div>
      </div>
    </div>
  </div>

  <div class="card">
    <h2>Web Server</h2>
    <div class="row-fields">
      <div>
        <label>Host</label>
        <input id="cfg-web-host" placeholder="127.0.0.1">
      </div>
      <div>
        <label>Port</label>
        <input type="number" id="cfg-web-port" value="8765">
      </div>
    </div>
    <button class="btn" id="cfg-web-save">Save Web Settings</button>
    <p style="color:var(--text-2); font-size:12px; margin-top:8px;">
      Note: changing host/port requires restarting the web server (and daemon).
    </p>
  </div>
</div>

<!-- NOTIFICATIONS TAB -->
<div class="section" id="sec-notifications">
  <div class="card">
    <h2>Test Notifications</h2>
    <p style="color:var(--text-2); font-size:12px; margin-bottom:12px;">
      Send a test notification to verify your notification setup. This will fire a real macOS notification.
    </p>
    <div id="notif-test-panel">Loading cameras…</div>
  </div>
  <div class="card">
    <h2>Recent Notification History</h2>
    <div id="notif-history">Loading…</div>
  </div>
</div>

</main>

<div class="toast" id="toast"></div>

<script>
// ── Tab switching ────────────────────────────────────────────────
document.querySelectorAll('.tab').forEach(t => {
  t.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(x => x.classList.remove('active'));
    document.querySelectorAll('.section').forEach(x => x.classList.remove('active'));
    t.classList.add('active');
    document.getElementById('sec-' + t.dataset.tab).classList.add('active');
    history.replaceState(null, '', '#' + t.dataset.tab);
  });
});
// Read initial tab from URL hash
(function() {
  const hash = location.hash.replace('#', '');
  if (hash) {
    const t = document.querySelector(`.tab[data-tab="${hash}"]`);
    if (t) t.click();
  }
})();

// ── Toast ────────────────────────────────────────────────────────
function toast(msg, kind = 'success') {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = 'toast show ' + kind;
  setTimeout(() => t.classList.remove('show'), 4000);
}

// ── API helper ───────────────────────────────────────────────────
async function api(method, body) {
  const r = await fetch('/api/' + method, {
    method: body ? 'POST' : 'GET',
    headers: body ? {'Content-Type': 'application/json'} : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    const text = await r.text();
    throw new Error('HTTP ' + r.status + ': ' + text);
  }
  const data = await r.json();
  // Unwrap {ok, result: ...} if present, so the caller sees inner data
  if (data && typeof data === 'object' && 'result' in data && data.result !== null) {
    return data.result;
  }
  return data;
}

// Special helpers for endpoints that return lists wrapped in a key.
// These return the inner array directly so .map() works.
async function apiList(method) {
  const data = await api(method);
  if (Array.isArray(data)) return data;
  if (data && typeof data === 'object') {
    // Try common list keys
    for (const k of ['history', 'faces', 'cameras', 'results', 'items']) {
      if (Array.isArray(data[k])) return data[k];
    }
  }
  return [];
}

// ── Status tab ───────────────────────────────────────────────────
async function loadStatus() {
  try {
    const d = await api('status');
    document.getElementById('version-badge').textContent = 'v' + (d.version || '?');

    const ps = document.getElementById('pipeline-status');
    const stateClass = {running: 'badge-green', starting: 'badge-yellow', stopping: 'badge-yellow',
                        idle: 'badge-gray', error: 'badge-red', disconnected: 'badge-red'}[d.state] || 'badge-gray';
    ps.innerHTML = `
      <div class="stat"><span class="stat-label">State</span><span class="badge ${stateClass}">${d.state || '—'}</span></div>
      <div class="stat"><span class="stat-label">Active detections</span><span class="stat-value">${d.active_detections ?? 0}</span></div>
      <div class="stat"><span class="stat-label">Uptime</span><span class="stat-value">${d.uptime_seconds ? Math.round(d.uptime_seconds) + 's' : '—'}</span></div>
      <div class="stat"><span class="stat-label">Last detection</span><span class="stat-value">${d.last_detection || 'None'}</span></div>
      <div style="margin-top:12px; display:flex; gap:8px;">
        <button class="btn btn-green btn-sm" id="btn-start">▶ Start</button>
        <button class="btn btn-red btn-sm" id="btn-stop">⏸ Stop</button>
      </div>
    `;
    document.getElementById('btn-start').onclick = async () => {
      try { await api('pipeline/start'); toast('Pipeline starting…'); setTimeout(loadStatus, 1500); }
      catch (e) { toast(e.message, 'error'); }
    };
    document.getElementById('btn-stop').onclick = async () => {
      try { await api('pipeline/stop'); toast('Pipeline stopping…'); setTimeout(loadStatus, 1500); }
      catch (e) { toast(e.message, 'error'); }
    };

    const opt = d.optimizer;
    const power = document.getElementById('power-status');
    if (opt) {
      power.innerHTML = `
        <div class="stat"><span class="stat-label">Power</span><span class="stat-value">${opt.is_on_power ? '🔌 AC' : '🔋 Battery ' + (opt.battery_pct ?? '?') + '%'}</span></div>
        <div class="stat"><span class="stat-label">WiFi</span><span class="stat-value">📶 ${opt.ssid || 'Unknown'}${opt.is_home_wifi ? '' : ' ⚠'}</span></div>
        <div class="stat"><span class="stat-label">Status</span><span class="stat-value">${opt.suspended_reason || 'Active'}</span></div>
      `;
    } else {
      power.innerHTML = '<div class="empty">Optimizer unavailable</div>';
    }

    const sys = document.getElementById('system-info');
    // cameras is a dict {name: {...}}; count keys
    const camCount = d.cameras ? (Array.isArray(d.cameras) ? d.cameras.length : Object.keys(d.cameras).length) : 0;
    sys.innerHTML = `
      <div class="stat"><span class="stat-label">Cameras</span><span class="stat-value">${camCount}</span></div>
      <div class="stat"><span class="stat-label">Enrolled faces</span><span class="stat-value">${(d.faces || []).length}</span></div>
      <div class="stat"><span class="stat-label">Detections today</span><span class="stat-value">${d.detections_today || 0}</span></div>
    `;

    // History
    const hist = await apiList('history?limit=10');
    const hlist = document.getElementById('history-list');
    if (hist.length === 0) {
      hlist.innerHTML = '<div class="empty">No detections yet</div>';
    } else {
      hlist.innerHTML = hist.map(h => `
        <div class="stat">
          <span class="stat-value">${h.name}</span>
          <span class="stat-label" style="font-size:11px;">${h.camera} · ${(h.confidence * 100).toFixed(0)}% · ${new Date(h.when).toLocaleString()}</span>
        </div>
      `).join('');
    }
  } catch (e) {
    document.getElementById('pipeline-status').innerHTML = '<div class="empty">Daemon unreachable: ' + e.message + '</div>';
  }
}

// ── Faces tab ────────────────────────────────────────────────────
async function loadFaces() {
  try {
    const faces = await apiList('faces');
    const list = document.getElementById('faces-list');
    if (faces.length === 0) {
      list.innerHTML = '<div class="empty">No faces enrolled yet. Add samples below.</div>';
    } else {
      list.innerHTML = faces.map(f => `
        <div class="face-card">
          <div class="face-icon">${f.name.substring(0, 1).toUpperCase()}</div>
          <div class="face-info">
            <div class="face-name">${f.name}</div>
            <div class="face-meta">${f.samples} sample${f.samples === 1 ? '' : 's'}${f.last_seen ? ' · last seen ' + new Date(f.last_seen).toLocaleString() : ''}</div>
          </div>
          <button class="btn btn-red btn-sm" onclick="deleteFace('${f.name}')">Delete</button>
        </div>
      `).join('');
    }
  } catch (e) {
    toast(e.message, 'error');
  }
}

async function deleteFace(name) {
  if (!confirm('Delete ' + name + '?')) return;
  try {
    await api('faces/delete', {name});
    toast('Deleted ' + name);
    loadFaces();
    loadStatus();
  } catch (e) { toast(e.message, 'error'); }
}

document.getElementById('enroll-btn').onclick = async () => {
  const name = document.getElementById('enroll-name').value.trim();
  const fileInput = document.getElementById('enroll-file');
  if (!name) { toast('Name required', 'error'); return; }
  if (!fileInput.files[0]) { toast('Image required', 'error'); return; }
  const file = fileInput.files[0];
  const reader = new FileReader();
  reader.onload = async () => {
    const image_b64 = reader.result.split(',')[1]; // strip data:image/...;base64,
    try {
      const r = await api('faces/enroll', {name, image_b64});
      if (r.ok) {
        toast(`Added sample for ${name} (total: ${r.samples})`);
        document.getElementById('enroll-name').value = '';
        fileInput.value = '';
        document.getElementById('enroll-preview').innerHTML = '';
        loadFaces();
        loadStatus();
      } else {
        toast(r.message || 'Enroll failed', 'error');
      }
    } catch (e) { toast(e.message, 'error'); }
  };
  reader.readAsDataURL(file);
};

document.getElementById('enroll-file').onchange = (e) => {
  const f = e.target.files[0];
  if (!f) return;
  const reader = new FileReader();
  reader.onload = () => {
    document.getElementById('enroll-preview').innerHTML = '<img class="snapshot-img" src="' + reader.result + '">';
  };
  reader.readAsDataURL(f);
};

// ── Cameras tab ──────────────────────────────────────────────────
async function loadCameras() {
  try {
    const cameras = await apiList('cameras');
    const list = document.getElementById('cameras-list');
    if (cameras.length === 0) {
      list.innerHTML = '<div class="empty">No cameras configured</div>';
    } else {
      list.innerHTML = `<table>
        <thead><tr><th>Name</th><th>Status</th><th>Stream</th><th>Snap</th><th>FPS</th><th></th></tr></thead>
        <tbody>${cameras.map(c => `
          <tr>
            <td><strong>${c.name}</strong></td>
            <td><span class="badge ${c.connected ? 'badge-green' : 'badge-gray'}">${c.connected ? 'online' : 'offline'}</span></td>
            <td style="font-family:monospace; font-size:11px;">${c.stream_url || '—'}</td>
            <td style="font-family:monospace; font-size:11px;">${c.snap_url || '—'}</td>
            <td>${c.fps ? c.fps.toFixed(0) : '—'}</td>
            <td><button class="btn btn-sm" onclick="getSnapshot('${c.name}')">📸 Snap</button></td>
          </tr>
        `).join('')}</tbody>
      </table>
      <div id="snap-result" style="margin-top:12px;"></div>`;
    }
  } catch (e) { toast(e.message, 'error'); }
};

async function getSnapshot(name) {
  try {
    const d = await api('snapshot/' + encodeURIComponent(name));
    document.getElementById('snap-result').innerHTML = `
      <strong>${name}</strong><br>
      <img class="snapshot-img" src="${d.image}">
    `;
  } catch (e) { toast(e.message, 'error'); }
}

document.getElementById('cam-add').onclick = async () => {
  const name = document.getElementById('cam-name').value.trim();
  const stream = document.getElementById('cam-stream').value.trim();
  const snap = document.getElementById('cam-snap').value.trim();
  if (!name || !stream) { toast('Name and stream URL required', 'error'); return; }
  try {
    const cfg = await api('config');
    cfg.cameras = cfg.cameras || [];
    if (cfg.cameras.find(c => c.name === name)) { toast('Camera exists', 'error'); return; }
    cfg.cameras.push({name, stream_url: stream, snap_url: snap, enabled: true});
    await api('config', {section: 'cameras', value: cfg.cameras});
    toast('Added ' + name);
    document.getElementById('cam-name').value = '';
    document.getElementById('cam-stream').value = '';
    document.getElementById('cam-snap').value = '';
    loadCameras();
    loadStatus();
  } catch (e) { toast(e.message, 'error'); }
};

// ── Config tab ───────────────────────────────────────────────────
async function loadConfig() {
  try {
    const cfg = await api('config');
    if (cfg.detection) {
      document.getElementById('cfg-person-conf').value = cfg.detection.person_confidence ?? 0.5;
      document.getElementById('cfg-face-conf').value = cfg.detection.face_confidence ?? 0.7;
      document.getElementById('cfg-rec-thresh').value = cfg.detection.recognition_threshold ?? 0.6;
      document.getElementById('cfg-frame-int').value = cfg.detection.frame_interval ?? 5;
    }
    if (cfg.battery) {
      document.getElementById('cfg-home-ssids').value = (cfg.battery.home_ssids || []).join(', ');
      setToggle('t-pause-battery', cfg.battery.pause_on_battery);
      setToggle('t-pause-away', cfg.battery.pause_when_away);
    }
    if (cfg.notifications) {
      setToggle('t-notif-enabled', cfg.notifications.enabled);
      setToggle('t-notif-family', cfg.notifications.notify_on_family);
      setToggle('t-notif-unknown', cfg.notifications.notify_on_unknown);
      setToggle('t-sound-family', cfg.notifications.sound_family);
      setToggle('t-sound-alert', cfg.notifications.sound_alert);
      document.getElementById('cfg-dnd-start').value = cfg.notifications.dnd_start || '';
      document.getElementById('cfg-dnd-end').value = cfg.notifications.dnd_end || '';
    }
    if (cfg.mqtt) {
      document.getElementById('cfg-mqtt-broker').value = cfg.mqtt.broker || '';
      document.getElementById('cfg-mqtt-port').value = cfg.mqtt.port || 1883;
      document.getElementById('cfg-mqtt-user').value = cfg.mqtt.username || '';
      document.getElementById('cfg-mqtt-pass').value = cfg.mqtt.password || '';
      document.getElementById('cfg-mqtt-topic').value = cfg.mqtt.topic_prefix || 'clairvoyant';
      setToggle('t-mqtt-enabled', cfg.mqtt.enabled);
    }
    if (cfg.telemetry) {
      setToggle('t-auto-update', cfg.telemetry.auto_update);
      setToggle('t-error-rpt', cfg.telemetry.error_reporting);
    }
    if (cfg.web) {
      document.getElementById('cfg-web-host').value = cfg.web.host || '127.0.0.1';
      document.getElementById('cfg-web-port').value = cfg.web.port || 8765;
    }
  } catch (e) { toast(e.message, 'error'); }
}

function setToggle(id, on) {
  const el = document.getElementById(id);
  if (el) el.classList.toggle('on', !!on);
}
document.querySelectorAll('.toggle').forEach(t => {
  t.addEventListener('click', async () => {
    const wasOn = t.classList.contains('on');
    t.classList.toggle('on', !wasOn);
    const key = t.dataset.key;
    if (!key) return;
    const [section, field] = key.split('.');
    try {
      await api('config', {section, key: field, value: !wasOn});
      toast(`${key} = ${!wasOn}`);
    } catch (e) {
      t.classList.toggle('on', wasOn);
      toast(e.message, 'error');
    }
  });
});

async function saveConfig() {
  try {
    await api('config', {section: 'detection', value: {
      person_confidence: parseFloat(document.getElementById('cfg-person-conf').value),
      face_confidence: parseFloat(document.getElementById('cfg-face-conf').value),
      recognition_threshold: parseFloat(document.getElementById('cfg-rec-thresh').value),
      frame_interval: parseInt(document.getElementById('cfg-frame-int').value),
      debounce_seconds: 30,
    }});
    toast('Detection settings saved');
  } catch (e) { toast(e.message, 'error'); }
}
document.getElementById('cfg-detection-save').onclick = saveConfig;

document.getElementById('cfg-ssids-save').onclick = async () => {
  const ssids = document.getElementById('cfg-home-ssids').value.split(',').map(s => s.trim()).filter(Boolean);
  try {
    await api('config', {section: 'battery', value: {
      pause_on_battery: document.getElementById('t-pause-battery').classList.contains('on'),
      pause_when_away: document.getElementById('t-pause-away').classList.contains('on'),
      home_ssids: ssids,
      poll_interval: 30,
    }});
    toast('Saved home WiFi SSIDs');
  } catch (e) { toast(e.message, 'error'); }
};

document.getElementById('cfg-notif-save').onclick = async () => {
  try {
    await api('config', {section: 'notifications', value: {
      enabled: document.getElementById('t-notif-enabled').classList.contains('on'),
      notify_on_family: document.getElementById('t-notif-family').classList.contains('on'),
      notify_on_unknown: document.getElementById('t-notif-unknown').classList.contains('on'),
      sound_family: document.getElementById('t-sound-family').classList.contains('on'),
      sound_alert: document.getElementById('t-sound-alert').classList.contains('on'),
      dnd_start: document.getElementById('cfg-dnd-start').value,
      dnd_end: document.getElementById('cfg-dnd-end').value,
    }});
    toast('Notification settings saved');
  } catch (e) { toast(e.message, 'error'); }
};

document.getElementById('cfg-mqtt-save').onclick = async () => {
  try {
    await api('config', {section: 'mqtt', value: {
      broker: document.getElementById('cfg-mqtt-broker').value,
      port: parseInt(document.getElementById('cfg-mqtt-port').value),
      username: document.getElementById('cfg-mqtt-user').value,
      password: document.getElementById('cfg-mqtt-pass').value,  // secretscan:ignore (reads the form field)
      topic_prefix: document.getElementById('cfg-mqtt-topic').value,
      enabled: document.getElementById('t-mqtt-enabled').classList.contains('on'),
    }});
    toast('MQTT settings saved');
  } catch (e) { toast(e.message, 'error'); }
};

document.getElementById('cfg-web-save').onclick = async () => {
  try {
    await api('config', {section: 'web', value: {
      enabled: true,
      host: document.getElementById('cfg-web-host').value,
      port: parseInt(document.getElementById('cfg-web-port').value),
    }});
    toast('Web settings saved. Restart daemon to apply port changes.');
  } catch (e) { toast(e.message, 'error'); }
};

// ── Notifications tab ──────────────────────────────────────────
async function loadNotificationPanel() {
  try {
    const d_cameras = await apiList('cameras');
    const panel = document.getElementById('notif-test-panel');
    if (d_cameras.length === 0) {
      panel.innerHTML = '<div class="empty">No cameras configured</div>';
      return;
    }
    panel.innerHTML = d_cameras.map(c => `
      <div class="field">
        <label><strong>${c.name}</strong> ${c.connected ? '<span class="badge badge-green">online</span>' : '<span class="badge badge-gray">offline</span>'}</label>
        <div style="display:flex; gap:8px; margin-top:6px;">
          <button class="btn btn-green btn-sm" onclick="testNotif('${c.name}', 'family')">👤 Test family match</button>
          <button class="btn btn-red btn-sm" onclick="testNotif('${c.name}', 'alert')">⚠ Test stranger alert</button>
        </div>
        <div id="notif-snap-${c.name}"></div>
      </div>
    `).join('');

    const hist = await apiList('history?limit=20');
    const h = document.getElementById('notif-history');
    if (hist.length === 0) {
      h.innerHTML = '<div class="empty">No detection history</div>';
    } else {
      h.innerHTML = '<table><thead><tr><th>Person</th><th>Camera</th><th>Confidence</th><th>When</th></tr></thead><tbody>' +
        hist.map(x => `<tr><td>${x.name}</td><td>${x.camera}</td><td>${(x.confidence * 100).toFixed(0)}%</td><td>${new Date(x.when).toLocaleString()}</td></tr>`).join('') +
        '</tbody></table>';
    }
  } catch (e) { toast(e.message, 'error'); }
}

async function testNotif(camera, kind) {
  try {
    const r = await api('notifications/test', {camera, kind});
    if (r.ok) {
      toast(`Test ${kind} notification sent for ${camera}`);
      if (r.snapshot) {
        document.getElementById('notif-snap-' + camera).innerHTML = '<img class="snapshot-img" src="' + r.snapshot + '">';
      }
    } else {
      toast(r.error || 'Notification test failed', 'error');
    }
  } catch (e) { toast(e.message, 'error'); }
}

// ── Initial load ─────────────────────────────────────────────────
loadStatus();
setInterval(loadStatus, 5000);
loadFaces();
loadCameras();
loadConfig();
loadNotificationPanel();
</script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    """Single-process HTTP handler for the WebUI."""

    def log_message(self, format, *args):
        # Suppress default access logging
        pass

    # ── helpers ────────────────────────────────────────────────

    def _send_json(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html: str) -> None:
        body = html.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode())

    # ── IPC forwarders ─────────────────────────────────────────

    def _ipc_or_503(self, method: str, params: dict | None = None) -> None:
        resp = _ipc_call(method, params)
        if resp is None:
            self._send_json({"ok": False, "error": "Daemon unreachable"}, 503)
            return
        # JSON-RPC envelope: {id, result?} or {id, error?}
        if "error" in resp and "result" not in resp:
            self._send_json({"ok": False, "error": resp["error"]}, 502)
            return
        result = resp.get("result", {})
        # Some handlers return dicts that include an "error" key with a
        # non-error value (e.g. orchestrator.get_status() returns
        # {error: null, ...} as a placeholder). Only treat as error if the
        # value is truthy.
        if isinstance(result, dict):
            inner_error = result.get("error")
            if inner_error and "ok" not in result:
                msg = inner_error.get("message", str(inner_error)) if isinstance(inner_error, dict) else str(inner_error)
                self._send_json({"ok": False, "error": msg}, 200)
                return
            # Drop the placeholder "error": null so the UI doesn't see it
            if "error" in result and "ok" not in result:
                result = {k: v for k, v in result.items() if k != "error"}
            if "ok" in result:
                self._send_json(result, 200)
                return
        self._send_json({"ok": True, "result": result}, 200)

    # ── HTTP method dispatch ───────────────────────────────────

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/" or path == "/index.html":
            self._send_html(DASHBOARD_HTML)
        elif path == "/health":
            self._send_json({"ok": True, "version": VERSION})
        elif path == "/api/status":
            self._ipc_or_503("status")
        elif path == "/api/cameras":
            self._ipc_or_503("cameras.list")
        elif path == "/api/faces":
            self._ipc_or_503("faces.list")
        elif path.startswith("/api/history"):
            qs = parse_qs(urlparse(self.path).query)
            limit = int(qs.get("limit", ["50"])[0])
            self._ipc_or_503("history", {"limit": limit})
        elif path.startswith("/api/snapshot/"):
            cam = path[len("/api/snapshot/"):]
            self._ipc_or_503("snapshot", {"camera": cam})
        elif path == "/api/config":
            try:
                self._send_json(_read_config_yaml())
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
        else:
            self._send_json({"error": "Not found"}, 404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        body = self._read_json()

        try:
            if path == "/api/pipeline/start":
                self._ipc_or_503("start")
            elif path == "/api/pipeline/stop":
                self._ipc_or_503("stop")
            elif path == "/api/faces/enroll":
                # Body: {name, image_b64, camera?}
                # Daemon expects key "image" (already-base64)
                daemon_body = {
                    "name": body.get("name", ""),
                    "image": body.get("image_b64", body.get("image", "")),
                }
                if body.get("camera"):
                    daemon_body["camera"] = body["camera"]
                self._ipc_or_503("faces.enroll_image", daemon_body)
            elif path == "/api/faces/delete":
                self._ipc_or_503("faces.delete", body)
            elif path == "/api/notifications/test":
                kind = body.get("kind", "family")
                camera = body.get("camera", "test")
                # Test notifications fire a real macOS notification directly
                # (the daemon's notifier lives inside the Pipeline class which
                #  is not exposed via IPC; this is a UI smoke test, not a
                #  production notification path).
                import subprocess
                if kind == "family":
                    title = "👤 Perheenjäsen tunnistettu (TEST)"
                    message = f"Test: perhe match kameralla {camera}"
                else:
                    title = "⚠️ Tuntematon henkilö (TEST)"
                    message = f"Test: stranger alert kameralla {camera}"
                try:
                    script = f'display notification "{message}" with title "{title}"'
                    r = subprocess.run(
                        ["osascript", "-e", script],
                        capture_output=True, text=True, timeout=5,
                    )
                    self._send_json({
                        "ok": r.returncode == 0,
                        "kind": kind,
                        "camera": camera,
                        "stdout": r.stdout,
                        "stderr": r.stderr,
                    })
                except Exception as e:
                    self._send_json({"ok": False, "error": str(e)}, 500)
            elif path == "/api/config":
                section = body.get("section")
                key = body.get("key")
                value = body.get("value")
                if not section:
                    self._send_json({"error": "section required"}, 400)
                    return
                try:
                    data = _read_config_yaml()
                except Exception as e:
                    self._send_json({"error": f"read config: {e}"}, 500)
                    return

                if key is not None and value is not None and not isinstance(value, dict):
                    # Set a single value
                    if section not in data:
                        data[section] = {}
                    if not isinstance(data[section], dict):
                        data[section] = {"_value": data[section]}
                    data[section][key] = value
                else:
                    # Replace whole section
                    data[section] = value

                try:
                    _write_config_yaml(data)
                    self._send_json({"ok": True})
                except Exception as e:
                    self._send_json({"error": f"write config: {e}"}, 500)
            else:
                self._send_json({"error": "Not found"}, 404)
        except Exception as e:
            self._send_json({"error": str(e)}, 500)


def _release_port(host: str, port: int) -> None:
    """Kill stale web dashboard process bound to the port."""
    import socket
    import signal as sig
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.5)
        s.connect((host, port))
        s.close()
    except (ConnectionRefusedError, OSError):
        return
    # Try to find our own stale process
    pidfile = CONFIG_DIR / "webui.pid"
    if pidfile.exists():
        try:
            pid = int(pidfile.read_text().strip())
            os.kill(pid, sig.SIGTERM)
        except (ValueError, ProcessLookupError, PermissionError):
            pass


def main() -> None:
    host = "127.0.0.1"
    port = 8765

    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    config_file = CONFIG_DIR / "config.yaml"
    if config_file.exists():
        try:
            import yaml
            with open(config_file) as f:
                cfg = yaml.safe_load(f) or {}
            web_cfg = cfg.get("web", {}) or {}
            host = web_cfg.get("host", host)
            port = web_cfg.get("port", port)
        except Exception:
            pass

    host = os.environ.get("CLAIRVOYANT_WEB_HOST", host)
    port = int(os.environ.get("CLAIRVOYANT_WEB_PORT", port))

    _release_port(host, port)

    pidfile = CONFIG_DIR / "webui.pid"
    pidfile.write_text(str(os.getpid()))

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [webui] %(message)s")
    logging.info(f"WebUI v{VERSION} starting at http://{host}:{port}")

    server = HTTPServer((host, port), DashboardHandler)
    try:
        server.serve_forever()
    finally:
        if pidfile.exists():
            try:
                pidfile.unlink()
            except Exception:
                pass


if __name__ == "__main__":
    main()
