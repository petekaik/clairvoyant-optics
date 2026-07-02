# Clairvoyant-Optics — Architecture (4C Model)

> **Your digital eye for macOS** — 100% local, Apple Silicon native, FOSS surveillance and family recognition system.

This document describes the architecture of Clairvoyant-Optics v5.6.x using the **4C model** (Context, Container, Component, Code) at increasing levels of detail.

---

## 1. Context (System Level)

**What does the system do?** Clairvoyant-Optics monitors RTSP/HLS IP cameras on a local network, detects people and known family members using on-device ML, and sends native macOS notifications — all without any cloud dependency.

### Domain

- **In scope:** Local camera feed intake, person detection, face recognition, notification dispatch, configuration management
- **Out of scope:** Cloud analytics, video recording, multi-tenant deployments, web-accessible streams

### Actors

| Actor | Role |
|---|---|
| **Homeowner (Pomo)** | Operator — configures cameras, enrolls family members, reviews notifications |
| **Family members** | Subjects of recognition — appear in feeds, may be enrolled into face DB |
| **Cameras (Etupiha, Takapiha)** | HLS/RTSP stream sources on the local network |
| **macOS Sequoia 26.x** | Host operating system — provides notification, energy, and launch services |
| **Apple Neural Engine (ANE)** | Hardware acceleration target for ML inference (currently disabled, see §5) |

### Constraints

- **100% local processing** — no video leaves the device
- **FOSS only** — MIT/Apache licenses, no proprietary SDKs
- **Apple Silicon native** — primary target, Intel deprecated
- **Low latency** — notifications should arrive within ~1 second of detection
- **Power-efficient** — must not drain laptop battery (battery-aware throttling)

### System Context Diagram

```
┌─────────────────────────────────────────────────────┐
│                    Local Network                    │
│                                                     │
│   [Camera: Etupiha] ─┐                              │
│                       ├── HLS streams ──┐           │
│   [Camera: Takapiha] ─┘                │           │
│                                        ▼           │
│                       ┌──────────────────────────┐ │
│                       │   clairvoyantd (daemon)  │ │
│                       │   ┌──────────────────┐  │ │
│                       │   │  ML pipeline     │  │ │
│                       │   │  (YOLOv8+ArcFace)│  │ │
│                       │   └──────────────────┘  │ │
│                       │   ┌──────────────────┐  │ │
│                       │   │  State machine   │  │ │
│                       │   │  + IPC server    │  │ │
│                       │   └──────────────────┘  │ │
│                       └──────────────────────────┘ │
│                                │                    │
│              Unix domain socket  │                   │
│              (~/.clairvoyant-    │                   │
│               optics/ipc.sock)   │                   │
│                                ▼                    │
│       ┌─────────────────────────────────────┐       │
│       │  Client processes (Apple Silicon)   │       │
│       │  • menu_bar.py (rumps)              │       │
│       │  • Settings.app (SwiftUI)           │       │
│       │  • clairvoyant_web_dashboard.py    │       │
│       └─────────────────────────────────────┘       │
└─────────────────────────────────────────────────────┘
                          │
                          ▼
                  macOS Notification Center
```

---

## 2. Container (Service / Process Level)

**How is the system deployed?** As multiple cooperating OS processes communicating over a Unix domain socket.

### Process Topology

| Process | Binary / Bundle | Role | Lifecycle |
|---|---|---|---|
| **clairvoyantd** | `venv/bin/python src/service/daemon.py` | Background ML service | LaunchAgent at boot |
| **Menu Bar** | `dist/Clairvoyant-Optics.app` (rumps) | macOS menu bar UI | User launches on demand |
| **Settings.app** | `dist/Clairvoyant-Optics.app/Contents/Resources/Settings.app` (SwiftUI) | Apple HIG settings window | Spawned by menu bar |
| **Web Dashboard** | `clairvoyant_web_dashboard.py` | HTTP UI at `127.0.0.1:8765` | Spawned by daemon on demand |
| **App bundle daemon** | `dist/Clairvoyant-Optics.app/Contents/MacOS/python` | Bundled service variant | Bundled LaunchAgent |

### Inter-Process Communication

- **Channel:** Unix domain socket at `~/.clairvoyant-optics/ipc.sock`
- **Wire format:** Newline-delimited JSON (JSON-RPC 2.0 style)
- **Direction:** Bidirectional; daemon accepts commands, clients receive event pushes
- **Authorization:** `chmod 0600` on socket — owner-only
- **Examples:** `{"method": "start", "params": {}}` → `{"result": {"started": true}}`

### External Endpoints

| Endpoint | Purpose | Auth |
|---|---|---|
| `http://192.168.1.20:8888/<name>/index.m3u8` | HLS streams from scrypted/mediamtx | Network-local |
| `https://<camera-ip>/snap.jpeg` | On-demand snapshot endpoint | Self-signed cert, network-local |
| `http://127.0.0.1:8765/` | Web dashboard (optional) | Localhost only |

### Boot Sequence

1. macOS launches LaunchAgent `com.nousresearch.clairvoyant.daemon.plist`
2. Daemon binds IPC socket, initializes ConfigStore, registers signal handlers
3. MLManager spawns background thread to load ONNX models
4. BatteryManager starts monitoring AC/battery state
5. Orchestrator transitions `idle → ready`, awaits IPC commands
6. Menu bar app (when launched) connects to socket and queries state

### Deployment Modes

| Mode | Use Case | Command |
|---|---|---|
| **Dev** | Local development | `venv/bin/python src/service/daemon.py` |
| **Dev (CPU-only)** | Workaround for macOS 26 ANE hang | `CLAIRVOYANT_DISABLE_COREML=1 venv/bin/python src/service/daemon.py` |
| **Bundled** | End-user installation | `/Applications/Clairvoyant-Optics.app` |

---

## 3. Component (Module Level)

**How is the daemon organized internally?** Service-oriented, with lazy-initialized sub-components and a central orchestrator.

### Component Diagram

```
                    ┌─────────────────────────────┐
                    │       Orchestrator          │
                    │  (state machine, lifecycle)│
                    └──────────────┬──────────────┘
                                   │ owns/deletes
        ┌──────────────┬───────────┼───────────┬──────────────┐
        ▼              ▼           ▼           ▼              ▼
┌──────────────┐ ┌──────────┐ ┌────────┐ ┌──────────┐ ┌────────────┐
│ConfigStore   │ │ Camera   │ │ ML     │ │ Notif.   │ │ Battery    │
│              │ │ Manager  │ │Manager │ │ Bus      │ │ Manager    │
└──────────────┘ └─────┬────┘ └────┬───┘ └─────┬────┘ └────────────┘
                       │           │          │
                       ▼           ▼          ▼
              ┌─────────────┐ ┌────────┐ ┌──────────────┐
              │ HLS Stream  │ │Person  │ │ macOS        │
              │ Readers     │ │Detector│ │ Notification │
              │ (per camera)│ │ + Face │ │ Center       │
              └─────────────┘ │Recogn. │ └──────────────┘
                             └────────┘
```

### Component Responsibilities

| Component | File | Responsibility |
|---|---|---|
| **Orchestrator** | `src/service/orchestrator.py` | State machine (`idle → starting → running → stopping → error`), pipeline lifecycle |
| **ConfigStore** | `src/service/config_store.py` | YAML config persistence with SIGHUP-reload, dataclass schema |
| **CameraManager** | `src/service/camera_manager.py` | Owns HLS readers, provides snapshots, reports per-camera status |
| **MLManager** | `src/service/ml_manager.py` | Model download/load lifecycle, exposes model status |
| **PersonDetector** | `src/detection/person_detector.py` | YOLOv8n ONNX inference, returns detection list |
| **FaceRecognizer** | `src/recognition/face_recognizer.py` | InsightFace/ArcFace embeddings, enrollment, matching |
| **NotificationBus** | `src/service/notification_bus.py` | macOS notification dispatch with debounce and family rules |
| **BatteryManager** | `src/service/battery_manager.py` | AC/battery state, home WiFi detection, suspends pipeline on battery |
| **IPCServer** | `src/service/ipc_server.py` | Unix socket, JSON-RPC method registry, event push |
| **HLSStreamReader** | `src/streams/hls_reader.py` | OpenCV-based HLS client, frame buffer, reconnect logic |

### State Machine

```
        ┌──────┐
        │ idle │ ◄──────────────────────┐
        └──┬───┘                        │
           │ start()                    │ stop() / error
           ▼                            │
       ┌────────┐                       │
       │starting│                       │
       └───┬────┘                       │
           │ cameras+ml ready           │
           ▼                            │
       ┌────────┐   stop()         ┌────┴───┐
       │running │ ─────────────►   │stopping│
       └───┬────┘                  └────────┘
           │ camera error / fatal
           ▼
       ┌──────┐
       │error │
       └──────┘
```

### Module Boundaries

- **Lazy initialization** — Sub-components (CameraManager, MLManager) are created on first `start()` call, not at daemon boot. This keeps the cold-start path fast and allows IPC commands to be received before ML is ready.
- **Threading model** — One thread per HLS stream reader, one ML load thread, one IPC server thread, one monitor thread. Daemon main thread sleeps in a 1-second loop.
- **Configuration** — Single source of truth: `~/.clairvoyant-optics/config.yaml`. SIGHUP triggers hot reload.

### External Dependencies

| Library | Version | Purpose |
|---|---|---|
| opencv-python | 4.11.x | HLS decoding, frame buffer |
| onnxruntime | 1.27.x | YOLOv8 inference |
| insightface | 0.7.x | ArcFace embeddings |
| ultralytics | 8.4.x | YOLOv8 model utilities |
| PyTorch | 2.12.x | (currently disabled, see §5) |
| rumps | 0.4.x | macOS menu bar |
| FastAPI / Jinja2 | latest | Web dashboard (optional) |

---

## 4. Code (Class / Function Level)

**What are the key interfaces?** Below are the canonical entry points for the most important components.

### `Orchestrator` (`src/service/orchestrator.py`)

```python
class Orchestrator:
    def __init__(self, config_store: ConfigStore) -> None: ...
    def get_status(self) -> dict: ...          # IPC: status
    def start(self) -> dict: ...               # IPC: start — transitions idle→starting
    def stop(self) -> dict: ...                # IPC: stop — graceful shutdown
    def get_camera_snapshot(self, name: str) -> Optional[bytes]: ...
    def on_camera_status(self, name: str, connected: bool, fps: float): ...
    def on_detection(self, camera: str, detections: list[dict]): ...
```

### `HLSStreamReader` (`src/streams/hls_reader.py`)

```python
class HLSStreamReader:
    def __init__(self, stream_url: str, name: str,
                 max_reconnect_attempts: int = 10,
                 reconnect_base_delay: float = 2.0): ...
    def start(self) -> None: ...               # Spawns reader thread
    def stop(self) -> None: ...                # Joins thread, releases capture
    def get_latest_frame(self) -> Optional[tuple]: ...  # Returns (frame, timestamp)
    @property
    def is_connected(self) -> bool: ...
    @property
    def fps(self) -> float: ...
```

### `PersonDetector` (`src/detection/person_detector.py`)

```python
class PersonDetector:
    PERSON_CLASS = 0  # COCO class id

    def __init__(self, model_path: Path, confidence_threshold: float = 0.5): ...
    def detect(self, frame: np.ndarray) -> list[dict]: ...
    # Environment override:
    #   CLAIRVOYANT_DISABLE_COREML=1 → force CPUExecutionProvider
```

### `FaceRecognizer` (`src/recognition/face_recognizer.py`)

```python
class FaceRecognizer:
    def __init__(self, detection_model: Path, recognition_model: Path,
                 db_path: Path): ...
    def enroll_person(self, image_paths: list[Path], name: str) -> int: ...
    def recognize_in_frame(self, frame: np.ndarray,
                           camera_name: str = "") -> list[dict]: ...
    def delete_face(self, name: str) -> bool: ...
```

### IPC API Surface

| Method | Params | Result |
|---|---|---|
| `status` | `{}` | `{state, cameras, active_detections, last_detection, ...}` |
| `start` | `{}` | `{started: true}` |
| `stop` | `{}` | `{stopped: true}` |
| `cameras.list` | `{}` | `{cameras: [{name, stream_url, snap_url, enabled}]}` |
| `cameras.set` | `{cameras: [...]}` | `{ok: true}` |
| `snapshot` | `{camera: str}` | `{snapshot: <base64 jpeg>}` or `{jpeg: <base64>}` |
| `faces.list` | `{}` | `{faces: [...]}` |
| `faces.enroll` | `{name, camera?}` | `{enrolled: true, images_used: int}` |
| `faces.delete` | `{name}` | `{deleted: name}` |
| `history` | `{limit: int}` | `{events: [...]}` |
| `ml.status` | `{}` | `{progress, loaded, models_dir, available}` |
| `test_notify` | `{title, message, sound_key?}` | `{ok: true}` |
| `web_start` / `web_stop` / `web_status` | `{}` | dashboard control |

### Configuration Schema (`config.yaml`)

```yaml
general:
  log_level: INFO|DEBUG
  launch_at_login: true

cameras:
  - name: <str>                  # unique display name
    stream_url: <hls_url>        # HLS playlist URL
    snap_url: <https_url>        # on-demand snapshot URL
    enabled: true|false

detection:
  person_confidence: 0.5         # YOLOv8 threshold
  face_confidence: 0.7
  recognition_threshold: 0.6
  frame_interval: 5              # seconds between inference runs
  debounce_seconds: 30           # suppress duplicate notifications

models:
  dir: models
  yolo: yolov8n.onnx
  face_detection: det_10g.onnx
  face_recognition: w600k_r50.onnx

mqtt:
  enabled: false
  broker: ""
  topic_prefix: clairvoyant

notifications:
  enabled: true
  notify_on_family: true
  notify_on_unknown: true
  sound_family: pop
  sound_alert: alarm
  dnd_start: "22:00"
  dnd_end: "07:00"

battery:
  home_ssids: [<wifi_ssid>]     # trigger full processing when on home WiFi
  suspend_on_battery: true
```

---

## 5. Known Architectural Issues

### 5.1 macOS 26 (Tahoe) ANE Hang

**Symptom:** When `onnxruntime` attempts to initialize the `CoreMLExecutionProvider` on macOS 26.5.1 with Apple Silicon, the daemon hangs indefinitely. The GIL is held during ANE subgraph compilation and never released.

**Root cause:** Apple E5 runtime + onnxruntime 1.27 + ANE compiler do not yet have a stable combination. See [microsoft/onnxruntime#22275](https://github.com/microsoft/onnxruntime/issues/22275) and [pytorch/pytorch#167679](https://github.com/pytorch/pytorch/issues/167679).

**Workaround (current):** Set `CLAIRVOYANT_DISABLE_COREML=1` to force CPU execution. Performance: ~16 FPS inference on M1, sufficient for surveillance use cases.

**Permanent fix (planned):** Downgrade to `onnxruntime<1.25`, `torch==2.5.1`, `ultralytics>=8.4.75` (which includes CoreML `CPU_AND_NE` default). Awaiting Apple stability.

### 5.2 SQLite Thread Safety

**Symptom:** `faces.list` and `history` IPC methods fail with `SQLite objects created in a thread can only be used in that same thread`.

**Root cause:** SQLite connections are created on the orchestrator's main thread, but IPC handler threads attempt to use them.

**Status:** Acknowledged, not yet fixed. Does not block core camera/ML functionality.

### 5.3 Model Download URL Drift

**Symptom:** `https://github.com/ultralytics/assets/releases/download/v8.0.0/yolov8n.onnx` returns 404.

**Root cause:** Ultralytics restructured their asset releases. URL no longer points to a valid file.

**Workaround (current):** Local copies of all three models exist in `~/.clairvoyant-optics/models/` and `models/`. Download is skipped if file exists.

**Permanent fix (planned):** Update `MODEL_URLS` in `src/service/ml_manager.py` to a current URL (e.g., HuggingFace mirror).

---

## 6. Design Principles

1. **Local-first** — No network calls except for HLS/snap endpoints and model download.
2. **Service-oriented** — Daemon is the single source of truth; UI processes are thin clients.
3. **Lazy initialization** — Components are created on demand, not at boot.
4. **Graceful degradation** — If a camera disconnects, others keep working. If ML fails to load, the daemon still starts and accepts commands.
5. **Standard formats** — JSON-RPC over Unix socket, HLS, ONNX, JPEG. Avoids vendor lock-in.
6. **FOSS only** — All dependencies are MIT/Apache. No proprietary SDKs.

---

## 7. Future Directions

- **Direct RTSP support** — Currently we rely on scrypted/mediamtx for HLS. Direct RTSP ingest via FFmpeg would reduce dependencies.
- **GPU acceleration (when stable)** — Re-enable CoreML/ANE when Apple stabilizes E5 runtime.
- **Apple Photos integration** — `osxphotos` is already a dependency; cross-reference detections with the user's photo library.
- **Multi-camera concurrency** — Currently detection runs sequentially per camera. Could be parallelized.
- **Mobile companion** — iOS app that connects to the same IPC socket for remote preview (no cloud).

---

*Last updated: 2026-07-02 — see `docs/STATUS.md` for current functional status of all 6 areas.*
