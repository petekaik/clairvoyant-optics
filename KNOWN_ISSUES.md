# Known Issues

Current known issues in Clairvoyant-Optics that need to be addressed. Some are blockers, some are quality-of-life improvements.

---

## Active Blockers

### ANE-1: CoreML provider hangs on macOS 26.5.1

**Status:** ⚠️ Workaround in place; permanent fix pending Apple E5 stability

**Symptom:** When the daemon initializes the `CoreMLExecutionProvider` on macOS 26.5.1 with Apple Silicon, the GIL is held indefinitely during ANE subgraph compilation. The IPC server accepts connections but never replies. Daemon appears hung.

**Reproduction:**
```bash
unset CLAIRVOYANT_DISABLE_COREML
venv/bin/python src/service/daemon.py
# Daemon logs "Using CoreMLExecutionProvider for ONNX"
# Then hangs after "number of nodes supported by CoreML: 229"
```

**Workaround (current):** Set the environment variable to force CPU execution.
```bash
CLAIRVOYANT_DISABLE_COREML=1 venv/bin/python src/service/daemon.py
```
Performance impact: ~16 FPS inference (vs ~30+ FPS expected on M1 ANE). Acceptable for surveillance use cases.

**Permanent fix (planned):**
1. Downgrade stack to known-stable versions: `onnxruntime<1.25`, `torch==2.5.1`, `ultralytics>=8.4.75`
2. `ultralytics>=8.4.75` defaults CoreML to `CPU_AND_NE` (Neural Engine + CPU fallback) which avoids the crash-prone GPU path.
3. Await Apple E5 runtime stabilization in macOS 26.1+ point releases.

**Tracked upstream issues:**
- [microsoft/onnxruntime#22275](https://github.com/microsoft/onnxruntime/issues/22275) — "ONNXRuntime crashes on macOS 15 when using CoreML"
- [pytorch/pytorch#167679](https://github.com/pytorch/pytorch/issues/167679) — "MPS built but not available on macOS 26 (Tahoe)"

---

### SQL-1: SQLite thread-safety in faces.list and history IPC methods

**Status:** ⚠️ Acknowledged, fix pending

**Symptom:** `faces.list` and `history` IPC methods fail with:
```
SQLite objects created in a thread can only be used in that same thread. The object was
created in thread id X and this is thread id Y.
```

**Root cause:** The `FaceDatabase` SQLite connection is created on the orchestrator's main thread, but the IPC handler thread attempts to use the same connection object.

**Workaround:** None. Methods return -32603 error.

**Fix:**
- Set `check_same_thread=False` on the SQLite connection
- Or: Use a per-thread connection pool
- Or: Use `sqlite3.connect(..., uri=True)` with proper locking primitives

**Affects:** `faces.list`, `history`, possibly `faces.enroll` under load.

**Severity:** Medium — does not block core camera/ML functionality, but breaks face gallery viewing.

---

## Quality Issues

### MDL-1: YOLOv8n download URL returns 404

**Status:** ⚠️ Documented

**Symptom:** Fresh installs of the daemon attempt to download `yolov8n.onnx` from `https://github.com/ultralytics/assets/releases/download/v8.0.0/yolov8n.onnx` and fail with HTTP 404.

**Workaround:** Manual copy of the model file:
```bash
cp models/yolov8n.onnx ~/.clairvoyant-optics/models/
```

**Fix:** Update `MODEL_URLS` in `src/service/ml_manager.py` to a current URL (e.g., HuggingFace mirror or a tagged Ultralytics release).

---

### DAEMON-1: Multiple daemons may run simultaneously

**Status:** ⚠️ Documented

**Symptom:** Two LaunchAgents (`com.nousresearch.clairvoyant.daemon.plist` and `fi.kaikkonen.clairvoyantd.plist`) can both try to start the daemon, leading to socket bind conflicts and process thrashing.

**Workaround:** Only one LaunchAgent should be loaded. The bundled (`fi.kaikkonen.clairvoyantd`) is for the .app install; the dev (`com.nousresearch.clairvoyant.daemon`) is for local source-tree runs.

**Fix:** Add a single-instance check in `daemon.py` startup that fails fast if another daemon is already running.

---

### DAEMON-2: launchctl unload hangs

**Status:** ⚠️ Documented

**Symptom:** Running `launchctl unload ~/Library/LaunchAgents/...plist` hangs for ~30 seconds in some terminal environments.

**Workaround:** Kill the daemon process directly:
```bash
pkill -9 -f 'src/service/daemon.py'
```

**Fix:** Unknown — possibly a launchd bug. Workaround is reliable.

---

## Resolved Issues

### ✓ RES-1: HLS streams did not connect (5.6.3 → 5.6.4)

**Was:** `CameraManager.start()` was failing with `'CameraConfig' object has no attribute 'get'`. Daemon logged "Cameras updated: 2 cameras" but never actually opened a single HLS connection.

**Fixed in 5.6.4:** `src/service/camera_manager.py` now handles both dict and dataclass inputs.

**Verified:** Both cameras connect at 1451/890 FPS HLS decode.

---

### ✓ RES-2: ML models not loaded (5.6.3 → 5.6.4)

**Was:** Daemon never loaded the YOLOv8n model because the model file was missing from `~/.clairvoyant-optics/models/`.

**Fixed in 5.6.4:** Model files copied to the expected location; daemon now logs `YOLOv8 person detector loaded` and `InsightFace face recognizer loaded`.

**Verified:** All 3 models load in <2 seconds after CoreML workaround enabled.

---

### ✓ RES-3: venv pointed at anaconda (5.6.3 → 5.6.4)

**Was:** `venv/bin/python` was a symlink to `/opt/anaconda3/bin/python3.11`. Installing requirements into the venv installed them into the wrong Python's site-packages.

**Fixed in 5.6.4:** Recreated venv with `/usr/local/bin/python3` (Python 3.12.3). Now `venv/bin/python` is a real binary, not a symlink.

---

### INV-ROSETTA: Apple to end Intel/Rosetta support (2026-07-06)

**Source:** https://support.apple.com/en-us/102527

**Impact:** Our bundle relies on the **system** Python 3.12 (`/Library/Frameworks/Python.framework/Versions/3.12`) which is a **universal** (x86_64+arm64) Mach-O binary. On Apple Silicon, this runs under Rosetta (or its replacement). Apple has confirmed Rosetta support will end in a future version of macOS. If/when that happens:
- System Python 3.12 may no longer ship a universal binary (or may be removed)
- The bundle will fail to launch with `Bad CPU type in executable`
- The user sees nothing on double-click

**Action needed:**
1. Check if macOS 27+ still ships the universal Python (TODO)
2. Embed a self-built arm64-only Python framework in the bundle (PyInstaller-style ~15-20MB dylib, only what we actually use)
3. Verify `onnxruntime` and `cv2` wheels are arm64-native (currently universal from PyPI, which is fine on M-series but adds size)
4. Once Python is embedded, stdlib can be trimmed (922MB → ~50MB) which also solves INV-BUNDLE-SIZE

**Workaround today:** Apple has not yet deprecated Rosetta in current macOS 26.x. Bundle continues to work. This is a **future-proofing** task.

**Related:** See `BACKLOG.md` INV-ROSETTA, INV-BUNDLE-SIZE.

---

### ✓ RES-4: FP-1..5 testing gaps (2026-07-01)

**Was:** 113 missing tests across 5 functional areas (web UI, HIG, macOS GUI, state machine, dashboard IPC).

**Fixed:** Implemented 113 new tests, all passing. See CHANGELOG for details.

---

### ✓ RES-5: tkinter settings window broken on macOS Sonoma+ (5.5.0)

**Was:** Settings window failed to render on macOS 14+ due to tkinter rendering issues in unbundled mode.

**Fixed in 5.5.0:** Migrated to SwiftUI-based Settings.app.
