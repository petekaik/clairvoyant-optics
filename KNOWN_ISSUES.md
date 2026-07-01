# Known Issues

This document tracks current known issues in Clairvoyant-Optics that need to be addressed.

## Test Coverage Gaps (FP-2..5 backlog)

These are the structural testing gaps identified in the 2026-07-01 audit.
FP-1 (Web Dashboard UI) is **DONE**. The following remain:

- **FP-2 — HIG / accessibility tests** — Dark mode live-swap -testi, axe-core
  kontrastitarkistus, Dynamic Type -skaalaus, VoiceOver-labelit.
- **FP-3 — macOS GUI -testit CI:hin** — macos-latest runner,
  Settings-ikkunan avaus < 2s -regressio, kaikkien 4 tabin renderöinti.
- **FP-4 — State machine + IPC + config mapping -regressiosuojaus** —
  Property-based testit, state transition -testit, IPC round-trip.
- **FP-5 — Web dashboard real-time stream** — Per-kamera "Test Detection"
  -napin yhdistäminen IPC `ml.test` -metodiin, MJPEG/HLS-overlay.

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