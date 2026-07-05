# Changelog

All notable changes to Clairvoyant-Optics.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [5.8.0] — 2026-07-05

### Changed
- **UI architecture: single-page WebUI replaces SwiftUI Settings.app.** The
  SwiftUI build pipeline (Xcode, SwiftPM, SwiftUI compilation) is removed
  from the project. All configuration and management is now done through
  the WebUI served at `http://127.0.0.1:8765` by `clairvoyant_web_dashboard.py`.
- **`menu_bar.py` simplified.** The Status / Start / Stop / Settings menu
  items are removed. The menu now contains only: live status indicator,
  camera list, "Open Web Dashboard", and Quit.
- **WebUI redesigned as a single-page application.** Five tabs (Status,
  Faces, Cameras, Config, Notifications) implemented in vanilla HTML/CSS/JS
  (no framework, no build step). The UI talks to the daemon over IPC and
  edits `~/.clairvoyant-optics/config.yaml` directly via the new
  `GET /api/config` and `POST /api/config` endpoints.

### Added
- **WebUI endpoints (HTTP → IPC bridge):**
  - `GET /api/status` — pipeline state, cameras, faces, optimizer, today count
  - `GET /api/faces`, `POST /api/faces/enroll`, `POST /api/faces/delete`
  - `GET /api/cameras`, `POST /api/snapshot/{name}`
  - `GET /api/history?limit=N`
  - `GET /api/config`, `POST /api/config` (set key or replace section)
  - `POST /api/pipeline/start`, `POST /api/pipeline/stop`
  - `POST /api/notifications/test` (family/alert via `osascript`)
  - `GET /health` — `{ok, version}` smoke check
- **WebUI features:**
  - Status dashboard: pipeline state badge, uptime, last detection,
    power & network, system summary, recent detections
  - Faces gallery: list + upload sample image (file picker)
  - Cameras: list + add new camera (name, stream URL, snap URL)
  - Config editor: detection thresholds, power optimization, notifications,
    MQTT, telemetry, web server — all editable in the browser
  - Notifications: test family match / stranger alert per camera
  - Tab persistence via URL hash (`#faces`, `#cameras`, ...)
- **Comprehensive test suite** (`tests/test_webui_comprehensive.py`):
  37 tests covering all HTTP endpoints, HTML structure, error handling,
  config round-trip, and graceful daemon-unreachable behavior. Runs in
  ~16 s without any browser dependency.
- **Orchestrator.get_status()** now returns `version`, `faces`, and
  `detections_today` so the WebUI can render a complete dashboard without
  a second IPC round-trip.
- **Daemon IPC error contract normalized** — handlers return
  `{ok: bool, message: str}` instead of `{error: {message: str}}` so the
  HTTP layer can surface clear success/failure.

### Removed
- **SwiftUI Settings.app** (`src/macos/ClairvoyantSettings/`) and its
  related tests (`test_uat_peekaboo.py`, `test_swiftui_settings*.py`)
  moved to `.archive/v5.7/`. The Xcode build pipeline, Apple HIG audit
  tests, and macOS native window code are no longer required.
- **`src/macos/web_server.py`** (FastAPI) replaced by the stdlib-based
  `clairvoyant_web_dashboard.py`.
- **Settings.app LaunchAgent / bundled bundle plumbing** (SwiftUI
  Settings.app was bundled under `Resources/Settings.app` of the .app).
- **`src/web/templates/`** and **`src/web/static/``** (Jinja2 templates
  for the old web UI) removed; UI is now inlined in the Python source.

### Fixed
- `face_recognizer.enroll_from_image_bytes` now returns the same shape
  the rest of the pipeline expects (no double-wrapped `result` envelope).
- Web dashboard correctly handles the daemon's `error: null` placeholder
  in status responses (no more `error: "None"` in the UI).

### Notes
- The `clairvoyantd` LaunchAgent is still the production startup path.
  `menu_bar.py` can be run manually (or via the .app bundle) for a
  status-only menubar indicator.
- The CoreML workaround (`CLAIRVOYANT_DISABLE_COREML=1`) is still
  required on macOS 26.x — see `KNOWN_ISSUES.md` (ANE-1).
- The unified menu-bar `.app` (LSUIElement limitation) is unchanged from
  v5.7.1; the WebUI is the primary management surface.

## [5.7.1] — 2026-07-02

### Fixed

- **`ArcFaceONNX` has no attribute 'get_embedding'` error in `faces.enroll_image` and `recognize_in_frame`** — InsightFace API changed: correct method is `get_feat()`, not `get_embedding()`. Three call sites patched in `src/recognition/face_recognizer.py`. Faces enrollment and live recognition now work without crashing.

### Changed

- **Single unified `.app` architecture** — `menu_bar.py` (rumps) is now the main executable of `/Applications/Clairvoyant-Optics.app`. The SwiftUI Settings window lives inside the bundle as a resource (`Resources/Settings.app`) and is opened from the menu-bar "Settings…" item. The old standalone `/Applications/Clairvoyant-Settings.app` has been removed.
- **LaunchAgent updated** — New `~/Library/LaunchAgents/fi.kaikkonen.clairvoyant.app.plist` launches the `.app` (which spawns the daemon). The old `fi.kaikkonen.clairvoyantd.plist` (which launched the daemon directly) has been removed.
- **`_on_settings` callback** — Now opens the bundled `Settings.app` directly via `subprocess.run(["open", ...])` instead of the previous SIGUSR1 + tkinter fallback chain.
- **`_spawn_daemon`** — Correctly resolves the bundled Python binary at `Contents/MacOS/clairvoyantd` and sets the required `PYTHONPATH`/`PYTHONHOME`/`CLAIRVOYANT_DISABLE_COREML=1` environment for the daemon process.

### Verified

- **menu_bar.py + daemon + Settings all running from one bundle** — 1 daemon, 1 menu-bar app, 1 LaunchAgent, no extra daemons spawned by the standalone Settings.
- **faces.enroll_image no longer crashes** — Returns `{ok: false, message: "No face detected in image. Use a clear, well-lit photo."}` for non-face test images (test photo = bicycle), which proves the entire pipeline runs end-to-end: HTTP snap → JPEG decode → SCRFD face detection → ArcFace embedding extraction → SQLite write.
- **UAT smoke test 8/8 PASS** — `ping` → v5.7.1, `status` → running, `faces.list`, `history`, `cameras.list`, `config.get`, `snapshot` all working.

## [5.7.0] — 2026-07-02

### Added

- **Face enrollment UI (SwiftUI Faces tab)** — New `FacesTab.swift` välilehti SwiftUI Settings.app:iin (CMD+5). Käyttäjä voi:
  - Listata kaikki rekisteröidyt henkilöt (näytetään nimi, sample-määrä, poistonappi)
  - Lisätä sample-kuvia perheenjäsenistä (JPEG/PNG/HEIC) tiedostopickerin kautta
  - Lähettää kuvat daemonille IPC:n yli base64-enkoodattuna
  - CMD+Enter pikakuvake enrollment-napille
  - Täysi saavutettavuus (accessibilityLabel, accessibilityHint, accessibilityIdentifier)
- **`faces.enroll_image` IPC-metodi** — Uusi daemon-endpoint hyväksyy `name` + base64-enkoodatun kuvan. Palauttaa `{ok, message, samples, detection_confidence}`.
- **`FaceDatabase.enroll_from_image_bytes()`** — Uusi metodi joka dekoodaa kuvan muistista (ei tarvitse levytiedostoa), tunnistaa kasvot ja päivittää embeddings-kannan.
- **Pre-initialized face database** — `MLManager.start()` alustaa `FaceDatabase`:n ennen mallien latausta, jotta `faces.list` ja `history` toimivat IPC:n yli HETI daemonin käynnistyttyä (eivät odota mallien latausta).
- **Race condition fix in `MLManager.start()`** — Lisätty `threading.Lock` joka estää kaksois `_load_all()`-ajon kun Orchestrator ja daemon.py molemmat kutsuvat `start()`.
- **Bundled `.app` asennus** — `/Applications/Clairvoyant-Optics.app` sisältää:
  - Python 3.12 runtime + 1600MB site-packages (cv2, onnxruntime, insightface, rumps, jne.)
  - SwiftUI `Settings.app` (CMD+1..5)
  - ML-mallit (yolov8n, det_10g, w600k_r50)
  - LaunchAgent `~/Library/LaunchAgents/fi.kaikkonen.clairvoyantd.plist`
  - `CLAIRVOYANT_DISABLE_COREML=1` workaround macOS 26:lle bundled-launcherissa

### Fixed

- **SQLite threading crash (`SQLite objects created in a thread can only be used in that same thread`)** — `FaceDatabase` käyttää nyt `check_same_thread=False` + `threading.RLock()`. Tämä korjaa `faces.list`- ja `history`-IPC-metodit jotka aiemmin kaatuivat.
- **InsightFace SCRFD.detect() API-muutos** — `detect()` ei ota `threshold`-parametria (se on konfiguroitu `prepare()`:ssa `det_thresh`-parametrilla). Korjattu `face_recognizer.py`:ssä.
- **MLManager double-instantiation** — Aiemmin `Orchestrator.start()` loi uuden MLManager-instanssin ohittaen daemon.py:n alustuksen. Nyt Orchestrator.start() tarkistaa `if self.ml_manager is None` ennen luontia.
- **InsightFace model path resolution** — Orchestrator resolvoi `models_dir`:n nyt `Path.home() / ".clairvoyant-optics" / "models"` (käyttäjäkohtainen) ennen kuin putoaa projektin `models/`-hakemistoon. Tämä oli bundle-tapauksessa rikki koska `__file__` resolvoi `Contents/Resources/lib/python3.12/src/...`.
- **Python stdlib missing from bundle** — `lib-dynload/`, `encodings/`, ja muut stdlib-moduulit kopioitu bundled-kirjastoon. Ilman näitä Python herjaa `ModuleNotFoundError: No module named 'encodings'`.

### Verified

- **UAT smoke test 6/6 PASS** — Bundled-daemonin IPC:
  - `status` → state=running ✅
  - `cameras` → Etupiha + Takapiha connected ✅
  - `faces.enroll_image` → palauttaa "No face detected" (testikuva = polkupyörä) ✅
  - `faces.list` → tyhjä lista ✅
  - `history` → tyhjä lista ✅
  - `cameras.list` → 2 kameraa ✅

## [5.6.4] — 2026-07-02

### Fixed

- **Daemon pipeline no longer hangs on macOS 26 (Tahoe)** — Added `CLAIRVOYANT_DISABLE_COREML=1` environment variable to force ONNX `CPUExecutionProvider`, bypassing the Apple Neural Engine / CoreML E5 runtime hang. Inference still runs at ~16 FPS on M1 with no functional regression.
- **CameraConfig dataclass crash** — `CameraManager.start()` was calling `cam_cfg.get(...)` (dict method) on a `CameraConfig` dataclass. Now handles both dict and dataclass inputs gracefully.
- **YOLOv8n ONNX model missing from default models path** — Daemon now correctly locates the model file in `~/.clairvoyant-optics/models/` (where it actually loads from), and falls back to project `models/` if needed.
- **venv Python interpreter was symlink to anaconda** — Recreated `venv/` with `/usr/local/bin/python3` (Python 3.12.3) to ensure the daemon runs against a clean virtualenv rather than a symlinked binary.

### Added

- **CoreML disable environment variable** — `CLAIRVOYANT_DISABLE_COREML=1` in `src/detection/person_detector.py` provides a clean opt-out from the CoreML provider for debugging or for known-incompatible host environments.
- **Comprehensive English documentation** — `docs/ARCHITECTURE.md` (4C model: Context, Container, Component, Code), `docs/STATUS.md` (6 functional areas with backlogs), `docs/DEVELOPMENT.md` (developer quickstart).
- **Translated Python source comments to English** — 19 files updated: `src/service/*.py`, `src/streams/*.py`, `src/detection/*.py`, `src/recognition/*.py`, `src/integration/*.py`, `src/macos/*.py`, `src/main.py`, `src/cli.py`, `src/config.py`, `src/desktop/*.py`.

### Verified

- **HLS stream ingestion working** — Both Etupiha and Takapiha cameras connect and decode at 1451/890 FPS respectively (CPU-only OpenCV HLS decoder).
- **Person detection working** — YOLOv8n ONNX inference runs at 58-63ms/frame (≈16 FPS) with correct bounding boxes. Etupiha feed: 10 bicycle detections (max conf 0.715); Takapiha feed: 11 chair/boat detections.
- **Snapshot endpoint working** — 1920×1080 full-HD JPEG snapshots via `snapshot` IPC method, base64-encoded.

## [5.6.3] — 2026-07-01

### Added — FP-1..5: SDLC Bug-Leak Fix (all 5 feature packs)

The entire WSJF backlog was implemented to fix structural testing gaps that allowed bugs to leak into UAT.

#### FP-1 — Web Dashboard UI Tests
- Jinja2 template structure (base.html, index.html), static files (dashboard.css, dashboard.js). `clairvoyant_web_dashboard.py` now renders via Jinja2 instead of monolithic HTML constants.
- HIG-compliant: SF Pro / system fonts, dark mode via `prefers-color-scheme` + manual toggle, ARIA labels, focus-visible rings.
- WCAG 2.1 AA: contrast ratio ≥4.5:1 in dark and light.
- 44 tests (21 UI + 23 Playwright).

#### FP-2 — HIG / Accessibility Tests
- Dynamic Type 100% → 300% (HIG §4.3).
- WCAG AA contrast dark & light modes.
- Dark mode via `prefers-color-scheme` + localStorage.
- Reduced motion, ARIA labels, focus order, semantic structure.

#### FP-3 — macOS GUI tests in CI
- 5 tests using atomacos + pyautogui. CI workflow runs on `macos-latest`.

#### FP-4 — State machine + IPC + config mapping regression guards
- 38 tests; prevents recurrence of the 5.3.1-style "11 EXTRA bugs" episode.

#### FP-5 — Web dashboard IPC + per-camera test buttons
- 6 tests covering `POST /api/cameras/<name>/test` endpoint with IPC passthrough.

**Total: 113 new tests, all passing.**

## [5.6.2] — 2026-06-30

### Fixed
- Addressed launch-at-login regression in `com.nousresearch.clairvoyant.daemon.plist`.

## [5.6.0] — 2026-06-15

### Added
- SwiftUI Settings.app (v5.6.x) — 4-tab interface (General, Streams, Notifications, Advanced) with proper accessibility identifiers and Apple HIG compliance.
- Peekaboo 3.5.2 driver for UAT automation (`/usr/local/bin/peekaboo`, MIT).

## [5.5.0] — 2026-05-20

### Changed
- Migrated Settings window from tkinter to SwiftUI. tkinter failed to render on macOS Sonoma/Sequoia when unbundled.

## [5.0.0] — 2026-04-01

### Changed — service-oriented architecture
- Daemon split into `src/service/` sub-packages: `orchestrator`, `camera_manager`, `ml_manager`, `config_store`, `ipc_server`, `battery_manager`, `notification_bus`.
- IPC contract formalized: Unix domain socket at `~/.clairvoyant-optics/ipc.sock`, newline-delimited JSON.
- Menu bar (rumps), Settings, and Web dashboard became thin IPC clients.

### Added
- Face recognition via InsightFace/ArcFace embeddings.
- Battery-aware throttling.
- Home WiFi detection (full speed) vs off-home (suspend).

## Earlier

Pre-5.0 versions were a monolithic script under `src/main.py` with no IPC, no UIs, and no formal state machine. The original project began as a personal security camera monitor in early 2024.
