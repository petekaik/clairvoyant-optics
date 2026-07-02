#!/usr/bin/env python3
"""Clairvoyant-Optics v5.0.1 — Settings (macOS HIG + IPC).

Architecture
  Toolbar-based tab navigation (icon + label), modeless instant-apply,
  close-only window controls, Escape / ⌘. / ⌘W to close.

  Dual config backend:
    Primary:   IPC to clairvoyantd daemon (config.get / config.set)
    Fallback:  Direct YAML read/write if daemon unreachable

  Runs as SEPARATE process — spawned via open -a Settings.app (bundle)
  or python settings.py (dev).

IPC: SIGUSR1 → show, SIGTERM → quit
"""

import os
import signal
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

VERSION = "5.6.3"

# ── paths ────────────────────────────────────────────────────────────────
IS_BUNDLED = getattr(sys, "frozen", False) or (
    "Contents/Resources" in str(Path(__file__).resolve())
)
if IS_BUNDLED:
    BUNDLE_DIR = Path(__file__).resolve().parent          # Contents/Resources/
    BUNDLE_CONTENTS = BUNDLE_DIR.parent                    # Contents/
else:
    BUNDLE_DIR = None
    BUNDLE_CONTENTS = None
CONFIG_DIR = Path.home() / ".clairvoyant-optics"
CONFIG_FILE = CONFIG_DIR / "config.yaml"

DEFAULTS: dict = {
    "log_level": "INFO",
    "launch_at_login": False,
    "auto_update": False,
    "error_reporting": False,
    "pause_on_battery": False,
    "pause_when_away": False,
    "home_ssids": "",
    "cameras": [],
    "notifications_enabled": True,
    "notify_on_family": True,
    "notify_on_unknown": True,
    "notification_sound_family": "default",
    "notification_sound_alert": "alarm",
    "notification_dnd_start": "",
    "notification_dnd_end": "",
    "api_enabled": False,
}

# ── dual config backend ──────────────────────────────────────────────────
_ipc = None


def _get_ipc():
    """Lazy-init IPC client. Returns None if daemon unreachable."""
    global _ipc
    if _ipc is None:
        try:
            from src.desktop.ipc_client import IPCClient
            _ipc = IPCClient()
            if not _ipc.connect():
                _ipc = None
        except Exception:
            _ipc = None
    return _ipc


def _ipc_call(method: str, params: dict | None = None, timeout: float = 1.5) -> dict | None:
    ipc = _get_ipc()
    if ipc is None or not ipc.connected:
        return None
    resp = ipc.call(method, params, timeout=timeout)
    if "error" in resp:
        return None
    return resp.get("result")


# ── yaml helpers (fallback when daemon offline) ──────────────────────────
def _load_yaml(path: Path) -> dict:
    try:
        import yaml
        if path.exists():
            with open(path) as f:
                data = yaml.safe_load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        pass
    return {}


def _save_yaml(path: Path, data: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    try:
        import yaml
        # Force literal style (|) for multiline strings to avoid spurious newlines
        def _str_representer(dumper, data):
            if "\\n" in data:
                return dumper.represent_scalar('tag:yaml.org,2002:str', data, style='"')
            return dumper.represent_scalar('tag:yaml.org,2002:str', data)
        yaml.add_representer(str, _str_representer)
        with open(path, "w") as f:
            yaml.safe_dump(data, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
    except Exception:
        with open(path, "w") as f:
            for k, v in data.items():
                f.write(f"{k}: {v}\n")


def load_config() -> dict:
    """Load config: try IPC first, fallback to YAML (flattened)."""
    result = _ipc_call("config.get")
    if result and isinstance(result, dict):
        cfg = dict(DEFAULTS)
        # Reverse-map: daemon field name → UI flat key (per section)
        _daemon_to_flat = {
            "dnd_start": "notification_dnd_start",
            "dnd_end": "notification_dnd_end",
            "sound_family": "notification_sound_family",
            "sound_alert": "notification_sound_alert",
        }
        for section, prefix in (("general", ""), ("behavior", ""), ("cameras", ""),
                                ("notifications", ""), ("advanced", ""),
                                ("web", "api_"), ("battery", ""),
                                ("telemetry", "")):
            if section in result and isinstance(result[section], dict):
                for k, v in result[section].items():
                    # Check for section-specific reverse-map
                    if section == "notifications" and k in _daemon_to_flat:
                        cfg[_daemon_to_flat[k]] = v
                    elif k == "enabled" and section == "notifications":
                        cfg["notifications_enabled"] = v
                    elif k == "enabled" and section == "web":
                        cfg["api_enabled"] = v
                    else:
                        flat_key = f"{prefix}{k}"
                        cfg[flat_key] = _daemon_to_settings_value(section, k, v)
        # Cameras come as list of dicts
        if "cameras" in result and isinstance(result["cameras"], list):
            cfg["cameras"] = list(result["cameras"])
        return cfg

    # Fallback: flatten YAML hierarchy into flat settings keys
    cfg = dict(DEFAULTS)
    raw = _load_yaml(CONFIG_FILE)
    if raw:
        _flatten_into(cfg, raw)
    return cfg


def _flatten_into(cfg: dict, raw: dict) -> None:
    """Recursively flatten nested config dict into flat settings keys.

    Converts daemon-style nested YAML ({section: {key: val}}) into
    Settings UI flat keys ({flat_key: val}) with the same mapping
    used by the IPC path in load_config().
    """
    section_prefixes = {
        "general": "",
        "battery": "",
        "telemetry": "",
        "web": "api_",
        "notifications": "",
    }
    # Cameras — special case (list, not dict section)
    if "cameras" in raw and isinstance(raw["cameras"], list):
        cfg["cameras"] = list(raw["cameras"])

    # Renamed keys from notifications section
    _rename = {
        "dnd_start": "notification_dnd_start",
        "dnd_end": "notification_dnd_end",
        "sound_family": "notification_sound_family",
        "sound_alert": "notification_sound_alert",
    }

    for section, data in raw.items():
        if section == "cameras" or not isinstance(data, dict):
            continue
        prefix = section_prefixes.get(section, f"{section}_")
        for k, v in data.items():
            if section == "notifications" and k == "enabled":
                cfg["notifications_enabled"] = v
            elif section == "notifications" and k in _rename:
                cfg[_rename[k]] = v
            else:
                flat_key = f"{prefix}{k}"
                cfg[flat_key] = _daemon_to_settings_value(section, k, v)


# ── daemon ↔ Settings key/value mapping ─────────────────────────────────
def _settings_key_to_daemon(key: str, value: object) -> tuple[str, str, object]:
    """Convert a settings flat key to (section, daemon_key, coerced_value) for IPC/YAML.

    Handles key translation, section mapping, and type coercion (e.g. home_ssids string→list).
    """
    section = _key_to_section(key)
    ipc_key = _key_to_ipc_key(key)

    # Type coercion for daemon dataclass field types
    if ipc_key == "home_ssids" and isinstance(value, str):
        # UI stores as comma-separated string, daemon expects list[str]
        value = [s.strip() for s in value.split(",") if s.strip()]
    elif ipc_key == "port" and isinstance(value, str):
        try:
            value = int(value)
        except ValueError:
            pass

    return section, ipc_key, value


def _daemon_to_settings_value(section: str, daemon_key: str, value: object) -> object:
    """Convert daemon field value back to settings UI flat value.

    Handles type coercion (e.g. home_ssids list→string for Entry widget).
    """
    if daemon_key == "home_ssids" and isinstance(value, list):
        return ", ".join(str(s) for s in value)
    return value


def save_key(key: str, value: object) -> None:
    """Save single key: try IPC first, fallback to section-aware YAML."""
    section, ipc_key, coerced = _settings_key_to_daemon(key, value)

    # Try IPC
    result = _ipc_call("config.set", {"section": section, "key": ipc_key, "value": coerced})
    if result:
        return

    # Fallback: section-aware YAML write (not flat root!)
    cfg = _load_yaml(CONFIG_FILE)
    if section not in cfg or not isinstance(cfg[section], dict):
        cfg[section] = {}
    cfg[section][ipc_key] = coerced
    _save_yaml(CONFIG_FILE, cfg)


def _key_to_section(key: str) -> str:
    mapping = {
        "log_level": "general", "launch_at_login": "general",
        "auto_update": "telemetry",
        "error_reporting": "telemetry",
        "pause_on_battery": "battery", "pause_when_away": "battery",
        "home_ssids": "battery",
        "battery_poll_interval": "battery",
        "api_host": "web", "api_port": "web", "api_enabled": "web",
        "notifications_enabled": "notifications",
        "notify_on_family": "notifications", "notify_on_unknown": "notifications",
        "notification_sound_family": "notifications",
        "notification_sound_alert": "notifications",
        "notification_dnd_start": "notifications",
        "notification_dnd_end": "notifications",
        "mqtt_enabled": "mqtt",
        "mqtt_broker": "mqtt", "mqtt_port": "mqtt", "mqtt_username": "mqtt", "mqtt_password": "mqtt", "mqtt_topic_prefix": "mqtt",
        "person_confidence": "detection",
        "face_confidence": "detection",
        "recognition_threshold": "detection",
        "frame_interval": "detection",
        "debounce_seconds": "detection",
        "models_dir": "models",
    }
    return mapping.get(key, "general")


def _key_to_ipc_key(key: str) -> str:
    """Map flat settings keys to daemon IPC keys (dataclass field names).

    Daemon config_store.py uses specific field names per section.
    This mapping decouples the Settings UI key namespace from daemon internals.
    """
    mapping: dict[str, str] = {
        # notifications section
        "notifications_enabled": "enabled",
        "notify_on_family": "notify_on_family",
        "notify_on_unknown": "notify_on_unknown",
        "notification_sound_family": "sound_family",
        "notification_sound_alert": "sound_alert",
        "notification_dnd_start": "dnd_start",
        "notification_dnd_end": "dnd_end",
        # web section (api_ prefix → daemon host/port)
        "api_host": "host",
        "api_port": "port",
        "api_enabled": "enabled",
        # battery section
        "home_ssids": "home_ssids",
        "pause_on_battery": "pause_on_battery",
        "pause_when_away": "pause_when_away",
        # telemetry section
        "auto_update": "auto_update",
        "error_reporting": "error_reporting",
        # general section
        "log_level": "log_level",
        "launch_at_login": "launch_at_login",
    }
    return mapping.get(key, key)


def save_cameras(cameras: list) -> None:
    """Save cameras list: try IPC, fallback YAML."""
    result = _ipc_call("config.set", {"section": "cameras", "key": "cameras", "value": cameras})
    if result:
        return
    cfg = _load_yaml(CONFIG_FILE)
    cfg["cameras"] = cameras
    _save_yaml(CONFIG_FILE, cfg)


def reload_config() -> None:
    _ipc_call("config.reload")


# ── macOS semantic colour palette ────────────────────────────────────────
def _mac_colors(dark: bool) -> dict:
    """macOS HIG -väripaletti — System Gray 1-6, semantic colors."""
    if dark:
        return {
            "window_bg": "#1c1c1e",
            "toolbar_bg": "#242426",
            "toolbar_selected": "#3a3a3c",
            "toolbar_hover": "#2c2c2e",
            "separator": "#38383a",
            "label_primary": "#ffffff",
            "label_secondary": "#98989d",
            "label_tertiary": "#6e6e73",
            "control_bg": "#2c2c2e",
            "control_active": "#0a84ff",
            "entry_bg": "#2c2c2e",
            "entry_border": "#48484a",
            "toggle_track_off": "#636366",
            "toggle_track_on": "#30d158",
            "toggle_knob": "#ffffff",
            "destructive": "#ff453a",
            "success": "#30d158",
            "warning": "#ffd60a",
            "btn_bg": "#3a3a3c",
            "btn_fg": "#ffffff",
            "btn_hover": "#48484a",
            "btn_active": "#0a84ff",
        }
    return {
        "window_bg": "#ffffff",
        "toolbar_bg": "#f2f2f7",
        "toolbar_selected": "#e5e5ea",
        "toolbar_hover": "#e5e5ea",
        "separator": "#d1d1d6",
        "label_primary": "#1c1c1e",
        "label_secondary": "#8e8e93",
        "label_tertiary": "#aeaeb2",
        "control_bg": "#f2f2f7",
        "control_active": "#007aff",
        "entry_bg": "#f2f2f7",
        "entry_border": "#c7c7cc",
        "toggle_track_off": "#e5e5ea",
        "toggle_track_on": "#34c759",
        "toggle_knob": "#ffffff",
        "destructive": "#ff3b30",
        "success": "#34c759",
        "warning": "#ff9500",
        "btn_bg": "#e5e5ea",
        "btn_fg": "#1c1c1e",
        "btn_hover": "#d1d1d6",
        "btn_active": "#007aff",
    }


# ── tab definitions ─────────────────────────────────────────────────────
TABS = [
    ("general",       "General",        "\u2699"),      # ⚙️ gear
    ("streams",       "Streams",        "\u25B6"),      # ▶️ play
    ("notifications", "Notifications",  "\u269D"),      # ⭐ outlined white star
    ("models",        "Models",         "\U0001F52C"),   # 🔬 microscope
    ("faces",         "Faces",          "\U0001F464"),   # 👤 busts in silhouette
    ("advanced",      "Advanced",       "\u2305"),      # ⌤ enter
]

#  SettingsWindow
# ────────────────────────────────────────────────────────────────────────
class SettingsWindow:
    """macOS HIG – compliant preferences window with dual IPC/YAML backend."""

    def __init__(self) -> None:
        self._cfg = load_config()
        self._setup_root()
        self._detect_dark_mode()
        self._col = _mac_colors(self._dark)
        self._apply_window_theme()
        self._setup_dark_mode_notification()
        self._setup_signals()
        self._setup_keyboard()
        self._build_toolbar()
        self._build_content_area()
        self._select_tab("general")
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        (CONFIG_DIR / "settings.pid").write_text(str(os.getpid()))
        # Force immediate layout + paint for initial render
        self._root.update_idletasks()
        self._root.update()
        # Bind mousewheel events once for all tabs
        self._root.bind_all("<MouseWheel>", self._on_mousewheel)
        self._root.bind_all("<Button-4>", self._on_scroll_up)   # Linux/X11 scroll up
        self._root.bind_all("<Button-5>", self._on_scroll_down)  # Linux/X11 scroll down

    # ── window basics ───────────────────────────────────────────────
    def _setup_root(self) -> None:
        self._root = tk.Tk()
        self._root.title("Clairvoyant-Optics Settings")
        self._root.geometry("940x600")
        self._root.minsize(780, 480)
        self._root.resizable(True, True)
        self._root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _detect_dark_mode(self) -> None:
        """Detect macOS dark mode in one fast plist read — no fallback needed."""
        self._dark = False
        try:
            import plistlib
            plist_path = os.path.expanduser("~/Library/Preferences/.GlobalPreferences.plist")
            if os.path.exists(plist_path):
                with open(plist_path, "rb") as f:
                    prefs = plistlib.load(f)
                self._dark = prefs.get("AppleInterfaceStyle") == "Dark"
                if self._dark:
                    self._force_tk_dark_mode()
                    return
        except Exception:
            pass

    def _force_tk_dark_mode(self) -> None:
        """Force Tk to use NSAppearanceNameDarkAqua — bg colors alone aren't enough."""
        try:
            self._root.tk.call(
                "::tk::unsupported::MacWindowStyle", "appearance",
                self._root, "dark", "dark",
            )
        except Exception:
            pass

    def _apply_window_theme(self) -> None:
        self._root.configure(bg=self._col["window_bg"])

    def _setup_dark_mode_notification(self) -> None:
        """Schedule dark mode observer init after startup (lazy, ~3s).
        
        PyObjC Foundation import takes 2-3s; defer so the window opens first.
        """
        self._root.after(2000, self._init_dark_mode_observer)

    def _init_dark_mode_observer(self) -> None:
        """Lazy-init the ObjC dark mode listener (runs after window is open)."""
        try:
            from Foundation import (
                NSDistributedNotificationCenter,
                NSObject,
                objc,
            )
            class DarkModeObserver(NSObject):
                def onThemeChanged_(self, notification):
                    self._callback()
            observer = DarkModeObserver.alloc().init()
            observer._callback = self._on_system_theme_changed
            center = NSDistributedNotificationCenter.defaultCenter()
            center.addObserver_selector_name_object_(
                observer,
                "onThemeChanged:",
                "AppleInterfaceThemeChangedNotification",
                None
            )
            # Keep a reference to prevent garbage collection
            self._dark_mode_observer = observer
        except Exception:
            pass

    def _on_system_theme_changed(self, notification=None) -> None:
        """Called when system dark/light mode changes."""
        self._detect_dark_mode()
        self._col = _mac_colors(self._dark)
        self._apply_window_theme()
        self._update_widgets_theme()

    def _update_widgets_theme(self) -> None:
        """Update widget colors when theme changes."""
        # Update all widgets recursively
        def update_widget(widget):
            widget_class = widget.winfo_class()
            try:
                if widget_class in ("Frame", "Label", "Labelframe"):
                    widget.configure(bg=self._col["window_bg"])
                elif widget_class == "Button":
                    bg = self._col["btn_bg"]
                    fg = self._col["label_primary"]
                    widget.configure(bg=bg, fg=fg, activebackground=self._col["btn_hover"],
                                   activeforeground=self._col["label_primary"])
                elif widget_class == "Entry":
                    widget.configure(bg=self._col["entry_bg"], fg=self._col["label_primary"],
                                   insertbackground=self._col["label_primary"],
                                   readonlybackground=self._col["entry_bg"])
                elif widget_class == "Checkbutton":
                    widget.configure(bg=self._col["window_bg"], fg=self._col["label_primary"],
                                   activebackground=self._col["window_bg"],
                                   activeforeground=self._col["label_primary"],
                                   selectcolor=self._col["control_bg"])
                elif widget_class == "Radiobutton":
                    widget.configure(bg=self._col["window_bg"], fg=self._col["label_primary"],
                                   activebackground=self._col["window_bg"],
                                   activeforeground=self._col["label_primary"],
                                   selectcolor=self._col["control_bg"])
                elif widget_class == "Scale":
                    widget.configure(bg=self._col["window_bg"], fg=self._col["label_primary"],
                                   troughcolor=self._col["control_bg"])
                elif widget_class == "Scrollbar":
                    widget.configure(bg=self._col["window_bg"],
                                   troughcolor=self._col["control_bg"])
                elif widget_class == "Canvas":
                    widget.configure(bg=self._col["window_bg"])
                elif widget_class == "Listbox":
                    widget.configure(bg=self._col["entry_bg"], fg=self._col["label_primary"],
                                   selectbackground=self._col["control_active"],
                                   selectforeground=self._col["label_primary"])
            except tk.TclError:
                pass  # Widget might be destroyed
            # Recursively update children
            for child in widget.winfo_children():
                update_widget(child)
        
        update_widget(self._root)

    def _setup_signals(self) -> None:
        def _term(signum, frame):
            self._quit()
        signal.signal(signal.SIGTERM, _term)

    def _setup_keyboard(self) -> None:
        self._root.bind("<Escape>", lambda e: self._on_close())
        self._root.bind("<Command-,>", lambda e: self._on_close())
        self._root.bind("<Command-.>", lambda e: self._on_close())
        self._root.bind("<Command-w>", lambda e: self._on_close())

    def _on_close(self) -> None:
        # Always quit on window close — prevents ghost lingering in dock
        self._quit()

    def _quit(self) -> None:
        (CONFIG_DIR / "settings.pid").unlink(missing_ok=True)
        try:
            self._root.destroy()
        except Exception:
            pass
        sys.exit(0)

    # ── toolbar ─────────────────────────────────────────────────────────
    def _build_toolbar(self) -> None:
        c = self._col
        self._toolbar = tk.Frame(
            self._root, bg=self._col["toolbar_bg"], width=200,
        )
        self._toolbar.pack(side="left", fill="y")
        self._toolbar.pack_propagate(False)

        # Toolbar title
        tk.Label(self._toolbar, text="Settings",
                bg=self._col["toolbar_bg"], fg=self._col["label_primary"],
                font=("SF Pro Text", 15, "bold")).pack(
            anchor="w", padx=16, pady=(20, 16))

        # Separator
        sep = tk.Frame(self._toolbar, bg=self._col["separator"], height=1)
        sep.pack(fill="x", padx=12, pady=(0, 12))

        # Toolbar buttons — tk.Label-pohjainen (tk.Button ei kunnioita bg:tä macOS:llä)
        self._tab_buttons: dict[str, tk.Label] = {}
        for tab_id, tab_name, _ in TABS:
            btn = tk.Label(
                self._toolbar, text=tab_name,
                bg=self._col["toolbar_bg"],
                fg=self._col["label_primary"],
                font=("SF Pro Text", 13),
                anchor="w",
                padx=12, pady=8,
                cursor="hand2",
            )
            btn.pack(fill="x", padx=6, pady=(0, 2))
            # Klikkaus + hover
            btn.bind("<Button-1>", lambda e, t=tab_id: self._select_tab(t))
            btn.bind("<Enter>", lambda e, b=btn: b.configure(
                bg=self._col["toolbar_hover"]))
            btn.bind("<Leave>", lambda e, b=btn: self._on_tab_leave(b))
            self._tab_buttons[tab_id] = btn

        # Spacer
        tk.Frame(self._toolbar, bg=self._col["toolbar_bg"], height=1).pack(fill="x", expand=True)

        # Version label at bottom
        version_label = tk.Label(self._toolbar, text=f"Clairvoyant-Optics v{VERSION}",
                               bg=self._col["toolbar_bg"], fg=self._col["label_tertiary"],
                               font=("SF Pro Text", 10))
        version_label.pack(side="bottom", pady=(0, 20), padx=16, anchor="w")

    # ── content area ────────────────────────────────────────────────────
    def _build_content_area(self) -> None:
        c = self._col
        self._content_frame = tk.Frame(self._root, bg=c["window_bg"])
        self._content_frame.pack(side="left", fill="both", expand=True)
        self._pages: dict[str, tuple] = {}
        for tab_id, _, _ in TABS:
            # Each tab gets a scrollable canvas
            canvas = tk.Canvas(self._content_frame, bg=c["window_bg"],
                               highlightthickness=0)
            scrollbar = tk.Scrollbar(self._content_frame, orient="vertical",
                                     command=canvas.yview)
            scrollable = tk.Frame(canvas, bg=c["window_bg"])
            scrollable.bind("<Configure>",
                           lambda e, c=canvas: c.configure(scrollregion=c.bbox("all")))
            # Canvas window ID: stored so _select_tab can resize it
            cw_id = canvas.create_window((0, 0), window=scrollable, anchor="nw",
                                          width=500, height=400)
            # Always keep inner window width in sync with canvas width.
            # Tk's first <Configure> during pre-layout has width=1; skip that.
            canvas.bind("<Configure>",
                       lambda e, cid=cw_id, ca=canvas: (
                           ca.itemconfig(cid, width=e.width)
                           if e.width > 50 else None
                       ))
            canvas.configure(yscrollcommand=scrollbar.set)
            # Platform-specific drag (macOS trackpad two-finger)
            canvas.bind("<ButtonPress-2>", lambda e: canvas.scan_mark(e.x, e.y))
            canvas.bind("<B2-Motion>", lambda e: canvas.scan_dragto(e.x, e.y, gain=2))
            self._pages[tab_id] = (scrollable, canvas, scrollbar, cw_id)

    def _select_tab(self, tab_id: str) -> None:
        """Show the selected tab and hide others."""
        # Update toolbar button states
        # Päivitä aktiivinen tabi — käytä _tab_buttons-sanakirjaa
        for tab, btn in self._tab_buttons.items():
            if tab == tab_id:
                # Aktiivinen: selected-tausta + tumma teksti (varmistaa kontrastin)
                btn.configure(
                    bg=self._col["toolbar_selected"],
                    fg=self._col["label_primary"],
                )
                self._active_btn = btn
            else:
                # Inaktiivinen: toolbar-tausta + label-väri
                btn.configure(
                    bg=self._col["toolbar_bg"],
                    fg=self._col["label_primary"],
                )

        # Hide all canvases — scrollable frames are inside canvas windows
        for _, tab_data in self._pages.items():
            scrollable, canvas, scrollbar, cw_id = tab_data
            canvas.pack_forget()
            scrollbar.pack_forget()

        # Show selected tab
        scrollable, canvas, scrollbar, cw_id = self._pages[tab_id]
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        _clear_frame(scrollable)
        
        # Force the canvas window to the layout-allocated content width
        # canvas.winfo_width() can return 1 before the window is mapped on macOS Tk 8.6;
        # use _content_frame or _root geometry instead.
        try:
            content_w = self._content_frame.winfo_width()
            canvas_w = canvas.winfo_width()
            w = max(content_w, canvas_w, 400)
            canvas.itemconfig(cw_id, width=w)
        except Exception:
            pass  # Fallback to default width

        # Build tab content
        if tab_id == "general":
            self._build_general(scrollable)
        elif tab_id == "streams":
            self._build_streams(scrollable)
        elif tab_id == "notifications":
            self._build_notifications(scrollable)
        elif tab_id == "models":
            self._build_models(scrollable)
        elif tab_id == "faces":
            self._build_faces(scrollable)
        elif tab_id == "advanced":
            self._build_advanced(scrollable)
        
        # Remember active tab for refresh
        self._active_tab = tab_id
        
        # Force paint
        self._root.update_idletasks()

    # ── tab: General ────────────────────────────────────────────────────
    def _build_general(self, parent: tk.Frame) -> None:
        c = self._col
        self._section_header(parent, "General", "Application & API preferences")
        sf = self._section(parent)
        self._labeled_option(sf, "Log Level",
                             self._cfg.get("log_level", "INFO"),
                             ["DEBUG", "INFO", "WARNING", "ERROR"],
                             lambda v: self._set("log_level", v))
        self._mac_toggle(sf, "Launch at Login",
                         "Start automatically when you log in", "launch_at_login")

        # API server
        api_frame = tk.LabelFrame(sf, text="API Server", bg=c["window_bg"], fg=c["label_primary"],
                                font=("SF Pro Text", 11, "bold"))
        api_frame.pack(fill="x", pady=(0, 12))
        
        self._labeled_option(api_frame, "Host",
                             self._cfg.get("api_host", "127.0.0.1"),
                             ["127.0.0.1", "0.0.0.0", "localhost"],
                             lambda v: self._set("api_host", v))
        self._labeled_option(api_frame, "Port",
                             self._cfg.get("api_port", 8765),
                             [8080, 8765, 8000, 3000, 80, 443],
                             lambda v: self._set("api_port", v))
        self._mac_toggle(api_frame, "Enable API Server",
                         "Expose local API for integrations", "api_enabled")

        # Status indicator
        self._api_status_var = tk.StringVar(value="Stopped")
        status_label = tk.Label(api_frame, textvariable=self._api_status_var,
                              font=("SF Pro Text", 10),
                              bg=c["window_bg"], fg=self._col["label_secondary"])
        status_label.pack(anchor="w", pady=(4, 0))

    # ── tab: Streams ───────────────────────────────────────────────────
    def _build_streams(self, parent: tk.Frame) -> None:
        c = self._col
        self._section_header(parent, "Streams", "Camera stream configuration")
        sf = self._section(parent)

        # Streams list container (includes headers + rows)
        self._streams_list_frame = tk.Frame(sf, bg=c["window_bg"])
        self._streams_list_frame.pack(fill="both", expand=True, pady=(0, 10))

        # Add button
        btn = self._mac_button(sf, "Add Camera Stream",
                              self._add_camera_from_streams,
                              style="primary", padx=12, pady=4, font_size=12)
        btn.pack(anchor="w", pady=(0, 8))

        # Initial population
        self._refresh_streams_list()

    def _streams_empty_state(self, parent: tk.Frame) -> None:
        c = self._col
        ph = tk.Frame(parent, bg=c["window_bg"])
        ph.place(relx=0.5, rely=0.38, anchor="center")
        tk.Label(ph, text="No Cameras", font=("SF Pro Text", 16, "bold"),
                fg=c["label_secondary"], bg=c["window_bg"]).pack()
        tk.Label(ph, text="Add a camera stream to start monitoring.",
                font=("SF Pro Text", 12),
                fg=c["label_tertiary"], bg=c["window_bg"]).pack(pady=(4, 0))

    def _add_camera_from_streams(self) -> None:
        cameras = self._cfg.get("cameras", [])
        cameras.append({"name": f"Camera {len(cameras) + 1}", "stream_url": "", "snap_url": ""})
        self._cfg["cameras"] = cameras
        save_cameras(cameras)
        self._refresh_streams_list()

    def _remove_camera(self, idx: int) -> None:
        cameras = self._cfg.get("cameras", [])
        if 0 <= idx < len(cameras):
            cameras.pop(idx)
        self._cfg["cameras"] = cameras
        save_cameras(cameras)
        self._refresh_streams_list()

    def _refresh_streams_list(self) -> None:
        """Refresh the streams list UI."""
        # Clear existing list
        for widget in self._streams_list_frame.winfo_children():
            widget.destroy()
        
        c = self._col
        cameras = self._cfg.get("cameras", [])
        
        if not cameras:
            self._streams_empty_state(self._streams_list_frame)
            return
            
        # Header
        header = tk.Frame(self._streams_list_frame, bg=c["window_bg"])
        header.pack(fill="x", pady=(0, 4))
        tk.Label(header, text="Name", font=("SF Pro Text", 11, "bold"),
                fg=c["label_primary"], bg=c["window_bg"], width=18).pack(side="left")
        tk.Label(header, text="Stream URL", font=("SF Pro Text", 11, "bold"),
                fg=c["label_primary"], bg=c["window_bg"]).pack(side="left", fill="x", expand=True)
        tk.Label(header, text="Snap URL", font=("SF Pro Text", 11, "bold"),
                fg=c["label_primary"], bg=c["window_bg"]).pack(side="left", fill="x", expand=True)
        tk.Label(header, text="Enabled", font=("SF Pro Text", 11, "bold"),
                fg=c["label_primary"], bg=c["window_bg"], width=8).pack(side="right")
        
        # Stream rows
        for i, cam in enumerate(cameras):
            row = tk.Frame(self._streams_list_frame, bg=c["window_bg"])
            row.pack(fill="x", pady=(2, 0))

            # Name
            name_var = tk.StringVar(value=cam.get("name", ""))
            name_entry = tk.Entry(row, textvariable=name_var,
                                bg=self._col["entry_bg"], fg=self._col["label_primary"],
                                insertbackground=self._col["label_primary"],
                                relief="flat", bd=0, highlightthickness=0,
                                font=("SF Pro Text", 11))
            name_entry.pack(side="left", ipady=4, padx=(0, 4), fill="x", expand=True)
            name_entry.bind("<FocusOut>", lambda e, idx=i, var=name_var:
                          self._update_camera_field(idx, "name", var.get()))

            # Stream URL
            url_var = tk.StringVar(value=cam.get("stream_url", ""))
            url_entry = tk.Entry(row, textvariable=url_var,
                               bg=self._col["entry_bg"], fg=self._col["label_primary"],
                               insertbackground=self._col["label_primary"],
                               relief="flat", bd=0, highlightthickness=0,
                               font=("SF Pro Text", 11))
            url_entry.pack(side="left", ipady=4, padx=(0, 4), fill="x", expand=True)
            url_entry.bind("<FocusOut>", lambda e, idx=i, var=url_var:
                          self._update_camera_field(idx, "stream_url", var.get()))

            # Snap URL
            snap_var = tk.StringVar(value=cam.get("snap_url", ""))
            snap_entry = tk.Entry(row, textvariable=snap_var,
                                bg=self._col["entry_bg"], fg=self._col["label_primary"],
                                insertbackground=self._col["label_primary"],
                                relief="flat", bd=0, highlightthickness=0,
                                font=("SF Pro Text", 11))
            snap_entry.pack(side="left", ipady=4, padx=(0, 4), fill="x", expand=True)
            snap_entry.bind("<FocusOut>", lambda e, idx=i, var=snap_var:
                          self._update_camera_field(idx, "snap_url", var.get()))

            # Enabled toggle
            enabled_var = tk.BooleanVar(value=cam.get("enabled", True))
            enabled_check = tk.Checkbutton(row, variable=enabled_var,
                                         bg=self._col["window_bg"],
                                         fg=self._col["label_primary"],
                                         selectcolor=self._col["control_bg"],
                                         activebackground=self._col["window_bg"],
                                         activeforeground=self._col["label_primary"])
            enabled_check.pack(side="right")
            enabled_check.bind("<Button-1>", lambda e, idx=i, var=enabled_var:
                             self._update_camera_field(idx, "enabled", var.get()))

            # Remove button
            rm_btn = tk.Button(row, text="✕", bg=self._col["window_bg"],
                             fg=self._col["label_secondary"], font=("SF Pro Text", 10),
                             width=2, height=1, relief="flat", bd=0,
                             command=lambda idx=i: self._remove_camera(idx))
            rm_btn.pack(side="right", padx=(4, 0))
            rm_btn.bind("<Enter>", lambda e, b=rm_btn: b.configure(
                bg=self._col["label_secondary"], fg=self._col["window_bg"]))
            rm_btn.bind("<Leave>", lambda e, b=rm_btn: b.configure(
                bg=self._col["window_bg"], fg=self._col["label_secondary"]))

    def _update_camera_field(self, index: int, field: str, value) -> None:
        """Update a specific field of a camera config."""
        cameras = self._cfg.get("cameras", [])
        if 0 <= index < len(cameras):
            cameras[index][field] = value
            self._cfg["cameras"] = cameras
            save_cameras(cameras)
            # Refresh the list to reflect changes
            if self._active_tab == "streams":
                self._refresh_streams_list()

    # ── tab: Notifications ───────────────────────────────────────────
    def _build_notifications(self, parent: tk.Frame) -> None:
        c = self._col
        self._section_header(parent, "Notifications", "Alert sounds and Do Not Disturb")
        sf = self._section(parent)
        
        self._mac_toggle(sf, "Enable Notifications",
                        "Show notifications for detected persons", "notifications_enabled")
        self._mac_toggle(sf, "Notify on Family Members",
                        "Alert when family members are detected", "notify_on_family")
        self._mac_toggle(sf, "Notify on Unknown Persons",
                        "Alert when unknown persons are detected", "notify_on_unknown")
        
        # Sound selection
        sound_frame = tk.LabelFrame(sf, text="Alert Sounds", bg=c["window_bg"], fg=c["label_primary"],
                                  font=("SF Pro Text", 11, "bold"))
        sound_frame.pack(fill="x", pady=(0, 12))
        
        self._labeled_option(sound_frame, "Family Sound",
                             self._cfg.get("notification_sound_family", "default"),
                             ["default", "sosumi", "pop", "funk", "glass", "hero", "morse", "submarine"],
                             lambda v: self._set("notification_sound_family", v))
        self._labeled_option(sound_frame, "Unknown Sound",
                             self._cfg.get("notification_sound_alert", "alarm"),
                             ["default", "sosumi", "pop", "funk", "glass", "hero", "morse", "submarine", "bouquet", "alarm"],
                             lambda v: self._set("notification_sound_alert", v))
        
        # Do Not Disturb
        dnd_frame = tk.LabelFrame(sf, text="Do Not Disturb", bg=c["window_bg"], fg=c["label_primary"],
                                font=("SF Pro Text", 11, "bold"))
        dnd_frame.pack(fill="x", pady=(0, 12))
        
        self._labeled_time_entry(dnd_frame, "Start Time",
                                self._cfg.get("notification_dnd_start", "22:00"),
                                lambda v: self._set("notification_dnd_start", v))
        self._labeled_time_entry(dnd_frame, "End Time",
                                self._cfg.get("notification_dnd_end", "06:00"),
                                lambda v: self._set("notification_dnd_end", v))

    # ── tab: Models ──────────────────────────────────────────────────
    MODEL_VERSIONS = {
        "yolov8n.onnx": "1",
        "det_10g.onnx": "1", 
        "w600k_r50.onnx": "1",
    }
    
    MODEL_URLS = {
        "yolov8n.onnx": "https://github.com/petekaik/clairvoyant-optics/releases/download/models-v1/yolov8n.onnx",
        "det_10g.onnx": "https://github.com/petekaik/clairvoyant-optics/releases/download/models-v1/det_10g.onnx",
        "w600k_r50.onnx": "https://github.com/petekaik/clairvoyant-optics/releases/download/models-v1/w600k_r50.onnx",
    }

    @property
    def _models_dir(self) -> Path:
        return Path(self._cfg.get("models_dir", "~/.clairvoyant-optics/models")).expanduser()

    def _model_version_label(self, name: str) -> str:
        return "(v" + self.MODEL_VERSIONS.get(name, "?") + ")"

    def _model_needs_download(self, name: str) -> tuple:
        """Check if model file exists on disk. Returns (needs_download, version_str)."""
        ver = self.MODEL_VERSIONS.get(name, "?")
        model_path = self._models_dir / name
        if model_path.exists():
            return False, f"(v{ver})"
        return True, f"(v{ver})"

    def _auto_download_missing(self) -> None:
        """Auto-download missing models on first launch."""
        try:
            for name in self._model_status_labels:
                need, _ = self._model_needs_download(name)
                if need:
                    self._download_model(name)
        except Exception:
            pass

    def _build_models(self, parent: tk.Frame) -> None:
        c = self._col
        self._section_header(parent, "Model Download", "Download and manage AI models")
        
        # Model download section
        model_sf = self._section(parent)
        
        # Model data: name, filename, size (MB)
        models = [
            ("Person Detection", "yolov8n.onnx", 6.2),
            ("Face Detection", "det_10g.onnx", 4.8),
            ("Face Recognition", "w600k_r50.onnx", 95.1)
        ]
        
        self._model_status_labels = {}
        self._model_buttons = {}
        
        for display_name, filename, size_mb in models:
            # Model row
            row = tk.Frame(model_sf, bg=c["window_bg"])
            row.pack(fill="x", pady=(0, 8))
            
            # Info
            info_frame = tk.Frame(row, bg=c["window_bg"])
            info_frame.pack(side="left", fill="x", expand=True, padx=(0, 12))
            
            tk.Label(info_frame, text=display_name, font=("SF Pro Text", 11, "bold"),
                    fg=c["label_primary"], bg=c["window_bg"]).pack(anchor="w")
            tk.Label(info_frame, text=f"{size_mb} MB {self._model_version_label(filename)}",
                    font=("SF Pro Text", 9),
                    fg=c["label_tertiary"], bg=c["window_bg"]).pack(anchor="w")
            
            # Status
            status_var = tk.StringVar(value="Checking...")
            self._model_status_labels[filename] = status_var
            status_label = tk.Label(row, textvariable=status_var,
                                  font=("SF Pro Text", 10),
                                  bg=c["window_bg"], fg=self._col["label_secondary"],
                                  width=12)
            status_label.pack(side="left")
            
            # Button
            btn = tk.Button(row, text="Download", font=("SF Pro Text", 10),
                          bg=self._col["btn_bg"], fg=self._col["label_primary"],
                          activebackground=self._col["btn_hover"],
                          activeforeground=self._col["label_primary"],
                          relief="flat", bd=0, padx=12, pady=4,
                          width=10)
            btn.pack(side="right")
            self._model_buttons[filename] = btn
            
            # Hover effects
            btn.bind("<Enter>", lambda e, b=btn: b.configure(
                bg=self._col["btn_hover"]))
            btn.bind("<Leave>", lambda e, b=btn: b.configure(
                bg=self._col["btn_bg"] if not self._download_in_progress.get(filename, False) 
                else self._col["btn_active"]))
            
            # Command will be set after checking status
            
        # Check initial status
        self._refresh_ml_status()

    def _refresh_ml_status(self) -> None:
        """Check status of all models and update UI."""
        if not hasattr(self, '_model_status_labels'):
            return
            
        c = self._col
        self._download_in_progress = getattr(self, '_download_in_progress', {})
        
        for filename, status_var in self._model_status_labels.items():
            needs_dl, version_str = self._model_needs_download(filename)
            button = self._model_buttons[filename]
            
            if needs_dl:
                status_var.set("Not Downloaded")
                if self._download_in_progress.get(filename, False):
                    status_var.set("Downloading...")
                    button.configure(state="disabled", bg=self._col["label_tertiary"],
                                   fg=self._col["label_secondary"])
                else:
                    button.configure(state="normal", text="Download",
                                   bg=self._col["btn_bg"], fg=self._col["label_primary"],
                                   command=lambda f=filename: self._download_model(f))
            else:
                status_var.set(f"Downloaded {version_str}")
                button.configure(state="disabled", text="Downloaded",
                               bg=self._col["label_tertiary"], fg=self._col["label_secondary"])

    def _download_model(self, model_name: str) -> None:
        """Start downloading a model in a background thread."""
        if not hasattr(self, '_download_in_progress'):
            self._download_in_progress = {}
            
        if self._download_in_progress.get(model_name, False):
            return  # Already downloading
            
        # Update UI
        self._download_in_progress[model_name] = True
        self._refresh_ml_status()
        
        # Start download in background thread
        import threading
        thread = threading.Thread(target=self._download_model_thread, 
                                args=(model_name,), daemon=True)
        thread.start()

    def _download_model_thread(self, model_name: str) -> None:
        """Download model in background thread."""
        try:
            from src.service.ml_manager import MLManager
            import time
            
            # Create MLManager instance just for downloading
            ml = MLManager(config=self._cfg, models_dir=self._models_dir)
            
            # Start download
            success = ml.download_model(model_name)
            
            # Update UI on main thread
            def update_ui():
                self._download_in_progress[model_name] = False
                self._refresh_ml_status()
                if success:
                    self._set_status(f"Downloaded {model_name}")
                else:
                    self._set_status(f"Failed to download {model_name}")
            
            self._root.after(0, update_ui)
            
        except Exception as e:
            def update_ui():
                self._download_in_progress[model_name] = False
                self._refresh_ml_status()
                self._set_status(f"Error: {str(e)}")
            self._root.after(0, update_ui)

    def _set_status(self, message: str) -> None:
        """Set temporary status message."""
        # Simple implementation - could be enhanced
        pass

    # ── tab: Faces ───────────────────────────────────────────────────
    def _build_faces(self, parent: tk.Frame) -> None:
        c = self._col
        self._section_header(parent, "Faces", "Manage enrolled faces")
        sf = self._section(parent)

        # Header
        header = tk.Frame(sf, bg=c["window_bg"])
        header.pack(fill="x", pady=(0, 8))
        tk.Label(header, text="Name", font=("SF Pro Text", 11, "bold"),
                fg=c["label_primary"], bg=c["window_bg"], width=15).pack(side="left")
        tk.Label(header, text="Camera", font=("SF Pro Text", 11, "bold"),
                fg=c["label_primary"], bg=c["window_bg"], width=8).pack(side="left")
        tk.Label(header, text="Samples", font=("SF Pro Text", 11, "bold"),
                fg=c["label_primary"], bg=c["window_bg"], width=10).pack(side="left")
        tk.Label(header, text="Last Seen", font=("SF Pro Text", 11, "bold"),
                fg=c["label_primary"], bg=c["window_bg"]).pack(side="left", expand=True)

        # Faces list container
        self._faces_list_frame = tk.Frame(sf, bg=c["window_bg"])
        self._faces_list_frame.pack(fill="both", expand=True, pady=(0, 10))

        # Enroll new face section
        enroll_sf = self._section(parent, "Enroll New Face")

        # Name entry
        self._face_name_var = tk.StringVar()
        self._labeled_entry(enroll_sf, "Name", "", 
                           lambda v: self._face_name_var.set(v))

        # Capture button
        self._enroll_status_var = tk.StringVar(value="Ready to enroll")
        tk.Label(enroll_sf, textvariable=self._enroll_status_var,
                 font=("SF Pro Text", 11),
                 bg=c["window_bg"], fg=c[("label_secondary")]).pack(anchor="w", pady=(8, 0))

        self._capture_btn = self._mac_button(
            enroll_sf, "Capture from Camera", 
            self._capture_face,
            style="primary", padx=12, pady=4, font_size=12
        )
        self._capture_btn.pack(pady=(4, 0))

        # Refresh faces list
        self._refresh_faces()

    def _refresh_faces(self) -> None:
        """Refresh the list of registered faces."""
        # Clear existing list
        for widget in self._faces_list_frame.winfo_children():
            widget.destroy()
        
        c = self._col
        try:
            result = _ipc_call("faces.list")
            if result and isinstance(result, list):
                if not result:
                    tk.Label(self._faces_list_frame, text="No faces enrolled", 
                             font=("SF Pro Text", 11),
                             fg=c["label_secondary"], bg=c["window_bg"]).pack()
                else:
                    for face in result:
                        row = tk.Frame(self._faces_list_frame, bg=c["window_bg"])
                        row.pack(fill="x", pady=(4, 0))
                        
                        tk.Label(row, text=face.get("name", "Unknown"), 
                                font=("SF Pro Text", 11),
                                fg=c["label_primary"], bg=c["window_bg"]).pack(side="left", width=15)
                        tk.Label(row, text=face.get("camera", "Any"), 
                                font=("SF Pro Text", 10),
                                fg=c["label_secondary"], bg=c["window_bg"]).pack(side="left", width=8)
                        tk.Label(row, text=str(face.get("samples", 0)), 
                                font=("SF Pro Text", 10),
                                fg=c["label_secondary"], bg=c["window_bg"]).pack(side="left", width=10)
                        tk.Label(row, text=face.get("last_seen", "Never"), 
                                font=("SF Pro Text", 10),
                                fg=c["label_secondary"], bg=c["window_bg"]).pack(side="left", expand=True)
                        
                        # Delete button
                        del_btn = self._mac_button(
                            row, "Delete", 
                            lambda n=face.get("name"): self._delete_face(n),
                            style="destructive", padx=8, pady=2, font_size=10
                        )
                        del_btn.pack(side="right")
            else:
                tk.Label(self._faces_list_frame, text="Unable to load faces", 
                         font=("SF Pro Text", 11),
                         fg=c["label_secondary"], bg=c["window_bg"]).pack()
        except Exception:
            tk.Label(self._faces_list_frame, text="Error loading faces", 
                     font=("SF Pro Text", 11),
                     fg=c["label_secondary"], bg=c["window_bg"]).pack()

    def _capture_face(self) -> None:
        """Capture a face from camera for enrollment."""
        name = self._face_name_var.get().strip()
        if not name:
            self._enroll_status_var.set("Please enter a name")
            self._enroll_status_var.set("Please enter a name")
            return
            
        self._enroll_status_var.set("Capturing...")
        self._capture_btn.configure(state="disabled")
        
        # Call IPC to capture face
        def capture_thread():
            try:
                result = _ipc_call("faces.enroll", {"name": name})
                def update_ui():
                    self._capture_btn.configure(state="normal")
                    if result and "result" in result:
                        self._enroll_status_var.set(f"Enrolled '{name}' successfully")
                        self._face_name_var.set("")  # Clear name field
                        self._refresh_faces()  # Refresh list
                    else:
                        error_msg = result.get("error", {}).get("message", "Unknown error") if result else "No response"
                        self._enroll_status_var.set(f"Failed: {error_msg}")
                self._root.after(0, update_ui)
            except Exception as e:
                def update_ui():
                    self._capture_btn.configure(state="normal")
                    self._enroll_status_var.set(f"Error: {str(e)}")
                self._root.after(0, update_ui)
        
        import threading
        thread = threading.Thread(target=capture_thread, daemon=True)
        thread.start()

    def _delete_face(self, name: str) -> None:
        """Delete a face from the database."""
        if not name:
            return
            
        def delete_thread():
            try:
                result = _ipc_call("faces.delete", {"name": name})
                def update_ui():
                    if result and "result" in result:
                        self._refresh_faces()  # Refresh list
                    else:
                        error_msg = result.get("error", {}).get("message", "Unknown error") if result else "No response"
                        # Show error - could use a dialog
                        pass
                self._root.after(0, update_ui)
            except Exception as e:
                def update_ui():
                    # Show error
                    pass
                self._root.after(0, update_ui)
        
        import threading
        thread = threading.Thread(target=delete_thread, daemon=True)
        thread.start()

    # ── tab: Advanced ────────────────────────────────────────────────
    def _build_advanced(self, parent: tk.Frame) -> None:
        c = self._col
        self._section_header(parent, "Advanced", "System and developer options")
        sf = self._section(parent)
        
        # Battery optimization
        battery_frame = tk.LabelFrame(sf, text="Battery Optimization", bg=c["window_bg"], fg=c["label_primary"],
                                    font=("SF Pro Text", 11, "bold"))
        battery_frame.pack(fill="x", pady=(0, 12))
        
        self._mac_toggle(battery_frame, "Pause on Battery",
                        "Stop processing when running on battery", "pause_on_battery")
        self._mac_toggle(battery_frame, "Pause When Away",
                        "Stop processing when away from known WiFi networks", "pause_when_away")
        self._labeled_option(battery_frame, "Poll Interval (seconds)",
                             self._cfg.get("battery_poll_interval", 30),
                             [10, 15, 20, 30, 60, 120],
                             lambda v: self._set("battery_poll_interval", v))
        
        # Home WiFi SSIDs
        wifi_frame = tk.LabelFrame(sf, text="Known WiFi Networks", bg=c["window_bg"], fg=c["label_primary"],
                                 font=("SF Pro Text", 11, "bold"))
        wifi_frame.pack(fill="x", pady=(0, 12))
        
        self._labeled_entry(wifi_frame, "SSIDs (comma-separated)",
                           self._cfg.get("home_ssids", ""),
                           lambda v: self._set("home_ssids", v))
        
        # Telemetry
        tel_frame = tk.LabelFrame(sf, text="Telemetry", bg=c["window_bg"], fg=c["label_primary"],
                                font=("SF Pro Text", 11, "bold"))
        tel_frame.pack(fill="x", pady=(0, 12))
        
        self._mac_toggle(tel_frame, "Share Usage Statistics",
                        "Help improve the app by sharing anonymous usage data", "auto_update")
        self._mac_toggle(tel_frame, "Share Error Reports",
                        "Automatically send crash reports to improve stability", "error_reporting")
        
        # Model storage location
        models_frame = tk.LabelFrame(sf, text="Model Storage", bg=c["window_bg"], fg=c["label_primary"],
                                   font=("SF Pro Text", 11, "bold"))
        models_frame.pack(fill="x", pady=(0, 12))
        
        self._labeled_entry(models_frame, "Models Directory",
                           self._cfg.get("models_dir", "~/.clairvoyant-optics/models"),
                           lambda v: self._set("models_dir", v))

    # ── helpers ────────────────────────────────────────────────────────
    def _section_header(self, parent: tk.Frame, title: str, description: str) -> None:
        c = self._col
        header = tk.Frame(parent, bg=c["window_bg"])
        header.pack(fill="x", pady=(0, 16))
        tk.Label(header, text=title, font=("SF Pro Text", 15, "bold"),
                fg=c["label_primary"], bg=c["window_bg"]).pack(anchor="w", pady=(0, 2))
        tk.Label(header, text=description, font=("SF Pro Text", 11),
                fg=c["label_secondary"], bg=c["window_bg"]).pack(anchor="w")

    def _section(self, parent: tk.Frame, title: str = None) -> tk.Frame:
        c = self._col
        if title:
            frame = tk.LabelFrame(parent, text=title, bg=c["window_bg"], fg=c["label_primary"],
                               font=("SF Pro Text", 12, "bold"),
                               padx=12, pady=8)
        else:
            frame = tk.Frame(parent, bg=c["window_bg"])
        frame.pack(fill="x", pady=(0, 20))
        return frame

    def _labeled_option(self, parent: tk.Frame, label: str, value, options, callback) -> None:
        c = self._col
        frame = tk.Frame(parent, bg=c["window_bg"])
        frame.pack(fill="x", pady=(0, 10))
        tk.Label(frame, text=label, font=("SF Pro Text", 12),
                fg=c["label_primary"], bg=c["window_bg"], width=20, anchor="w").pack(side="left")
        var = tk.StringVar(value=str(value))
        option_menu = tk.OptionMenu(frame, var, *options, 
                                  lambda v: (var.set(v), callback(v)))
        option_menu.configure(bg=self._col["entry_bg"], fg=self._col["label_primary"],
                            activebackground=self._col["btn_hover"],
                            activeforeground=self._col["label_primary"],
                            relief="flat", bd=0, highlightthickness=0,
                            width=18, font=("SF Pro Text", 12))
        option_menu["menu"].configure(bg=self._col["entry_bg"], fg=self._col["label_primary"],
                                     font=("SF Pro Text", 12))
        option_menu.pack(side="right")
        if not hasattr(self, '_option_menus'):
            self._option_menus = []
        self._option_menus.append(option_menu)

    def _labeled_entry(self, parent: tk.Frame, label: str, placeholder: str, callback) -> None:
        c = self._col
        frame = tk.Frame(parent, bg=c["window_bg"])
        frame.pack(fill="x", pady=(0, 10))
        tk.Label(frame, text=label, font=("SF Pro Text", 12),
                fg=c["label_primary"], bg=c["window_bg"], width=20, anchor="w").pack(side="left")
        entry = tk.Entry(frame, width=30,
                        bg=self._col["entry_bg"], fg=self._col["label_primary"],
                        insertbackground=self._col["label_primary"],
                        relief="flat", bd=0, highlightthickness=0,
                        font=("SF Pro Text", 12))
        entry.pack(side="left", fill="x", expand=True, ipady=4)
        if placeholder:
            entry.insert(0, placeholder)
            entry.configure(fg=self._col["label_tertiary"])
            def on_focus_in(event):
                if entry.get() == placeholder:
                    entry.delete(0, tk.END)
                    entry.configure(fg=self._col["label_primary"])
            def on_focus_out(event):
                if not entry.get():
                    entry.insert(0, placeholder)
                    entry.configure(fg=self._col["label_tertiary"])
            entry.bind("<FocusIn>", on_focus_in)
            entry.bind("<FocusOut>", on_focus_out)
        entry.bind("<FocusOut>", lambda e: callback(entry.get()))
        entry.bind("<Return>", lambda e: callback(entry.get()))

    def _labeled_time_entry(self, parent: tk.Frame, label: str, value: str, callback) -> None:
        c = self._col
        frame = tk.Frame(parent, bg=c["window_bg"])
        frame.pack(fill="x", pady=(0, 10))
        tk.Label(frame, text=label, font=("SF Pro Text", 12),
                fg=c["label_primary"], bg=c["window_bg"], width=20, anchor="w").pack(side="left")
        entry = tk.Entry(frame, width=10,
                        bg=self._col["entry_bg"], fg=self._col["label_primary"],
                        insertbackground=self._col["label_primary"],
                        relief="flat", bd=0, highlightthickness=0,
                        font=("SF Pro Text", 12))
        entry.pack(side="left", ipady=4)
        if value:
            entry.insert(0, value)
        entry.bind("<FocusOut>", lambda e: self._validate_and_callback(entry, callback))
        entry.bind("<Return>", lambda e: self._validate_and_callback(entry, callback))

    def _validate_and_callback(self, entry: tk.Entry, callback) -> None:
        """Validate HH:MM time format and call callback."""
        import re
        value = entry.get().strip()
        if re.match(r"^([01][0-9]|2[0-3]):[0-5][0-9]$", value):
            entry.configure(fg=self._col["label_primary"])
            callback(value)
        else:
            entry.configure(fg="#ff453a")  # Red for error
            # Don't call callback for invalid input

    def _on_tab_leave(self, btn: tk.Label) -> None:
        """Hover-leave: palauta tausta, paitsi aktiivisella tabilla."""
        if btn == getattr(self, '_active_btn', None):
            btn.configure(bg=self._col["toolbar_selected"])
        else:
            btn.configure(bg=self._col["toolbar_bg"])

    def _mac_button(self, parent: tk.Frame, text: str, command,
                   style: str = "secondary", padx: int = 8, pady: int = 4,
                   font_size: int = 11) -> tk.Label:
        """Create a macOS-style button using tk.Label (tk.Button doesn't respect bg on macOS)."""
        c = self._col
        if style == "primary":
            bg = self._col["btn_bg"]
            fg = self._col["btn_fg"]
            activebg = self._col["btn_hover"]
            activefg = self._col["btn_fg"]
        elif style == "destructive":
            bg = self._col["window_bg"]
            fg = self._col["destructive"]
            activebg = self._col["label_secondary"]
            activefg = self._col["window_bg"]
        else:  # secondary
            bg = self._col["window_bg"]
            fg = self._col["label_primary"]
            activebg = self._col["label_secondary"]
            activefg = self._col["window_bg"]

        btn = tk.Label(
            parent, text=text,
            bg=bg, fg=fg,
            font=("SF Pro Text", font_size),
            padx=padx, pady=pady,
            cursor="hand2",
        )
        # Klikkaus
        btn.bind("<Button-1>", lambda e: command() if command else None)
        # Hover effects — käytä dictionary statea (Label ei salli custom attribuutteja)
        state = {"bg": bg, "fg": fg}
        btn.bind("<Enter>", lambda e, b=btn, s=state: b.configure(bg=activebg, fg=activefg))
        btn.bind("<Leave>", lambda e, b=btn, s=state: b.configure(bg=s["bg"], fg=s["fg"]))
        return btn

    # ── mousewheel handling ────────────────────────────────────────────
    def _on_mousewheel(self, event) -> None:
        """Handle mousewheel events for cross-platform scrolling.

        macOS trackpad: event.delta is ±1 to ±100+, sent as smooth scroll events.
        Windows/mouse: event.delta is ±120 per notch.
        Only scrolls if content actually overflows the viewport.
        """
        if not (hasattr(self, '_active_tab') and self._active_tab in self._pages):
            return
        _, canvas, _, _ = self._pages[self._active_tab]

        # Don't scroll content that already fits
        view = canvas.yview()
        if view[0] == 0.0 and view[1] == 1.0:
            return  # All content visible, nothing to scroll

        delta = event.delta
        if abs(delta) >= 60:
            # Hiiri / Windows – 120-yksikköä pykälässä
            steps = int(-1 * delta / 120)
        else:
            # macOS trackpad – yksi rivi per scroll-event (trackpad lähettää
            # monta eventtiä per pykälä, joten 1 riittää hyvään tuntumaan)
            steps = -1 if delta > 0 else 1
        canvas.yview_scroll(steps, "units")

    def _on_scroll_up(self, event) -> None:
        """Handle scroll up for Linux/X11 (Button-4)."""
        if hasattr(self, '_active_tab') and self._active_tab in self._pages:
            _, canvas, _, _ = self._pages[self._active_tab]
            canvas.yview_scroll(-1, "units")

    def _on_scroll_down(self, event) -> None:
        """Handle scroll down for Linux/X11 (Button-5)."""
        if hasattr(self, '_active_tab') and self._active_tab in self._pages:
            _, canvas, _, _ = self._pages[self._active_tab]
            canvas.yview_scroll(1, "units")


# ── helpers ─────────────────────────────────────────────────────────────
    def _mac_toggle(self, parent: tk.Frame, title: str, subtitle: str, key: str) -> None:
        """macOS-tyylinen toggle-kytkin käyttäen Canvas-piirtoa."""
        c = self._col
        row = tk.Frame(parent, bg=c["window_bg"])
        row.pack(fill="x", pady=(0, 8))
        
        # Vasen puoli: tekstit
        left = tk.Frame(row, bg=c["window_bg"])
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=title, font=("SF Pro Text", 13),
                 fg=c["label_primary"], bg=c["window_bg"]).pack(anchor="w")
        tk.Label(left, text=subtitle, font=("SF Pro Text", 11),
                 fg=c["label_secondary"], bg=c["window_bg"]).pack(anchor="w", pady=(2, 0))
        
        # Oikea puoli: piirretty toggle (Canvas)
        toggle_w = 44
        toggle_h = 24
        toggle_canvas = tk.Canvas(row, width=toggle_w, height=toggle_h,
                                  bg=c["window_bg"], highlightthickness=0,
                                  bd=0)
        toggle_canvas.pack(side="right", padx=(8, 0))
        
        var = tk.BooleanVar(value=bool(self._cfg.get(key)))
        
        def _draw_toggle(state: bool):
            toggle_canvas.delete("all")
            track_color = c["toggle_track_on"] if state else c["toggle_track_off"]
            knob_x = 23 if state else 5
            
            # Track — pyöristetty suorakulmio (ellipsi toimii paremmin tkinterissä)
            r = toggle_h // 2
            toggle_canvas.create_oval(0, 0, toggle_h, toggle_h,
                                      fill=track_color, outline="", tags="track")
            toggle_canvas.create_oval(toggle_w - toggle_h, 0, toggle_w, toggle_h,
                                      fill=track_color, outline="", tags="track")
            toggle_canvas.create_rectangle(r, 0, toggle_w - r, toggle_h,
                                          fill=track_color, outline="", tags="track")
            
            # Knob (nuppi)
            knob_r = toggle_h - 4
            toggle_canvas.create_oval(knob_x, 2, knob_x + knob_r, toggle_h - 2,
                                     fill=c["toggle_knob"], outline="",
                                     tags="knob")
        
        def _toggle_click(event):
            var.set(not var.get())
            self._set(key, var.get())
            _draw_toggle(var.get())
        
        _draw_toggle(var.get())
        toggle_canvas.bind("<Button-1>", _toggle_click)
        
        # Tallenna viittaukset
        if not hasattr(self, '_toggle_canvases'):
            self._toggle_canvases = []
        self._toggle_canvases.append((toggle_canvas, var, _draw_toggle))


def _clear_frame(frame: tk.Frame) -> None:
    for w in frame.winfo_children():
        w.destroy()


# ── main ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    window = SettingsWindow()
    window._root.mainloop()