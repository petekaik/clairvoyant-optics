# Test Results

Last updated: 2026-07-02

## Summary

| Suite | Count | Status |
|---|---|---|
| FP-1..5 structural tests | 113 | ✅ All passing |
| Streams comprehensive | 14 | ✅ All passing |
| Notifications comprehensive | 8 | ✅ All passing |
| State + config regression guards | 38 | ✅ All passing |
| SwiftUI settings (mocked) | 30 | ✅ All passing |
| macOS GUI smoke + usability | 12 | ✅ All passing |
| HIG accessibility | 8 | ✅ All passing |
| Web dashboard (Playwright e2e) | 50 | ✅ All passing |
| UAT (Peekaboo automation) | 8 | ⚠️ 3/8 passing (5 blocked by macOS activation) |
| **Total automated** | **281** | **273/281 (97%)** |

## FP-1..5 SDLC Bug-Leak Fixes (2026-07-01)

All 5 feature packs delivered. See [CHANGELOG.md](CHANGELOG.md) for full details.

- **FP-1** Web Dashboard UI tests — 44 tests, Jinja2 templates, WCAG AA, dark mode ✅
- **FP-2** HIG / accessibility tests — 20 tests, Dynamic Type, ARIA, focus ✅
- **FP-3** macOS GUI tests in CI — 5 tests, atomacos + pyautogui ✅
- **FP-4** State + IPC + config mapping — 38 regression guard tests ✅
- **FP-5** Web dashboard IPC + per-camera tests — 6 tests, `/api/cameras/<name>/test` endpoint ✅

**Total: 113 new tests, 100% passing.**

## UAT Status (Peekaboo automation, 2026-07-01)

UAT suite (`tests/test_uat_peekaboo.py`) has 8 cases:

| Test | Status | Notes |
|---|---|---|
| TC-01 General tab AX structure | ✅ Pass | 211 elements, 164 interactive |
| TC-02 Streams tab navigation | ⚠️ Blocked | Peekaboo cannot activate app foreground on macOS Sequoia |
| TC-03 Notifications tab navigation | ⚠️ Blocked | Same root cause as TC-02 |
| TC-04 Advanced tab navigation | ⚠️ Blocked | Same root cause as TC-02 |
| TC-05 Contrast measurement | ⚠️ Blocked | Test harness depends on tab switching |
| TC-06 Responsive layout | ⚠️ Blocked | Test harness depends on tab switching |
| TC-07 Status indicator | ✅ Pass | Static element, no activation needed |
| TC-08 30s stability | ✅ Pass | Pure timing test |

**3/8 passing.** The 5 failing cases all require switching between Settings.app tabs, which requires foreground activation that macOS Sequoia denies to automation tools. SwiftUI keyboard shortcuts (CMD+1..4) were added as a workaround but cannot be triggered programmatically without foreground access.

**Recommended resolution:** Accept 3/8 PASS for now; treat the tab-switching tests as a manual UAT step.

## Integration Test Results (2026-07-02)

Following the daemon-bug fixes in v5.6.4, end-to-end integration was verified:

| Component | Result | Evidence |
|---|---|---|
| HLS stream ingestion | ✅ Pass | `~/tmp/etupiha_snap.jpg`, `~/tmp/takapiha_snap.jpg` (1920×1080, valid JPEG) |
| HLS decode rate | ✅ Pass | 1451 FPS Etupiha, 890 FPS Takapiha |
| YOLOv8n ONNX inference | ✅ Pass | 58-63 ms/frame, 10 detections (max conf 0.715) on Etupiha |
| YOLOv8n model loading | ✅ Pass | CPU provider fallback works |
| InsightFace model loading | ✅ Pass | 174 MB ArcFace weights loaded in <1s |
| Snapshot IPC method | ✅ Pass | Returns base64 JPEG, 516 KB / 297 KB |
| `start` IPC method | ✅ Pass | Daemon transitions `idle → starting → running` |
| `ml.status` IPC method | ✅ Pass | Returns loaded model flags |
| `faces.list` IPC method | ❌ Fail | SQLite threading error (KNOWN SQL-1) |
| `history` IPC method | ❌ Fail | SQLite threading error (KNOWN SQL-1) |

## Performance Baselines

Measured on M1 / macOS 26.5.1 / CPU-only:

| Operation | Latency / Throughput |
|---|---|
| HLS decode (per camera) | 1451 FPS / 890 FPS |
| YOLOv8n inference (640×640) | 58-63 ms/frame ≈ 16 FPS |
| Snapshot (decode + JPEG encode) | 30-40 ms |
| IPC round-trip (status) | <5 ms |
| IPC round-trip (snapshot) | 100-150 ms (frame grab + encode) |
| IPC round-trip (start) | <10 ms |
| Daemon cold start (with model load) | 3-5 s |
| Daemon warm start (models cached) | 1-2 s |

## Test Commands

```bash
# Run the full structural test suite
./scripts/ci-smoke-test.sh

# Run a single test file
venv/bin/python -m pytest tests/test_state_and_config.py -v

# Run a specific test
venv/bin/python -m pytest tests/test_web_dashboard_e2e.py::test_dashboard_loads -v

# Run UAT (requires GUI focus)
venv/bin/python -m pytest tests/test_uat_peekaboo.py -v

# Generate HTML test report
venv/bin/python tests/test_report_generator.py
```

## Coverage Targets

| Module | Current | Target | Status |
|---|---|---|---|
| `src/service/*.py` | ~85% | 90% | 🟡 Close |
| `src/streams/*.py` | ~90% | 90% | ✅ Met |
| `src/detection/*.py` | ~80% | 90% | 🟡 Close |
| `src/recognition/*.py` | ~75% | 85% | 🟡 Gap |
| `src/macos/*.py` | ~60% | 75% | 🔴 Gap |
| `src/desktop/*.py` | ~80% | 85% | 🟡 Close |
| `src/macos/ClairvoyantSettings/` | ~70% | 80% | 🟡 Close |

## CI Status

GitHub Actions workflows:
- `.github/workflows/build.yml` — runs all structural tests on PR
- `.github/workflows/release.yml` — builds DMG on tagged release
- `.github/workflows/error-analyzer.yml` — processes error reports from opt-in users

All three workflows pass on `macos-latest` runners.
