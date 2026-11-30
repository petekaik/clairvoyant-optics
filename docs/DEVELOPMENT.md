# Development Guide

Quickstart for working on Clairvoyant-Optics. Last updated: 2026-07-02.

## Table of Contents

- [Prerequisites](#prerequisites)
- [Initial Setup](#initial-setup)
- [Running the Daemon](#running-the-daemon)
- [Running Tests](#running-tests)
- [Building the macOS Bundle](#building-the-macos-bundle)
- [Common Tasks](#common-tasks)
- [Debugging](#debugging)
- [Performance Profiling](#performance-profiling)
- [Release Process](#release-process)
- [Style Guide](#style-guide)

---

## Prerequisites

| Tool | Version | Purpose |
|---|---|---|
| **macOS** | 14.0+ | Primary platform |
| **Xcode CLI Tools** | latest | Swift compilation, build tools |
| **Python** | 3.12.x | Recommended (3.11 also works) |
| **Homebrew** | latest | For installing system deps |
| **Git** | 2.30+ | Version control |
| **Pyenv** (optional) | latest | Python version management |

Verify your environment:

```bash
sw_vers          # macOS version
xcode-select -p  # Xcode CLI tools path
python3 --version
git --version
```

## Initial Setup

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/clairvoyant-optics.git
cd clairvoyant-optics
```

### 2. Create a clean Python virtualenv

⚠️ **Do not use `pip` directly.** The venv ships with pip pointing at a symlink target. Use `python -m pip`:

```bash
/usr/local/bin/python3 -m venv venv
./venv/bin/python -m pip install --upgrade pip
./venv/bin/python -m pip install -r requirements.txt
```

Verify the venv is not a symlink:

```bash
readlink -f venv/bin/python
# Should be: /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12
# NOT: /opt/anaconda3/bin/python3.11 (which would indicate a broken venv)
```

### 3. Set up ONNX models

```bash
mkdir -p ~/.clairvoyant-optics/models
cp models/yolov8n.onnx ~/.clairvoyant-optics/models/
cp models/det_10g.onnx ~/.clairvoyant-optics/models/
cp models/w600k_r50.onnx ~/.clairvoyant-optics/models/
```

### 4. Verify the install

```bash
./venv/bin/python -c "
import cv2, onnxruntime, ultralytics, insightface
print('cv2:', cv2.__version__)
print('onnxruntime:', onnxruntime.__version__)
print('ultralytics:', ultralytics.__version__)
"
```

Expected output:
```
cv2: 4.11.0
onnxruntime: 1.27.0
ultralytics: 8.4.84
```

## Running the Daemon

### Development (source tree)

```bash
# On macOS 26+ (Tahoe) — required until Apple fixes E5 runtime
CLAIRVOYANT_DISABLE_COREML=1 ./venv/bin/python src/service/daemon.py

# On macOS 14-15 — CoreML works
./venv/bin/python src/service/daemon.py
```

### Production (bundled app)

```bash
open /Applications/Clairvoyant-Optics.app
# Daemon auto-starts via bundled LaunchAgent
```

### Background mode (for testing)

```bash
CLAIRVOYANT_DISABLE_COREML=1 ./venv/bin/python src/service/daemon.py > /tmp/daemon.log 2>&1 &
```

### Verify it's running

```bash
pgrep -fl 'src/service/daemon.py'
ls -la ~/.clairvoyant-optics/ipc.sock
tail -5 ~/.clairvoyant-optics/clairvoyantd.log
```

### Test IPC connectivity

```bash
# Using netcat
echo '{"id":1,"method":"status","params":{}}' | nc -U ~/.clairvoyant-optics/ipc.sock

# Using Python
python3 -c "
import socket, json
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect('os.path.expanduser("~/.clairvoyant-optics")/ipc.sock')
s.sendall(b'{\"id\":1,\"method\":\"ping\",\"params\":{}}\n')
print(s.recv(4096).decode())
"
```

## Running Tests

### All tests

```bash
./scripts/ci-smoke-test.sh
```

### A single test file

```bash
./venv/bin/python -m pytest tests/test_state_and_config.py -v
```

### A specific test

```bash
./venv/bin/python -m pytest tests/test_web_dashboard_e2e.py::test_dashboard_loads -v
```

### UAT (requires GUI focus)

```bash
./venv/bin/python -m pytest tests/test_uat_peekaboo.py -v
```

### With coverage

```bash
./venv/bin/python -m pytest tests/ --cov=src --cov-report=html
open htmlcov/index.html
```

## Building the macOS Bundle

### Settings.app (SwiftUI)

```bash
cd src/macos/ClairvoyantSettings
./build-app.sh
# Output: .build/arm64-apple-macosx/release/ClairvoyantSettings.app

# Install
cp -R .build/arm64-apple-macosx/release/ClairvoyantSettings.app /Applications/
```

### Main bundle (Clairvoyant-Optics.app)

```bash
python setup.py bdist_dmg
# Output: dist/Clairvoyant-Optics.dmg
```

The DMG contains the full app bundle with:
- `Clairvoyant-Optics.app` (rumps menu bar)
- `Settings.app` (bundled SwiftUI)
- Python runtime + dependencies
- ONNX models

## Common Tasks

### Add a new IPC method

1. Add a method to `src/service/daemon.py` (`_build_ipc_methods`)
2. Register it in the returned dict
3. Test it via the IPC socket
4. Add a test in `tests/test_state_and_config.py` (or appropriate file)
5. Update `docs/ARCHITECTURE.md` IPC API section

### Add a new camera

Either:
- Edit `~/.clairvoyant-optics/config.yaml` directly and `pkill -HUP -f daemon.py`
- Or use the Settings.app Streams tab

Example config addition:
```yaml
cameras:
  - name: Garage
    stream_url: http://192.0.2.50:8888/garage/index.m3u8
    snap_url: https://192.0.2.50/snap.jpeg
    enabled: true
```

### Enroll a new face

```bash
# Capture snapshots from a specific camera
./venv/bin/python src/main.py --enroll "John Doe" photos/john/

# Or via IPC
echo '{"id":1,"method":"faces.enroll","params":{"name":"John Doe","camera":"Etupiha"}}' \
  | nc -U ~/.clairvoyant-optics/ipc.sock
```

### Reload configuration

Send SIGHUP — daemon re-reads `config.yaml` without restart:

```bash
pkill -HUP -f 'src/service/daemon.py'
```

## Debugging

### Enable debug logging

Edit `~/.clairvoyant-optics/config.yaml`:
```yaml
general:
  log_level: DEBUG
```

Then `pkill -HUP -f daemon.py`.

### Inspect daemon state

```bash
echo '{"id":1,"method":"status","params":{}}' | nc -U ~/.clairvoyant-optics/ipc.sock | python3 -m json.tool
```

### Sample a frame from a camera

```bash
echo '{"id":1,"method":"snapshot","params":{"camera":"Etupiha"}}' \
  | nc -U ~/.clairvoyant-optics/ipc.sock \
  | python3 -c "import sys, json, base64; d = json.load(sys.stdin); open('/tmp/test.jpg', 'wb').write(base64.b64decode(d['result']['snapshot']))"
```

### Test ONNX model directly

```bash
./venv/bin/python -c "
import cv2, numpy as np, onnxruntime as ort
model = ort.InferenceSession('~/.clairvoyant-optics/models/yolov8n.onnx', providers=['CPUExecutionProvider'])
print('Providers:', model.get_providers())
img = cv2.imread('/tmp/test.jpg')
resized = cv2.resize(img, (640, 640)).astype(np.float32) / 255.0
tensor = np.transpose(resized, (2, 0, 1))[None, ...]
output = model.run(None, {model.get_inputs()[0].name: tensor})
print('Output shape:', output[0].shape)
"
```

### Daemon stack trace

If the daemon is hung but responding to `kill -SIGUSR1 <pid>`:
```bash
kill -SIGUSR1 $(pgrep -f 'src/service/daemon.py')
# Daemon dumps Python stacks to its log
```

## Performance Profiling

### Profile inference

```python
import cProfile, pstats
import onnxruntime as ort

sess = ort.InferenceSession('~/.clairvoyant-optics/models/yolov8n.onnx', providers=['CPUExecutionProvider'])

profiler = cProfile.Profile()
profiler.enable()
for _ in range(100):
    sess.run(None, {'images': dummy_input})
profiler.disable()

stats = pstats.Stats(profiler)
stats.sort_stats('cumulative').print_stats(20)
```

### Profile HLS decode

```python
import cProfile, time
import cv2

cap = cv2.VideoCapture('http://192.0.2.20:8888/etupiha/index.m3u8')
t0 = time.time()
n = 0
while time.time() - t0 < 5:
    ret, frame = cap.read()
    if ret: n += 1
print(f'{n/5:.0f} FPS over 5 seconds')
```

## Release Process

1. Update version in `src/service/daemon.py` and `src/version.py`
2. Add a new entry to `CHANGELOG.md` following the [Keep a Changelog](https://keepachangelog.com) format
3. Update `BACKLOG.md` "Recently Completed" section
4. Run the full test suite: `./scripts/ci-smoke-test.sh`
5. Build the DMG: `python setup.py bdist_dmg`
6. Tag the release: `git tag -a v5.x.x -m "Release 5.x.x"`
7. Push: `git push origin v5.x.x`
8. The `.github/workflows/release.yml` workflow will build and publish the DMG
9. Update `docs/STATUS.md` with the new version

## Style Guide

### Python

- **PEP 8** with `line-length: 100` (configured in `pyproject.toml`)
- **Type hints** for all public APIs
- **Docstrings** in English, Google style
- **Logging** via the `logging` module (not `print`)
- **Imports** sorted: stdlib → third-party → local (use `isort`)

Example:
```python
"""Module-level docstring in English."""
import json
import logging
from typing import Optional

logger = logging.getLogger(__name__)


def parse_config(path: str) -> Optional[dict]:
    """Load and parse a configuration file.
    
    Args:
        path: Filesystem path to the config file.
    
    Returns:
        Parsed config dict, or None if the file does not exist.
    """
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        logger.warning("Config not found: %s", path)
        return None
```

### Swift

- **SwiftUI** idioms; avoid UIKit where SwiftUI works
- **Accessibility** identifiers on all interactive elements
- **MARK comments** for section dividers
- **English** comments and identifiers

Example:
```swift
struct StreamsTab: View {
    // MARK: - Properties
    @State private var cameras: [CameraConfig] = []
    @ObservedObject var store: ConfigStore
    
    // MARK: - Body
    var body: some View {
        List(cameras) { camera in
            HStack {
                Text(camera.name)
                    .accessibilityLabel("Camera name: \(camera.name)")
                Spacer()
                Toggle("", isOn: .constant(camera.enabled))
                    .accessibilityIdentifier("camera-toggle-\(camera.name)")
            }
        }
    }
}
```

### Git commits

Use [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <short description>

[body]

[footer]
```

Types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`
Scopes: `daemon`, `web`, `settings`, `streams`, `detection`, `recognition`, `docs`

Examples:
```
fix(daemon): handle CameraConfig dataclass in CameraManager.start()
docs: translate Python source comments to English
feat(ml): add CLAIRVOYANT_DISABLE_COREML environment variable
test(state): add regression guards for config mapping
```

---

## See Also

- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — 4C model
- [docs/STATUS.md](STATUS.md) — functional area status
- [CHANGELOG.md](../CHANGELOG.md) — release history
- [KNOWN_ISSUES.md](../KNOWN_ISSUES.md) — current blockers
- [TEST_RESULTS.md](../TEST_RESULTS.md) — test coverage
- [BACKLOG.md](../BACKLOG.md) — WSJF-prioritized work
