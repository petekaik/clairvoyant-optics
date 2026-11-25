# Backlog

Last updated: 2026-07-06

This is the active work backlog for Clairvoyant-Optics. Items are prioritized by **WSJF** (Weighted Shortest Job First) using the formula:

```
WSJF = Business Value / Time-to-Complete
```

Where Business Value is a Fibonacci number 1-13 and Time-to-Complete is the same scale.

## Needs Investigation (Read First)

| ID | Title | Area | Status |
|---|---|---|---|
| **INV-ROSETTA** | Apple ends Intel/Rosetta support in future macOS. Our bundle currently relies on the **system** Python 3.12 (`/Library/Frameworks/Python.framework/Versions/3.12`) which is a **universal** (x86_64+arm64) binary running under Rosetta on Apple Silicon. See https://support.apple.com/en-us/102527. Need to: (a) check whether macOS 27+ still ships the universal Python; (b) if not, embed a self-built arm64-only Python in the bundle (~15MB dylib) instead of relying on the system one; (c) verify the `onnxruntime` and `cv2` wheels are arm64-native (or rebuild them from source — they currently come from PyPI as universal wheels). Related to FIX-ANE1 and bundle size (BACKLOG PERF-BUNDLE-SIZE). | Architecture | **Open** |
| **INV-PIPELINE-LAUNCH** | Application doesn't actually start when double-clicked. `open` triggers `Clairvoyant-Optics` (main launcher), which spawns `clairvoyantd` via `nohup`. The `nohup` invocation does NOT inherit the parent's `cd $BUNDLE/Resources`, so the daemon starts with `cwd=/` and Python's source-tree detection misfires on the bundled `numpy/`. Suspected fixes: (a) use a subshell `(cd ... ; nohup ...)` so cwd is preserved; (b) or `setsid`; (c) or strip `conftest.py` from bundled numpy (already done, but didn't help); (d) or embed Python as a fully-bundled framework so we don't share stdlib with the system. | Daemon | **Open — blocks FP-2 release** |
| **INV-BUNDLE-SIZE** | Bundle is 600MB, target 140MB. Currently 402MB site-packages (cv2 98M, scipy 70M, onnxruntime 68M, onnx 67M, numpy 45M) + 198MB models. Need to: (a) move face-recognition models (`w600k_r50.onnx` 166M, `det_10g.onnx` 17M) to first-run download; (b) replace scipy with a thin compatibility shim (insightface uses ~3 functions); (c) switch to `opencv-python-headless` (~50MB saving); (d) consider `numpy` 2.x is no longer smaller — accept 1.26.x; (e) consider embedded Python means we don't need to ship 922MB stdlib. | Build | **Open** |
| **INV-MAIN-LAUNCHER** | `Clairvoyant-Optics` (main launcher) calls `clairvoyantd` AND `webui` separately, but the user expects one click to start the daemon + open browser. Currently: (a) main launcher calls `clairvoyantd` (no web_start), (b) browser opens at port 8765 but web server never started → Connection Refused. Need to: add IPC `web_start` call after spawning daemon. | Daemon | **Open** |
| **INV-LAZY-LOAD** | Bundle is 600MB because we ship all ext libraries + 195MB of ONNX models inside `.app/Contents/Resources/`. **Goal:** ship a ~50MB core installer that downloads ext on first use (like HuggingFace `transformers` + accelerate pattern). **Sub-items:** (a) implement `ModelStore` class with first-run download from insightface mirror + ultralytics GitHub; (b) move `cv2` (97MB), `scipy` (67MB), `onnxruntime` (67MB), `onnx` (36MB incl. 22MB test data — strip!), `PIL` (12MB), `insightface` (1MB) to on-demand pip-install into a venv; (c) drop `onnx/backend/test/*` (22MB) immediately; (d) add `models.prefetch` IPC endpoint + progress bar in WebUI; (e) keep daemon startup <2s even when no models downloaded yet. Network speed: 526MB/s to HF, 980MB/s to GitHub — so 560MB downloads in 1-3s on home broadband. **See docs/LAZY_LOAD_PLAN.md for full analysis.** | Build | **Open** |
| **INV-LANG-SWITCH** | User asked to analyze non-Python language options for potential size/perf wins. Analysis done in docs/LAZY_LOAD_PLAN.md §"Language Alternative Analysis". **Summary:** 5 options evaluated (A: keep Python, B: Swift core + Py ML, C: Rust core + Py ML, D: Go core + Py ML, E: Zig core + Py ML). **Recommendation: Option A (embedded Python + lazy load) first** — gets bundle to 50MB with 0 lines rewritten. **Defer B-E** (Swift/Rust/Go/Zig core rewrites) to a separate milestone only if Rosetta support is killed within 12 months OR if we want to push core below 10MB. The 4-12 week rewrite cost has no immediate user benefit. | Architecture | **Open — Recommendation documented** |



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
