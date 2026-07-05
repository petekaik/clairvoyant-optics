#!/usr/bin/env python3
"""Clairvoyant-Optics v5.0 — Menu Bar (rumps, IPC client).

LSUIElement menu bar app. Communicates with clairvoyantd via Unix socket IPC.
Shows pipeline status, camera health, quick start/stop, opens Settings.

Architecture:
  menu_bar.py (rumps) ──IPC──▶ clairvoyantd (daemon)
                                    └── spawns ──▶ Settings.app (tkinter)
"""

import os
import signal
import sys
import threading
import time
import logging
from pathlib import Path

try:
    import rumps
except ImportError:
    rumps = None

# Set process name to "Clairvoyant-Optics" instead of "Python" for proper menu-bar visibility
# Use PyObjC (bundled with macOS Python) — no extra dependency needed.
try:
    from Foundation import NSProcessInfo
    NSProcessInfo.processInfo().setProcessName_("Clairvoyant-Optics")
except Exception:
    pass

try:
    from src.version import VERSION
except ImportError:
    VERSION = "5.6.3"

# ── Paths ──────────────────────────────────────────────────────────────

IS_BUNDLED = getattr(sys, "frozen", False) or (
    "Contents/Resources" in str(Path(__file__).resolve())
)
CONFIG_DIR = Path.home() / ".clairvoyant-optics"

if IS_BUNDLED:
    # Path(__file__) is .../Resources/lib/python3.12/src/desktop/menu_bar.py
    # We need to navigate up to .../Resources/ to find assets/ and Settings.app
    RESOURCES = Path(__file__).resolve().parent.parent.parent.parent
    BUNDLE_DIR = RESOURCES
    BUNDLE_CONTENTS = RESOURCES.parent
    ASSETS = RESOURCES / "assets"
    SETTINGS_APP = RESOURCES / "Settings.app"
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
    ASSETS = PROJECT_ROOT / "assets"
    SETTINGS_APP = None

# ── IPC Client ─────────────────────────────────────────────────────────

from src.desktop.ipc_client import IPCClient

# ── Web Server ─────────────────────────────────────────────────────────────

logger = logging.getLogger("clairvoyant.app")

class ClairvoyantApp(rumps.App):
    """Menu bar app with live status from daemon via IPC."""

    def __init__(self):
        icon = str(ASSETS / "eye_22.png") if (ASSETS / "eye_22.png").exists() else None
        super().__init__(name="Clairvoyant-Optics", title="", icon=icon, quit_button=None)

        self._ipc = IPCClient()
        self._status = {"state": "disconnected", "cameras": {}, "last_detection": None}
        self._web_status = {"running": False}
        self._poll_thread: threading.Thread | None = None
        self._polling = False

        self._build_menu()
        self._connect_daemon()

    # ── Menu construction ───────────────────────────────────────────

    def _build_menu(self):
        self.menu.clear()

        # Status line (updates live)
        self._status_item = rumps.MenuItem("● Disconnected")
        self.menu.add(self._status_item)

        # Pipeline state submenu (live counts)
        self._cameras_menu = rumps.MenuItem("Cameras")
        self.menu.add(self._cameras_menu)

        self.menu.add(rumps.separator)

        # Web Dashboard - opens the WebUI in default browser
        web = rumps.MenuItem("Open Web Dashboard", key="w")
        web.set_callback(self._on_web)
        self.menu.add(web)

        self.menu.add(rumps.separator)

        # Quit
        quit_item = rumps.MenuItem("Quit Clairvoyant-Optics", key="q")
        quit_item.set_callback(self._on_quit)
        self.menu.add(quit_item)

    # ── Daemon connection ───────────────────────────────────────────

    def _connect_daemon(self):
        """Connect to daemon, spawning it if necessary."""
        if self._ipc.connect():
            self._start_polling()
            return

        # Spawn daemon as background process
        daemon_started = self._spawn_daemon()
        if daemon_started:
            # Wait for daemon socket to appear
            deadline = time.time() + 15
            while time.time() < deadline and not self._ipc.connected:
                time.sleep(0.5)
                if self._ipc.connect():
                    self._start_polling()
                    return

        # Fallback: keep trying reconnect
        if not self._ipc.connected:
            self._ipc.on_disconnect = self._on_daemon_disconnect
            t = threading.Thread(target=self._reconnect_loop, daemon=True)
            t.start()

    def _spawn_daemon(self) -> bool:
        """Spawn clairvoyantd as a background process. Returns True if started."""
        import subprocess

        if IS_BUNDLED:
            # __file__ = .../Resources/lib/python3.12/src/desktop/menu_bar.py
            # We need: .../Resources/ as the base
            bundle_resources = Path(__file__).resolve().parent.parent.parent.parent
            daemon_script = bundle_resources / "lib" / "python3.12" / "src" / "service" / "daemon.py"
            python_bin = bundle_resources.parent / "MacOS" / "clairvoyantd"
        else:
            daemon_script = PROJECT_ROOT / "src" / "service" / "daemon.py"
            python_bin = sys.executable

        if not daemon_script.exists():
            return False

        # Build environment: PYTHONPATH, PYTHONHOME, disable CoreML on macOS 26
        env = os.environ.copy()
        if IS_BUNDLED:
            bundle_resources = Path(__file__).resolve().parent.parent.parent.parent
            env["PYTHONPATH"] = f"{bundle_resources}/lib/python3.12:{bundle_resources}/lib/python3.12/site-packages"
            env["PYTHONHOME"] = str(bundle_resources)
            env["CLAIRVOYANT_DISABLE_COREML"] = "1"

        try:
            subprocess.Popen(
                [str(python_bin), str(daemon_script)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                env=env,
            )
            return True
        except Exception:
            return False

    def _reconnect_loop(self):
        """Background attempt to reconnect to daemon."""
        deadline = time.time() + 60  # give it 60 seconds
        while time.time() < deadline and not self._ipc.connected:
            time.sleep(2)
            if self._ipc.connect():
                self._start_polling()
                return

    def _start_polling(self):
        """Start 2-second status polling."""
        if self._polling:
            return
        self._polling = True

        # Auto-start web dashboard if enabled in config
        try:
            cfg = self._ipc.call("config.get", {"section": "web"}, timeout=3)
            if "result" in cfg:
                web_cfg = cfg["result"]
                if web_cfg.get("enabled", True):
                    self._ipc.call("web_start", timeout=3)
        except Exception:
            pass

        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._poll_thread.start()

    def _poll_loop(self):
        """Poll daemon status every 2 seconds."""
        while self._polling and self._ipc.connected:
            resp = self._ipc.call("status", timeout=3)
            if "result" in resp:
                self._status = resp["result"]
                self._update_ui()
            elif "error" in resp:
                self._status = {"state": "error", "cameras": {}, "error": resp["error"].get("message", "Unknown")}
                self._update_ui()

            # Check web status from daemon every 6s
            if int(time.time()) % 6 == 0:
                wresp = self._ipc.call("web_status", timeout=3)
                if "result" in wresp:
                    self._web_status = wresp["result"]

            time.sleep(2)

    def _on_daemon_disconnect(self):
        """Callback when daemon disconnects."""
        self._polling = False
        self._status = {"state": "disconnected", "cameras": {}}
        self._update_ui()

    # ── UI updates ──────────────────────────────────────────────────

    def _update_ui(self):
        """Refresh menu items based on current _status. Called from poll thread."""
        state = self._status.get("state", "disconnected")
        cameras = self._status.get("cameras", {})
        last = self._status.get("last_detection")

        # Status icon/text
        emoji, color_prefix = {
            "running":      ("●", "green"),
            "starting":     ("◐", "yellow"),
            "stopping":     ("◑", "yellow"),
            "idle":         ("○", "gray"),
            "error":        ("◉", "red"),
            "disconnected": ("✕", "gray"),
        }.get(state, ("?", "gray"))

        self._status_item.title = f"{emoji} {state.title()}"

        # Camera submenu
        if self._cameras_menu._menu is not None:
            self._cameras_menu.clear()
        if cameras:
            for name, cs in cameras.items():
                icon = "✅" if cs.get("connected") else "⚠"
                item = rumps.MenuItem(f"  {icon} {name}")
                self._cameras_menu.add(item)
        else:
            self._cameras_menu.add(rumps.MenuItem("  (no cameras)"))

    # ── Actions ─────────────────────────────────────────────────────

    def _on_web(self, sender):
        """Open the WebUI in the default browser. Spawns the web server first if needed."""
        import subprocess

        # Read web host/port from config (or use defaults)
        host, port = "127.0.0.1", 8765
        try:
            import yaml
            with open(CONFIG_DIR / "config.yaml") as f:
                cfg = yaml.safe_load(f) or {}
            web_cfg = cfg.get("web", {}) or {}
            host = web_cfg.get("host", host)
            port = web_cfg.get("port", port)
        except Exception:
            pass

        url = f"http://{host}:{port}"

        # Try to ensure the web server is running by asking the daemon to start it
        try:
            self._ipc.call("web_start", timeout=2)
        except Exception:
            pass

        subprocess.run(["open", url], check=False)

    def _on_quit(self, sender):
        self._polling = False
        self._ipc.close()
        # Kill daemon
        import subprocess
        try:
            subprocess.run(["pkill", "-f", "daemon.py"], timeout=3, check=False)
        except Exception:
            pass
        # Remove webui pidfile
        try:
            (CONFIG_DIR / "webui.pid").unlink(missing_ok=True)
        except Exception:
            pass
        rumps.quit_application()


# ── Main ───────────────────────────────────────────────────────────────

def main():
    if rumps is None:
        print("ERROR: rumps not installed. Run: pip install rumps", file=sys.stderr)
        sys.exit(1)

    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    ClairvoyantApp().run()


if __name__ == "__main__":
    main()
