# Backlog

Last updated: 2026-07-02

This is the active work backlog for Clairvoyant-Optics. Items are prioritized by **WSJF** (Weighted Shortest Job First) using the formula:

```
WSJF = Business Value / Time-to-Complete
```

Where Business Value is a Fibonacci number 1-13 and Time-to-Complete is the same scale.

## Current Sprint

| ID | Title | Area | BV | TC | WSJF | Owner | Status |
|---|---|---|---|---|---|---|---|
| FIX-SQL1 | Fix SQLite thread-safety in faces.list / history | Backend - Face Gallery | 8 | 3 | 2.67 | @maintainer | Open |
| FIX-ANE1 | Re-enable CoreML provider after Apple E5 stabilizes | Backend - ML | 5 | 8 | 0.63 | @maintainer | Blocked (Apple) |
| FIX-MDL1 | Update YOLOv8n download URL | Backend - ML | 3 | 1 | 3.00 | @maintainer | Open |
| FIX-DAEMON1 | Add single-instance check at daemon startup | Daemon | 5 | 2 | 2.50 | @maintainer | Open |
| DOC-UAT | Document UAT procedure with manual steps | Docs | 5 | 1 | 5.00 | @maintainer | Open |

## Backlog (Not Yet Started)

| ID | Title | Area | BV | TC | WSJF |
|---|---|---|---|---|---|
| FEAT-MQTT-ENH | Add MQTT TLS + device-cert support | Integration | 5 | 8 | 0.63 |
| FEAT-MULTICAM | Parallelize detection across cameras | Backend - Analysis | 5 | 5 | 1.00 |
| FEAT-RTSP | Direct RTSP ingest (no scrypted dependency) | Backend - Streams | 8 | 13 | 0.62 |
| FEAT-ANDROID | iOS companion app (no cloud) | UI | 13 | 13 | 1.00 |
| FEAT-PHOTOS | Apple Photos cross-reference (recognize people in photos) | Backend | 8 | 8 | 1.00 |
| FEAT-RECORD | Motion-triggered video recording | Backend | 5 | 5 | 1.00 |
| FEAT-WEB-MOBILE | Mobile-friendly web dashboard | Web UI | 5 | 3 | 1.67 |
| PERF-ANE | Profile + optimize inference on M2/M3/M4 ANE | Backend - ML | 8 | 8 | 1.00 |

## Recently Completed

| ID | Title | Completed | Notes |
|---|---|---|---|
| FIX-CAMERACFG | CameraConfig object has no attribute 'get' | 2026-07-02 | camera_manager.py now handles both dict and dataclass |
| FIX-VENV | venv symlinked to anaconda Python | 2026-07-02 | Recreated venv with /usr/local/bin/python3 |
| FIX-MODELS | yolov8n.onnx missing from default models path | 2026-07-02 | Copied to ~/.clairvoyant-optics/models/ |
| FIX-COREML | Add CLAIRVOYANT_DISABLE_COREML env var | 2026-07-02 | Workaround for macOS 26 ANE hang |
| DOC-ARCH | Create docs/ARCHITECTURE.md (4C) | 2026-07-02 | docs/ARCHITECTURE.md |
| DOC-STATUS | Create docs/STATUS.md | 2026-07-02 | docs/STATUS.md |
| DOC-DEV | Create docs/DEVELOPMENT.md | 2026-07-02 | docs/DEVELOPMENT.md |
| DOC-EN | Translate Python source comments to English | 2026-07-02 | 19 files |
| FP-1..5 | Implement 113 structural tests | 2026-07-01 | All 113 passing |
| FEAT-SWIFTUI | Migrate Settings from tkinter to SwiftUI | 2026-06-15 | 4-tab interface |

## Status Summary

- **Active bugs:** 2 open (SQLite threading, YOLOv8n URL)
- **Blocked:** 1 (CoreML/ANE — awaiting Apple)
- **Documentation:** Complete for v5.6.4
- **Tests:** 273/281 automated, 3/8 UAT
- **Code health:** All English comments, 4C architecture documented

See [docs/STATUS.md](docs/STATUS.md) for the detailed functional status of all 6 areas.
