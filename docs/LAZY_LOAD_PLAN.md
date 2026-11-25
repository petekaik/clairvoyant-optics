# Lazy Load + Language Analysis

**Date:** 2026-07-06
**Author:** Digital Lieutenant
**Status:** Open — needs decision

## Problem

Current bundle is 600MB. Goal is to ship a small installer that fetches
heavy dependencies on first use, like Hugging Face Transformers does with
`transformers` + `accelerate` + model weights.

## Current Size Breakdown (measured 2026-07-06)

```
CORE  (~ 1.3 MB):
  src/*.py (Python source)                   1.26 MB

PYTHON RUNTIME  (NOT bundled — uses system):
  /Library/Frameworks/Python.framework  ~922 MB (universal, includes stdlib)

EXT-LIBRARIES (bundled, 363 MB net of test cruft):
  cv2 (opencv)                                97.4 MB
  onnxruntime                                 67.3 MB
  scipy                                       67.0 MB
  numpy                                       43.1 MB
  onnx                                        36.3 MB  ← 21.8 MB are test ONNX files (60% waste)
  PIL (pillow)                                12.5 MB
  PyObjC (objc, Quartz, AppKit, Foundation)  13.2 MB
  osxphotos                                    3.8 MB
  ml_dtypes                                    3.6 MB
  insightface                                  1.3 MB
  others (yaml, bitarray, mpl_toolkits...)     2.4 MB

EXT-MODELS (bundled, 195 MB):
  w600k_r50.onnx  (ArcFace embeddings)       166.0 MB
  det_10g.onnx    (SCRFD face detection)      16.0 MB
  yolov8n.onnx    (person detection)          12.0 MB
```

Total bundle: **600 MB** (deps 405 + models 195).
Download speed: 526 MB/s to HuggingFace, 980 MB/s to GitHub.

## The Rosettta Problem (see INV-ROSETTA in BACKLOG.md)

We do NOT bundle Python. We use the system `/Library/Frameworks/Python.framework/Versions/3.12` — a **universal** Mach-O binary (x86_64+arm64). On Apple Silicon this runs under Rosetta. When Apple ends Rosetta support, bundle breaks with `Bad CPU type in executable`.

## Lazy Load Plan (Python stays)

Move everything EXT off the install payload. On first use of each
capability, download what is needed.

```
INSTALL PAKETTI   (target: ~50 MB):
  • /Applications/Clairvoyant-Optics.app skeleton + Info.plist + icon
  • launcher/Clairvoyant-Optics  (compiled Mach-O wrapper, 34 KB)
  • Resources/Python/             (UPOTETTU Python 3.12, arm64-only, ~15 MB)
  • Resources/stdlib/            (truncated stdlib, only ipc+http+json+sqlite+threading, ~30 MB)
  • Resources/src/                (the 1.3 MB Python core code)
  • Resources/Models/             (EMPTY — populated on first use)
  • Resources/.ext/               (EMPTY — populated on first use)
  • Resources/bin/curl            (system curl, ~200 KB)

ON FIRST FACE-RECOGNITION USE (~560 MB total):
  1. Download w600k_r50.onnx (166 MB) and det_10g.onnx (16 MB) from
     insightface buffalo_l mirror → ~/.clairvoyant-optics/models/
  2. pip install insightface + onnxruntime + onnx + scipy + opencv-python-headless
     into a venv inside the bundle (or user-side)
  3. Show "Downloading face recognition model (~180 MB)..." spinner

ON FIRST PERSON-DETECTION USE:
  1. Download yolov8n.onnx (12 MB) from ultralytics assets
  2. pip install ultralytics + onnxruntime
  3. Show "Downloading person detection model..." spinner
```

### Pros (status quo stays)
- No rewrite of 9643 lines of working Python
- All existing tests (37+19) stay valid
- MLManager already has lazy model loading — extend the pattern to packages
- Insightface already ships its own download manager (`root='~/.insightface'`)

### Cons
- First-use experience is slow (1–3 min on a slow link)
- Pip dependency on package servers at first use
- Network firewall issues on locked-down corporate Macs
- The "we don't bundle Python" Rosetta problem is NOT solved — we still
  need to embed Python eventually

## Language Alternative Analysis

What if we stop using Python for the **core** and only use it for the
ML ext (which is genuinely 99% NumPy/ONNX code)?

### Option A — Keep Python, embed it (RECOMMENDED — minimum churn)

```
Embedded Python framework (PyInstaller-style or python-build-standalone)
  → ~30 MB
Truncated stdlib (only what we need)
  → ~10 MB
src/ core
  → ~1.3 MB
Launcher (Swift binary)
  → ~5 MB
─────────────────
TOTAL: ~46 MB
```

This is essentially the existing architecture but with Python embedded
and stdlib truncated. Minimal code changes. The lazy-load of ext
libraries + models is a separate, additive change.

### Option B — Swift/SwiftUI core + Python ML subprocess

```
Core: SwiftUI menu bar + daemon in Swift
  → 5 MB binary + 1 MB resources
ML: Python subprocess called over stdin/stdout
  → loaded on first use, ~200 MB
─────────────────
TOTAL: ~10 MB core, + 200 MB ext on demand
```

Pros:
- Solves INV-ROSETTA completely (no Python in core)
- Smaller core, no Rosetta, no launchctl weirdness
- Apple-native look, Handoff, menu bar done right
- Use CoreML/Apple Vision for face detection (replaces insightface, det_10g)
- Use Vision framework's `VNDetectFaceRectanglesRequest` for free
- For ArcFace, ship a custom CoreML .mlmodel (166MB → 30MB, ANE-accelerated)
- For YOLOv8, convert to CoreML (12MB → 4MB, ANE)

Cons:
- Rewrite 9643 lines of Python → Swift (weeks of work)
- Split process model (Swift ↔ Python IPC for ML)
- Two languages to maintain, two test stacks
- onnxruntime ↔ CoreML conversion of all models is non-trivial
- ArcFace CoreML port has 0.05% accuracy loss vs ONNX (negligible)
- Some Python libs (paho-mqtt, scrypted-discovery) have no Swift equivalent

Estimated effort: 4-6 weeks of solid work.

### Option C — Rust core + Python ML subprocess

```
Core: Rust daemon + Tauri/Slint GUI
  → 4 MB binary
ML: Python subprocess
  → loaded on first use
```

Pros:
- Solves INV-ROSETTA
- Better perf than Swift for daemon (50k events/sec vs Swift ~30k)
- Single statically-linked binary, no PyInstaller drama
- cross-platform (Linux/Windows later if needed)
- tokio async is gold standard

Cons:
- Rewrite all of src/ in Rust (longer than Swift, less ecosystem)
- No first-class macOS UI integration (Tauri works but is 2nd-class)
- Cold start <5ms (nice)
- Most ML libs have Rust bindings but they're crusty (tch, ort, ndarray)

Estimated effort: 8-12 weeks.

### Option D — Go core + Python ML subprocess

```
Core: Go daemon + Wails or fyne GUI
  → 8 MB binary
ML: Python subprocess
  → loaded on first use
```

Pros:
- Single statically-linked binary (no libc weirdness on macOS 27+)
- Simpler than Rust, faster compile
- Good macOS support via cgo + osascript
- Wails uses WebView (saves 5-10MB vs Electron)

Cons:
- GC pauses in tight loops (face-recognition embedding loop)
- macOS GUI integrations via Objective-C bridge — clunky
- No ARC, manual retain/release

Estimated effort: 6-8 weeks.

### Option E — Zig core + Python ML subprocess

```
Core: Zig daemon
  → 2 MB binary (smallest of all)
ML: Python subprocess
  → loaded on first use
```

Pros:
- Smallest binary, fastest cold start
- comptime + cross-compile is incredible
- No hidden control flow (no GC, no async runtime, no vtable)

Cons:
- Rewrite ALL of src/ in Zig (steepest curve)
- macOS framework bindings via Objective-C — manual and tedious
- Tiny ecosystem, no GUI library that doesn't suck on macOS
- No SwiftUI equivalent, would use AppKit via objc

Estimated effort: 10-14 weeks.

## Cost/Benefit Summary

| Option | Core size | Rewrite effort | Time-to-140MB | Pros | Cons |
|---|---|---|---|---|---|
| **A: Embedded Python + lazy** | 50 MB | 0 lines | 1 week | No rewrite, test suite intact | Still depends on Python interpreter (Rosetta issue not fully solved if Python isn't embedded as arm64-only) |
| **B: Swift core + Py ML** | 10 MB | 9643 LOC | 4-6 weeks | Best macOS UX, no Rosetta, Apple Vision | Big rewrite, model conversion work |
| **C: Rust core + Py ML** | 4 MB | 9643 LOC | 8-12 weeks | Best perf, cross-platform | UI is 2nd-class, longest rewrite |
| **D: Go core + Py ML** | 8 MB | 9643 LOC | 6-8 weeks | Simpler than Rust | GC pauses, clunky macOS |
| **E: Zig core + Py ML** | 2 MB | 9643 LOC | 10-14 weeks | Smallest, fastest | Steepest curve, no GUI ecosystem |

## Recommendation

**Start with Option A** (embedded Python + lazy load) — it gets us
under 150 MB without rewriting anything, and unblocks the bundle
size goal immediately. The Rosetta issue is solved by using
`python-build-standalone` (arm64-only) or building Python from source
with `--enable-universalsdk` + `--with-arch=arm64`.

**Defer language switch** (B/C/D/E) to a separate milestone, and only
do it if:
- Rosetta support is killed within 12 months
- The Python ML stack becomes unsustainable (it isn't yet)
- We want a faster cold start or smaller binary for distribution

For 2026 the 50 MB core + 560 MB lazy-fetched is a perfectly good
product. The cost of a Swift rewrite is 4-6 weeks of pure risk with
no immediate user-facing benefit.

## Immediate Next Steps (Option A)

1. **Strip onnx test data** (22 MB savings, no code change)
2. **Use opencv-python-headless** (97 MB → 47 MB savings)
3. **Bundle python-build-standalone arm64** (~25 MB)
4. **Implement ModelStore class** with first-run download
5. **Add IPC `models.prefetch` endpoint** for the WebUI to trigger
6. **Show progress bar in menu bar app** during first-use downloads
7. **Move scrypted-discovery to a separate optional pip extra** (`pip install clairvoyant-optics[scrypted]`)
