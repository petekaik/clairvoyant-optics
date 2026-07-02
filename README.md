# Clairvoyant-Optics

> **Your digital eye for macOS.** A 100% local, Apple Silicon native surveillance and family recognition system. FOSS, no cloud, no telemetry.

[![Version](https://img.shields.io/badge/version-5.6.4-blue.svg)](CHANGELOG.md)
[![Platform](https://img.shields.io/badge/platform-macOS%2026%2B-lightgrey.svg)](#requirements)
[![Architecture](https://img.shields.io/badge/arch-Apple%20Silicon-green.svg)](#requirements)
[![License](https://img.shields.io/badge/license-MIT-orange.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-113%2B%20passing-brightgreen.svg)](TEST_RESULTS.md)

Clairvoyant-Optics monitors IP cameras on your local network, detects people using YOLOv8, recognizes family members using ArcFace embeddings, and dispatches native macOS notifications — all on-device, with no video ever leaving your Mac.

---

## Table of Contents

- [Highlights](#highlights)
- [Demo](#demo)
- [How it Works](#how-it-works)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Architecture](#architecture)
- [Development](#development)
- [Testing](#testing)
- [Project Status](#project-status)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)

---

## Highlights

- **100% local processing** — no cloud, no telemetry, no remote API calls
- **Apple Silicon native** — uses ANE/CPU for ML inference (YOLOv8n + ArcFace)
- **Multiple UIs** — Menu bar (rumps), Apple HIG Settings window (SwiftUI), Web dashboard
- **Service-oriented architecture** — daemon as single source of truth, UIs are thin IPC clients
- **Battery-aware** — automatically suspends on battery, full speed on home WiFi
- **Notifications** — native macOS Notification Center with debounce and DND
- **Test coverage** — 113+ tests including Playwright e2e, AX accessibility, GUI smoke

## Demo

```text
2026-07-02 20:08:00 [clairvoyantd] INFO: State: idle → starting
2026-07-02 20:08:01 [clairvoyantd.cameras] INFO: [Etupiha] HLS stream connected (fps=1451)
2026-07-02 20:08:01 [clairvoyantd.cameras] INFO: [Takapiha] HLS stream connected (fps=890)
2026-07-02 20:08:01 [clairvoyantd.ml] INFO: YOLOv8 person detector loaded
2026-07-02 20:08:01 [clairvoyantd.ml] INFO: InsightFace face recognizer loaded
2026-07-02 20:08:01 [clairvoyantd] INFO: State: starting → running
2026-07-02 20:08:42 [clairvoyantd.detection] INFO: [Etupiha] bicycle detected (conf=0.715)
```

## How it Works

```
┌─────────────┐     HLS      ┌──────────────────┐    IPC    ┌──────────────┐
│  Cameras    │ ────────────▶ │   clairvoyantd   │ ◀───────▶ │  UI Clients  │
│ (RTSP/HLS)  │              │  (background ML) │           │              │
└─────────────┘              └──────────────────┘           └──────────────┘
                                       │                            │
                                       ▼                            ▼
                              ┌──────────────────┐         ┌──────────────┐
                              │ macOS Notif. Ctr │         │ • Menu bar   │
                              └──────────────────┘         │ • Settings   │
                                                           │ • Web UI     │
                                                           └──────────────┘
```

The daemon opens one HLS connection per camera, decodes frames with OpenCV, runs person detection at a configurable interval, and matches faces against a local embedding database. Recognized persons trigger native notifications with configurable sounds and Do-Not-Disturb rules.

## Requirements

| Requirement | Version | Notes |
|---|---|---|
| **macOS** | 14.0 (Sonoma) or newer | 26.x (Tahoe) supported with CPU workaround |
| **CPU** | Apple Silicon (M1/M2/M3/M4) | Intel macs deprecated |
| **Python** | 3.11 or 3.12 | Use system or Homebrew Python |
| **Cameras** | HLS-compatible | Tested with scrypted, mediamtx, Axis, Reolink |
| **Network** | Local LAN | Cameras must be reachable from Mac |
| **Disk** | ~500 MB | Python venv + ONNX models + cache |

## Installation

### Option 1: DMG installer (recommended for end users)

Download the latest release from the [Releases](../../releases) page, mount the DMG, and drag `Clairvoyant-Optics.app` to `/Applications/`.

### Option 2: From source (for developers)

```bash
# Clone
git clone https://github.com/YOUR_USERNAME/clairvoyant-optics.git
cd clairvoyant-optics

# Create venv
/usr/local/bin/python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt

# Optional: copy ONNX models to expected location
cp -r models/* ~/.clairvoyant-optics/models/

# Run the daemon
./venv/bin/python src/service/daemon.py
```

> **macOS 26.x (Tahoe) note:** The current daemon hangs when initializing the CoreML execution provider due to an Apple E5 runtime issue. To run on Tahoe, set the `CLAIRVOYANT_DISABLE_COREML=1` environment variable. See [KNOWN_ISSUES.md](KNOWN_ISSUES.md) for details.

### Option 3: Docker (experimental)

```bash
cd docker
docker compose up -d
```

> ⚠️ Docker is not the primary deployment target — the daemon is designed for native macOS operation. Docker is provided for headless testing only.

## Configuration

The daemon reads `~/.clairvoyant-optics/config.yaml`. Edit it via the Settings.app UI or directly:

```yaml
general:
  log_level: INFO
  launch_at_login: true

cameras:
  - name: FrontYard
    stream_url: http://192.168.1.20:8888/frontyard/index.m3u8
    snap_url: https://192.168.1.131/snap.jpeg
    enabled: true
  - name: BackYard
    stream_url: http://192.168.1.20:8888/backyard/index.m3u8
    snap_url: https://192.168.1.125/snap.jpeg
    enabled: true

detection:
  person_confidence: 0.5
  face_confidence: 0.7
  recognition_threshold: 0.6
  frame_interval: 5
  debounce_seconds: 30

notifications:
  enabled: true
  notify_on_family: true
  notify_on_unknown: true
  sound_family: pop
  sound_alert: alarm

battery:
  home_ssids: [YourHomeWiFi]
  suspend_on_battery: true
```

Send `SIGHUP` to the daemon to reload config without restart:
```bash
pkill -HUP -f 'src/service/daemon.py'
```

## Architecture

Clairvoyant-Optics follows a **4C model** (Context, Container, Component, Code). Full details in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**At a glance:**

- **Service layer:** `clairvoyantd` background process (single source of truth)
- **IPC:** Unix domain socket at `~/.clairvoyant-optics/ipc.sock` (JSON-RPC)
- **UI clients:** Menu bar (rumps), Settings (SwiftUI), Web dashboard (stdlib HTTP)
- **ML pipeline:** YOLOv8n person detection + InsightFace/ArcFace recognition
- **Camera I/O:** OpenCV HLS decoder, per-camera threads, frame buffer

```
src/
├── service/          # Daemon + sub-components
│   ├── daemon.py
│   ├── orchestrator.py
│   ├── camera_manager.py
│   ├── ml_manager.py
│   ├── config_store.py
│   ├── ipc_server.py
│   ├── battery_manager.py
│   └── notification_bus.py
├── streams/          # HLS decoder
│   └── hls_reader.py
├── detection/        # YOLOv8
│   └── person_detector.py
├── recognition/      # ArcFace
│   └── face_recognizer.py
├── desktop/          # UI clients
│   ├── menu_bar.py
│   ├── clairvoyant_web_dashboard.py
│   └── ipc_client.py
├── macos/            # macOS-specific integrations
│   ├── notifier.py
│   ├── battery_optimizer.py
│   └── ...
└── macos/ClairvoyantSettings/   # SwiftUI Settings.app
    └── Sources/ClairvoyantSettings/
```

## Development

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for the developer guide.

Quick start:

```bash
# Activate venv
source venv/bin/activate

# Run daemon (with CPU workaround on macOS 26)
CLAIRVOYANT_DISABLE_COREML=1 python src/service/daemon.py

# Run a single test
pytest tests/test_state_and_config.py -v

# Run the full test suite
./scripts/ci-smoke-test.sh
```

## Testing

| Test suite | Count | Purpose |
|---|---|---|
| `test_state_and_config.py` | 38 | State machine, config mapping regression guards |
| `test_web_dashboard_*` | 50 | Web UI (Playwright e2e + IPC + UI) |
| `test_swiftui_*` | 30 | Settings.app SwiftUI behaviour |
| `test_macos_gui_*` | 12 | macOS GUI smoke + usability |
| `test_streams_comprehensive.py` | 14 | HLS stream parsing, error handling |
| `test_notifications_comprehensive.py` | 8 | Notification dispatch, debounce |
| `test_hig_accessibility.py` | 8 | HIG compliance, Dynamic Type, WCAG |
| **Total** | **160+** | All passing on macOS 14+ (113 FP-1..5 + others) |

Manual UAT procedures are documented in [UAT.md](UAT.md).

## Project Status

Current functional status of all six core areas — see [docs/STATUS.md](docs/STATUS.md) for the detailed backlog.

| Area | Status |
|---|---|
| **Backend: video stream intake** | ✅ Working (HLS via OpenCV, CPU) |
| **Backend: video stream analysis** | ✅ Working (YOLOv8 person detection, ~16 FPS CPU) |
| **Backend: face recognition gallery** | ⚠️ Partial (model loads, IPC reads broken — SQLite threading) |
| **Web UI** | ✅ Working (FastAPI + Jinja2, Playwright e2e pass) |
| **Settings.app (SwiftUI)** | ✅ Working (4 tabs, accessibility verified) |
| **macOS launch daemon** | ⚠️ Partial (LaunchAgent loads daemon; ANE hang workaround needed) |

## Troubleshooting

### "No displays available" / screen recording permissions

Grant Screen Recording and Accessibility permissions to `Clairvoyant-Optics.app` in **System Settings → Privacy & Security**.

### "Connection refused" on IPC socket

Ensure the daemon is running:
```bash
pgrep -fl 'src/service/daemon.py'
```

If not present, start it manually:
```bash
CLAIRVOYANT_DISABLE_COREML=1 venv/bin/python src/service/daemon.py
```

### Daemon hangs on macOS 26

This is a known issue with the CoreML execution provider on Apple Silicon with macOS 26.5.1. See [KNOWN_ISSUES.md](KNOWN_ISSUES.md#51-macos-26-tahoe-ane-hang) for the workaround and timeline.

### Models not found

The daemon expects ONNX models in `~/.clairvoyant-optics/models/` (not the project directory). To populate from the project:
```bash
cp models/*.onnx ~/.clairvoyant-optics/models/
```

## Contributing

This is a single-maintainer project. Issues and pull requests are welcome, but expect slow turnaround. For substantial changes, please open an issue first to discuss the design.

Code style:
- Python: PEP 8, type hints, docstrings in English
- Swift: SwiftUI conventions, accessibility identifiers on all interactive elements
- Commits: Conventional Commits style, mention affected component (`daemon:`, `web:`, `settings:`)

## License

MIT — see [LICENSE](LICENSE).

---

*Built with care in Finland 🇫🇮 — Test, then trust.*
