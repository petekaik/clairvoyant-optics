# Known Issues

This document tracks current known issues in Clairvoyant-Optics that need to be addressed.

## Test Coverage Gaps (FP-2..5 backlog)

These were the structural testing gaps identified in the 2026-07-01 audit.
**ALL RESOLVED 2026-07-01** (commits ef76c63 and follow-up):

- **FP-1 — Web Dashboard UI tests** ✅ DONE — 44 tests, Jinja2 templates,
  WCAG AA, dark mode, real browser rendering
- **FP-2 — HIG / accessibility tests** ✅ DONE — 20 tests, Dynamic Type
  100%→300%, WCAG AA contrast dark/light, ARIA, focus, reduced motion
- **FP-3 — macOS GUI tests in CI** ✅ DONE — 5 tests, atomacos+pyautogui,
  CI workflow runs on macos-latest
- **FP-4 — State machine + IPC + config mapping regression guards** ✅ DONE
  — 38 tests, prevents 5.3.1-style "11 EXTRA bugs" recurrence
- **FP-5 — Web dashboard IPC + per-camera test buttons** ✅ DONE — 6 tests,
  POST /api/cameras/<name>/test endpoint with IPC passthrough

**Total: 113 new tests, all passing.**

## Performance Issues

### Slow Startup
- **Problem**: App takes 5-10 seconds to start
- **Impact**: User experience, especially on M1 Macs
- **Possible causes**: 
  - Initial model loading
  - Photos.app permission checks
  - Camera initialization

### High Memory Usage
- **Problem**: Uses 500-800 MB RAM during operation
- **Impact**: Battery drain on laptops
- **Possible causes**:
  - ONNX model loading
  - Multiple camera streams
  - Face database caching

## Face Recognition Issues

### Photos.app Import Failures
- **Problem**: Sometimes fails to import faces from Photos.app
- **Impact**: Users can't automatically sync known faces
- **Possible causes**:
  - iCloud "Optimize Mac Storage" enabled
  - Missing photo permissions
  - osxphotos library compatibility issues

### Face Enrollment Failures
- **Problem**: Camera-based face enrollment sometimes fails
- **Impact**: Users can't add new faces
- **Possible causes**:
  - Camera resolution issues
  - Lighting conditions
  - Face detection model sensitivity

## UI Issues

### Touchpad Scroll Inconsistency
- **Problem**: Scroll behavior varies between devices
- **Impact**: Inconsistent user experience
- **Possible causes**:
  - Different macOS versions
  - Trackpad vs. mouse wheel handling
  - Tkinter version differences

### Settings Window Lag
- **Problem**: UI becomes unresponsive during model downloads
- **Impact**: Poor user experience
- **Possible causes**:
  - Blocking UI thread during downloads
  - Frequent status polling

## Network Issues

### Camera Stream Connection Drops
- **Problem**: Intermittent camera stream disconnections
- **Impact**: Missed detections
- **Possible causes**:
  - Network instability
  - Camera firmware issues
  - WiFi power management

### Self-Signed Certificate Errors
- **Problem**: Camera endpoints with self-signed certs fail
- **Impact**: Can't connect to some cameras
- **Possible causes**:
  - SSL verification too strict
  - Missing certificate handling

## Build/Deployment Issues

### Large DMG Size
- **Problem**: DMG size increased to 19MB after osxphotos addition
- **Impact**: Longer download times
- **Possible causes**:
  - osxphotos library size
  - Bundled dependencies

### Build Script Reliability
- **Problem**: Build scripts sometimes fail on clean machines
- **Impact**: Development friction
- **Possible causes**:
  - Missing system dependencies
  - Path resolution issues

## Platform Compatibility

### macOS Version Support
- **Problem**: Not tested on all macOS versions
- **Impact**: Potential compatibility issues
- **Possible causes**:
  - Different Python versions
  - API changes between macOS versions

## Priority Levels

### High Priority
1. Slow startup
2. Face enrollment failures
3. Camera stream drops

### Medium Priority
1. UI lag during downloads
2. Touchpad scroll issues
3. DMG size

### Low Priority
1. Memory usage optimization
2. Build script reliability
3. macOS version compatibility

## Next Steps

1. Profile startup time to identify bottlenecks
2. Implement async face enrollment
3. Add retry logic for camera connections
4. Optimize build process
5. Test on multiple macOS versions