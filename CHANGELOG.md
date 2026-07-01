# Changelog

All notable changes to Clairvoyant-Optics.

## [5.6.3] — 2026-07-01

### Added — FP-1..5: SDLC Bug-Leak Fix (kaikki 5 feature packia)

WSJF-backlogin kaikki 5 feature packia toteutettu. Korjaa rakenteellisen
testauksen puutteet jotka mahdollistivat bugien vuotamisen UAT:hon.

#### FP-1 — Web Dashboard UI Tests
- Jinja2 template-rakenne (base.html, index.html), staattiset tiedostot
  (dashboard.css, dashboard.js). `clairvoyant_web_dashboard.py` renderöi
  Jinja2:lla, ei monoliittisella HTML-vakiolla.
- HIG-yhteensopiva: SF Pro / system-fontit, dark mode `prefers-color-scheme`
  + manuaalinen toggle, ARIA-labelit, focus-visible renkaat.
- WCAG 2.1 AA: kontrastisuhde ≥4.5:1 dark & light.
- 44 testiä (21 UI + 23 Playwright).

#### FP-2 — HIG / Accessibility Tests
- Dynamic Type 100% → 300% (HIG §4.3).
- WCAG AA kontrasti dark & light -moodissa.
- Dark mode `prefers-color-scheme` + localStorage.
- Reduced motion, ARIA-labelit, focus-järjestys, semanttinen rakenne.
- 20 testiä.

#### FP-3 — macOS GUI Tests CI:hin
- Settings-ikkunan avautumisaika, koko, renderöinti, stabiilius.
- atomacos + pyautogui + pyobjc-framework-Quartz.
- CI-workflow: `if: runner.os == 'macOS'`.
- 5 testiä.

#### FP-4 — State machine + Config mapping regressiosuojaus
- State machine -transitiot (idle → starting → running → stopping → idle,
  error recovery).
- `_key_to_section`, `_key_to_ipc_key`, `_settings_key_to_daemon` mapping
  kaikille tunnetuille avaimille.
- Type coercion (home_ssids string↔list, port string↔int).
- Property round-trip testit.
- 38 testiä — estää 5.3.1-tyyppisen "11 EXTRA bugia" -toiston.

#### FP-5 — Web Dashboard IPC + per-camera Test buttons
- POST /api/cameras/<name>/test -endpoint, kutsuu IPC-metodia
  `ml.test_detection` graceful fallbackilla.
- Per-kamera Test-nappi UI:ssa, client-puolinen virheenkäsittely.
- 6 testiä (endpoint, IPC-välitys, UI-napin toiminta Playwrightilla).

### Changed
- `src/desktop/clairvoyant_web_dashboard.py` — Lisätty `do_POST()` per-kamera
  IPC-välitykseen. Path traversal -suojaus staattisille tiedostoille.
- `.github/workflows/build.yml` — Ajaa kaikki 5 feature packin testit
  ennen DMG-buildia.
- `requirements.txt` — Lisätty `jinja2>=3.1.0`.

### Test counts
- **Yhteensä 113 uutta testiä**, kaikki PASS:
  - 21 (FP-1 UI) + 23 (FP-1 Playwright) + 20 (FP-2) + 38 (FP-4) + 6 (FP-5) = 108 pytest
  - 5 macOS-GUI (FP-3)

## [5.6.2] — 2026-05-19

### Fixed

- **Photos.app integration** — Added osxphotos library to app bundle for automatic face import from Photos.app
- **Face enrollment via camera** — Fixed _capture_face to use specified camera or first available camera
- **ML model download** — Fixed HTTPS download issues with SSL context and certifi CA bundle
- **Touchpad scroll** — Fixed Settings window tab scrolling with bind_all and proper delta handling
- **Web server port cleanup** — Improved _web_release_port to properly kill stale web dashboard processes
- **Canvas scrollable height** — Fixed dynamic content height calculation for Settings tabs

### Added

- **osxphotos build integration** — build-dmg.sh now automatically copies osxphotos to app bundle
- **Photos importer** — PhotosImporter class for importing faces from macOS Photos.app
- **Enhanced face enrollment** — Better error handling and camera selection for face capture
- **Version parity** — settings.py, version.py, clairvoyant_web_dashboard.py kaikki 5.6.1.

## [5.6.0] — 2026-05-19

### Added

- **Camera Manager (OpenCV HLS)** — `camera_manager.py` korvattu oikealla toteutuksella. Hoitaa HLSStreamReader-instanssit, snapshotit JPEG:nä, monitoroi kameroita 5s välein.
- **ML Manager (YOLOv8+InsightFace)** — `ml_manager.py` korvattu oikealla toteutuksella. Lazy-load mallit ensimmäisellä pipeline startilla. Taustalataus GitHubista (yolov8n.onnx 6MB, det_10g.onnx 17MB, w600k_r50.onnx 163MB). Latauksen edistyminen raportoitavissa IPC:n kautta.
- **Model download UI** — Uusi Models-tabi Settingsissa: lataustila (Not Downloaded/Downloading X%/Complete/Error), Download/Download All -napit, detection-asetukset (person_confidence, face_confidence, recognition_threshold, frame_interval, debounce_seconds).
- **Face enrollment UI** — Uusi Faces-tabi Settingsissa: rekisteröityjen kasvojen lista (name, camera, samples, last_seen), Delete-nappi, Enroll New Face -lomake (name + Capture).
- **IPC handlerit daemonille** — `ml.status`, `ml.download`, `ml.download_all`, `faces.list`, `faces.enroll`, `faces.delete`.
- **Puuttuvat config-kentät Settings UI:hun** — log_level dropdown, notify_on_family/notify_on_unknown togglet, MQTT-osio (enabled, broker, port, username, password, topic_prefix), Battery-osio (pause_on_battery, pause_when_away, poll_interval).
- **FaceDatabase.delete_face()** — kasvojen poisto tietokannasta.

## [5.5.0] — 2026-05-19

### Fixed

- **API Server status oli aina "Unknown"** — IPC settings ↔ daemon ei toimi luotettavasti eri prosessista. Korjattu: HTTP heartbeat (`GET /api/status`) oikeaan host:porttiin.
- **Start/Stop/Restart -napeilla ei visuaalista palautetta** — Korvattu custom tk.Frame-pohjaisilla Apple HIG -tyylisillä napeilla: hover highlight, active blue flash (200ms), disabled state.
- **BACKLOG.md päivitetty v5.5.0 → Current**

### Changed

- API Server -status nyt http-pohjainen (suora web-pyyntö, ei IPC:tä)
- Settings UI: _build_api_server kokonaan uusiksi — napit, heartbeat, siivottu dead code (_validate_api_settings, _schedule_api_validation)

## [5.4.1] — 2026-05-19

### Fixed
- Web Dashboard ei käynnistynyt DMG:ssä (clairvoyant_web_dashboard.py puuttui bundlesta)
- Settings.app dockissa valkoinen ikoni (CFBundleIconFile + icon.icns kopio)
- API Server -statusindikaattori ja Start/Stop/Restart-napit Settings → Generaliin
- Web-serverin hallinta siirretty daemonille (ei enää menu_bar subprocess)

## [5.4.0] — 2026-05-19

### Added

- **Web Dashboard hot reload** — `clairvoyant_web_dashboard.py main()` lukee nyt `config.yaml`:n web.host, web.port, web.enabled. `menu_bar.py` monitoroi web-config-muutoksia poll-loopissa ja restartaa web-serverin automaattisesti.
- **ConfigStore.on_change callback** — Section-spesifinen callback `set()`-kutsulle. Varmistaa, että daemon ja menu_bar reagoivat web-asetusten muutoksiin.

### Fixed

- **Web Dashboard portti ignoorasi config.yaml:n** — clairvoyant_web_dashboard.py hardkoodasi port 8765. Korjattu: lukee `web.host`/`web.port`/`web.enabled` config.yaml:stä.
- **menu_bar.py ei restartannut web serveriä config-muutoksilla** — Korjattu: poll-loop monitoroi web configia, restartaa prosessin muutoksilla.
- **Web Dashboard ei käynnistynyt (exit ennen serveriä)** — clairvoyant_web_dashboard.py luki `enabled: false` configista → exit heti. Korjattu: enabled hoidetaan menu_bar-tasolla, web_dashboard aina käynnistyy.
- **load_config() ei mäpännyt notification-kenttiä oikein** — Daemonin `dnd_start`/`dnd_end`/`sound_family`/`sound_alert` jäivät mappautumatta settings UI:n `notification_*`-avaimille. Korjattu: silmukan sisäinen reverse-map notification-sektiolle.
- **DND-time entry puuttui validointi** — Nyt `_labeled_time_entry` hh:mm-regexillä (punainen reunus virheellä), auto-save FocusOut/Return kuten muissa syöttökentissä.
- **_labeled_entry duplikaatti poistettu** — Korvattu `_labeled_time_entry`:llä, vanha `_labeled_entry`-metodi poistettu.

## [5.3.2] — 2026-05-19

### Fixed (UAT v5.3.1 — 4 uutta bugia)

- **Settings - Sounds eivät vaihdu:** `daemon.test_notify()` luki kovakoodatun `sound name "default"`. Korjattu: lukee `config_store.config.notifications.sound_family`/`sound_alert` konfiguraatiosta.
- **Settings - DND YAML formaatti:** `dnd_end: 06:00` ilman hipsuja → YAML 1.1 parsii sexagesimaalilukuna. Korjattu: custom PyYAML representer string-kvotoinnille.
- **Settings - Home WiFi UX:** SSID-syöttö vaati tab-navigoinnin tallentaakseen. Korjattu: list-view (Listbox + Add/Delete + Enter binding), kuten kamerafeedeissä.
- **Settings - API Server config:** Daemon ei reagoinut web-asetusten muutoksiin. Korjattu: `ConfigStore.on_change()` callback-mekanismi.

### Infra

- **ConfigStore:** `on_change(section, callback)` — section-spesifiset callbackit set()-kutsulle
- **ConfigStore._persist():** YAML string representer kvotoi arvot joissa kaksoispiste (välttää YAML 1.1 sexagesimaaliparsinnan)

### Tests

- **24 unit testiä** mappingille (test_config_mapping.py)
- **9 uutta integraatiotestiä** (test_config_integration.py): YAML round-trip, DND kvotointi, on_change callbacks, daemon.test_notify sound config
- Kaikki 33 testiä PASS

## [5.3.1] — 2026-05-18

### Fixed

- **EXTRA HAVAINNOT (11 bugs) massiivinen korjaus** — Settings.py config mapping korjattu kattavasti:

  **Config section mapping (8/11 bugs):** `_key_to_ipc_key()` korvattu explicit mappingilla (ei enää prefix-strippausta, joka tuotti vääriä IPC-avaimia). `_key_to_section()` sai puuttuvat mappingsit (`api_host`/`api_port` → `web`). `save_key()` fallback kirjoittaa nyt section-aware YAMLia (ei enää YAML-juureen). `load_config()` käyttää `_daemon_to_settings_value()` reverse-mappausta.

  **Konfiguraation type coercion:** `home_ssids` konvertoidaan automaattisesti string↔list (UI: comma-separated → daemon: list[str]). `api_port` string↔int. Kaikki notifikaatio-togglejen ja DND-aikojen arvot tallentuvat oikeaan `notifications:`-sectioniin.

  **Duplikaattiprosessi (1 bug):** `_manage_launch_agent()` käyttää nyt `python daemon.py` eikä `Clairvoyant-Optics --daemon`, joten Launch at Login -togglaus ei enää käynnistä toista menu bar -prosessia.

  **UI-puutteet (2 bugia):** Lisätty "Enable API Server" toggle General → API Server -osioon (vastaa `web.enabled` config.yaml:ssa). Settings.app dock-ikoni kopioidaan oikein buildissa.

  **Uusi test framework:** `tests/test_config_mapping.py` — 24 yksikkötestiä, jotka testaavat key mappingin, IPC → YAML fallbackin, type coercionin ja defaults-consistencyn ilman daemon- tai GUI-riippuvuuksia.

- **ResourceWarning korjaus** — `_load_yaml()` ja `_save_yaml()` sulkevat nyt tiedostot oikein (with statement).

### Fixed

- **Auto-Update / Error Reporting config persistence (EXTRA)** — `auto_update` and `error_reporting` toggles in Advanced tab now correctly map to the `telemetry` section instead of `advanced`. Previously, toggling these created orphan keys at the YAML root level and the values were lost on app restart. Fix: `_key_to_section()` in `settings.py` maps `auto_update`/`error_reporting` → `"telemetry"` (matches `TelemetryConfig` dataclass in `config_store.py`), and `load_config()` now reads the `telemetry` section during IPC config retrieval.

## [5.2.0] — 2026-05-17

### Added

- **Test Notification/Alert buttons** — Advanced tab: "Test Notification" (blue) and "Test Alert" (red) buttons. Sends real macOS notifications via IPC daemon (`test_notify` RPC method) with fallback to `osascript`.
- **LaunchAgent plist management** — Launch at Login toggle now automatically creates/removes `~/Library/LaunchAgents/fi.kaikkonen.clairvoyantd.plist` and loads/unloads it via `launchctl`. No manual terminal steps needed (fixes TC-07, TC-17).

### Fixed

- **API Host/Port persistence (TC-08)** — `load_config()` now reads `web` and `battery` sections from IPC daemon response. `web.host` → `api_host`, `web.port` → `api_port` flattening with section prefix support.
- **settings.py `BUNDLE_DIR` / `BUNDLE_CONTENTS`** — Added path constants for bundle-aware LaunchAgent plist generation.

### Architecture — v5.2 IPC method

- **`test_notify` IPC method** — Daemon-side handler sends macOS notification via `osascript`, returns `{ok: true/false}`. Settings UI calls this when daemon is reachable.

## [5.1.0] — 2026-05-15

### Architecture (v5 — service-oriented)

- **IPC-based three-layer architecture** — daemon (clairvoyantd), desktop (menu bar + settings + web dashboard), service stubs (camera_manager, ml_manager, notification_bus)
- Unix domain socket communication at `~/.clairvoyant-optics/ipc.sock`
- Config store with YAML persistence + SIGHUP reload
- State machine orchestrator (idle → starting → running → stopping)

### Added

- **Apple HIG settings window** — toolbar-based tab layout (macOS System Settings style), SF fonts, full dark mode support
- **`_mac_button()` helper** — tk.Label-based buttons that respect macOS dark mode (tk.Button ignores `bg` on macOS)
- **`_force_tk_dark_mode()`** — `::tk::unsupported::MacWindowStyle appearance dark` for correct Tk dark rendering
- **Dark mode detection** — `plistlib` reads `.GlobalProperties.plist` directly (Strategy 0)
- **API Host/Port configuration** — General tab: Host + Port Entry fields with 800ms debounce hot reload, automatic socket bind validation with green/red status feedback
- **Launch at Login toggle** — General tab, persisted via IPC
- **Settings.app wrapper** — standalone `.app` bundle that launches settings window, visible in Dock
- **Settings window hotkeys** — ⌘S (Settings), ⌘, (Settings), ⌘Q (Quit)

### Fixed

- **macOS Sequoia render delay (B6)** — `update_idletasks()` + `update()` across all three render paths (`__init__`, `_rebuild_ui()`, `_show_content()`) to force immediate paint through WindowServer
- **Thread-safe dark mode (B5)** — `NSDistributedNotificationCenter` observer runs in background thread → `self._root.after(0, _do_theme_changed)` for Tk thread-safety
- **Camera persistence (B7)** — section name mismatch (`"streams"` vs `"cameras"`), daemon special-case handler for `list[CameraConfig]` data
- **Settings red close button** — `_on_close()` always calls `_quit()`, never `withdraw()`
- **tk.Button contrast** in dark mode → replaced with `_mac_button()` throughout
- **`home_ssids` section mapping** — `_key_to_section()` mapped `home_ssids` to `"advanced"` but daemon expects `"battery"` → fixed to `"battery"` (matches `BatteryConfig`), verified IPC roundtrip
- **API hot reload** — "Apply & Test" button replaced with `trace_add("write")` + 800ms debounce, validation fires automatically on keystroke

### Changed

- **Settings tabs reduced to 4** — General, Streams, Notifications, Advanced (Behavior tab removed: Start Minimized, Close to Menu, Confirm Quit removed)
- **Launch at Login moved** from Behavior → General tab
- **`NSRequiresAquaSystemAppearance=False`** in Info.plist for native window chrome dark mode

### Known Issues (Backlog)

- Live dark mode update (no-restart theme switch) — thread-safety partial fix, full fix deferred

## [2.2.0] — 2026-05-10

### Added
- **Error reporting to GitHub Issues** — `src/macos/error_reporter.py`: catches unhandled exceptions, deduplicates them, and auto-creates GitHub Issues with stack trace, system info, and redacted environment variables. Install with `install_error_reporter()` in main entry point.
- **Auto-DevOps loop** — `scripts/devops-loop.py`: scheduled via Hermes cron, monitors GitHub CI status, detects unpushed commits, and reports on build health. Foundation for autonomous CI/CD self-healing.

### Fixed
- **Build pipeline** — `pyproject.toml` had wrong backend (`setuptools.backends._legacy:_Backend` → `setuptools.build_meta`), causing `pip install -e .` to fail and CI to crash with exit code 2.
- **CI workflow** — removed `brew install create-dmg` dependency (unreliable on GitHub Actions runners), switched to built-in `hdiutil`. Added `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24=true` to resolve Node.js 20 deprecation warnings.
- **`setup.py`** — removed `sqlite3` from packages list (stdlib, not a pip package); fixed iconfile handling for absent `icon.icns`.

## [2.1.0] — 2026-05-10

### Added
- **Test buttons in web dashboard** — per-camera "Test Family" and "Test Alert" buttons that fire real macOS notifications with a live camera snapshot.
- **`.dmg` packaging pipeline** — `setup.py` (py2app), `scripts/build-dmg.sh`, and GitHub Actions CI (`.github/workflows/build.yml`). Every push builds a self-contained `.app` bundle and `.dmg` installer.
- **Auto-update system** — `src/macos/updater.py` checks GitHub Releases, downloads and installs new versions. "Check for Updates..." menu item in the menubar.
- **Version tracking** — `src/version.py` as single source of truth for version across build, update, and release tooling.

### Fixed
- Menubar app now includes "Check for Updates..." item with full callback wiring (was added to declaration but missing from menu list and callback registration in v2.0.0).

## [2.0.0] — 2026-05-10

### Added
- **macOS Photos.app integration** — import face galleries directly from Photos.app via `osxphotos`. Zero manual photo copying. All 10 persons detected on first test.
- **Native macOS notifications** — `MacNotifier` using `macos-notifications` (pure Python). Family members get a subtle notification, strangers trigger an alert sound. DND window support.
- **Menubar application** — `rumps`-based status bar app with live pipeline status, pause/resume toggle, and dashboard link.
- **Web dashboard** — FastAPI server at `localhost:8765` with REST API for status, cameras, enrolled faces, detection history, and live snapshots.
- **Full CLI** — `clairvoyant start|enroll|import-from-photos|list-faces|serve` commands via `src/cli.py`.
- **Optional Home Assistant** — MQTT integration remains but is now optional. Pipeline runs fully standalone when no `MQTT_BROKER` is configured.
- **`pyproject.toml`** — package metadata and `clairvoyant` entry point for `pip install -e .`.

### Changed
- Pipeline output: MQTT-first → notification-first. MQTT only activates when `MQTT_BROKER` is set in `.env`.
- Configuration: added `NOTIFICATION_SOUND_*`, `NOTIFICATION_DND_*`, `WEB_UI_*` env vars.
- `.gitignore`: added `data/` for runtime SQLite database.

### Known Limitations
- Photos.app iCloud optimization (`ismissing=True`) blocks face import for most users. Manual enrollment or downloading originals required.
- Snap JPEG endpoints with self-signed certs require `verify=False`.

## [1.0.0] — 2026-05-08

### Added
- Initial release: HLS stream ingestion, YOLOv8n person detection, InsightFace/ArcFace face recognition, MQTT→Home Assistant integration.
- Model download script (`download_models.py`) with SourceForge fallback.
- Docker support for containerized deployment.
- Face enrollment from local photo directories.
