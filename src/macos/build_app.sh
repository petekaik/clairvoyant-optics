#!/usr/bin/env bash
# Build a standalone /Applications/Clairvoyant-Optics.app bundle.
#
# Uses the system Python 3.12 installation at
# /Library/Frameworks/Python.framework/Versions/3.12/ for the runtime
# (stdlib + interpreter). This avoids shipping a 1.2 GB Python stdlib.
# Only the project src/ tree and venv site-packages need to be bundled.
#
# Idempotent — safe to re-run after a code change.

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
APP="/Applications/Clairvoyant-Optics.app"
VENV="$PROJECT_ROOT/venv"
SYSTEM_PY="/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12"
CONFIG_DIR="$HOME/.clairvoyant-optics"

# Read version from src/version.py
VERSION=$(python3 -c "
import re
with open('$PROJECT_ROOT/src/version.py') as f:
    m = re.search(r'VERSION\s*=\s*[\"\']([^\"\'\']+)[\"\']', f.read())
print(m.group(1) if m else '')
")
if [ -z "$VERSION" ]; then
  echo "ERROR: cannot read VERSION from src/version.py" >&2
  exit 1
fi
BUNDLE_VER="$(echo "$VERSION" | tr -d '.')"
echo "==> Building Clairvoyant-Optics.app v$VERSION  (CFBundleVersion=$BUNDLE_VER)"

# ── 0. Sanity checks ───────────────────────────────────────────────────
if [ ! -d "$VENV" ]; then
  echo "ERROR: venv not found at $VENV" >&2
  exit 1
fi
if [ ! -x "$SYSTEM_PY" ]; then
  echo "ERROR: system python not found at $SYSTEM_PY" >&2
  exit 1
fi
SP_SRC="$VENV/lib/python3.12/site-packages"
if [ ! -d "$SP_SRC" ]; then
  echo "ERROR: site-packages not found at $SP_SRC" >&2
  exit 1
fi

# ── 1. Remove old bundle ───────────────────────────────────────────────
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

# ── 2. Info.plist ──────────────────────────────────────────────────────
cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key>
  <string>Clairvoyant-Optics</string>
  <key>CFBundleIdentifier</key>
  <string>fi.kaikkonen.clairvoyant-optics</string>
  <key>CFBundleName</key>
  <string>Clairvoyant-Optics</string>
  <key>CFBundleDisplayName</key>
  <string>Clairvoyant-Optics</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleVersion</key>
  <string>$BUNDLE_VER</string>
  <key>CFBundleShortVersionString</key>
  <string>$VERSION</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>CFBundleIconName</key>
  <string>AppIcon</string>
  <key>LSMinimumSystemVersion</key>
  <string>13.0</string>
  <key>LSUIElement</key>
  <true/>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSAppleEventsUsageDescription</key>
  <string>Clairvoyant-Optics needs to display camera notifications.</string>
  <key>NSCameraUsageDescription</key>
  <string>Clairvoyant-Optics accesses your IP cameras on the local network.</string>
  <key>NSLocalNetworkUsageDescription</key>
  <string>Clairvoyant-Optics needs to access your IP cameras on the local network.</string>
  <key>NSUserNotificationAlertStyle</key>
  <string>alert</string>
</dict>
</plist>
EOF
echo "==> Wrote Info.plist (v$VERSION)"

# ── 3. PkgInfo ─────────────────────────────────────────────────────────
printf "APPL????" > "$APP/Contents/PkgInfo"

# ── 4. site-packages (only this needs to be bundled — system Python has the stdlib) ──
echo "==> Copying site-packages from venv..."
SP_DST="$APP/Contents/Resources/lib/python3.12/site-packages"
mkdir -p "$SP_DST"
rsync -a --exclude='__pycache__' --exclude='*.pyc' --exclude='*.so.cache' \
  "$SP_SRC/" "$SP_DST/"

echo "    site-packages: $(du -sh "$SP_DST" | cut -f1)"

# ── 5. src/ tree ───────────────────────────────────────────────────────
echo "==> Copying src/ tree into site-packages..."
mkdir -p "$SP_DST/src"
rsync -a --exclude='__pycache__' --exclude='*.pyc' \
  "$PROJECT_ROOT/src/" "$SP_DST/src/"

# ── 6. ML models (user's home dir is preferred; bundle is fallback) ───
if [ -d "$CONFIG_DIR/models" ]; then
  echo "==> Using user models from $CONFIG_DIR/models"
  mkdir -p "$APP/Contents/Resources/Models"
  rsync -a "$CONFIG_DIR/models/" "$APP/Contents/Resources/Models/"
else
  echo "==> No user models; copying from project models/ if present"
  mkdir -p "$APP/Contents/Resources/Models"
  [ -f "$PROJECT_ROOT/models/yolov8n.onnx" ] && cp "$PROJECT_ROOT/models/yolov8n.onnx" "$APP/Contents/Resources/Models/"
fi

# ── 7. Assets (icons for menu bar) ─────────────────────────────────────
echo "==> Copying assets..."
mkdir -p "$APP/Contents/Resources/assets"
for f in eye.png eye_22.png eye_44.png eye_88.png icon.icns; do
  if [ -f "$PROJECT_ROOT/assets/$f" ]; then
    cp "$PROJECT_ROOT/assets/$f" "$APP/Contents/Resources/assets/"
  fi
done
if [ -f "$APP/Contents/Resources/assets/icon.icns" ]; then
  cp "$APP/Contents/Resources/assets/icon.icns" "$APP/Contents/Resources/AppIcon.icns"
fi

# ── 8. Launchers ───────────────────────────────────────────────────────
# All launchers use the system Python 3.12 with PYTHONPATH pointing
# at the bundled site-packages.
PYTHON_PATH="$SP_DST"
DAEMON_SCRIPT="src/service/daemon.py"
MENU_SCRIPT="src/desktop/menu_bar.py"
WEB_SCRIPT="src/desktop/clairvoyant_web_dashboard.py"

echo "==> Writing launchers..."

# clairvoyantd: starts the daemon, sets env, detaches from app
cat > "$APP/Contents/MacOS/clairvoyantd" <<LAUNCHER_EOF
#!/bin/bash
# Clairvoyant-Optics daemon launcher
set -e
BUNDLE="\$(cd "\$(dirname "\${BASH_SOURCE[0]}")/.." && pwd)"
PY_SP="\$BUNDLE/Resources/lib/python3.12/site-packages"
export PYTHONPATH="\$PY_SP:\${PYTHONPATH:-}"
export CLAIRVOYANT_DISABLE_COREML=1
# Write pidfile so we can stop the daemon later
mkdir -p "\$HOME/.clairvoyant-optics"
nohup "$SYSTEM_PY" "\$PY_SP/$DAEMON_SCRIPT" \\
  >/tmp/clairvoyantd.out 2>&1 &
echo \$! > "\$HOME/.clairvoyant-optics/daemon.pid"
LAUNCHER_EOF
chmod +x "$APP/Contents/MacOS/clairvoyantd"

# menu_bar: optional menubar UI
cat > "$APP/Contents/MacOS/menu_bar" <<LAUNCHER_EOF
#!/bin/bash
# Clairvoyant-Optics menu bar launcher
set -e
BUNDLE="\$(cd "\$(dirname "\${BASH_SOURCE[0]}")/.." && pwd)"
PY_SP="\$BUNDLE/Resources/lib/python3.12/site-packages"
export PYTHONPATH="\$PY_SP:\${PYTHONPATH:-}"
export CLAIRVOYANT_DISABLE_COREML=1
exec "$SYSTEM_PY" "\$PY_SP/$MENU_SCRIPT"
LAUNCHER_EOF
chmod +x "$APP/Contents/MacOS/menu_bar"

# webui: standalone web server launcher (bypasses daemon)
cat > "$APP/Contents/MacOS/webui" <<LAUNCHER_EOF
#!/bin/bash
# Clairvoyant-Optics web UI launcher (requires running daemon)
set -e
BUNDLE="\$(cd "\$(dirname "\${BASH_SOURCE[0]}")/.." && pwd)"
PY_SP="\$BUNDLE/Resources/lib/python3.12/site-packages"
export PYTHONPATH="\$PY_SP:\${PYTHONPATH:-}"
exec "$SYSTEM_PY" "\$PY_SP/$WEB_SCRIPT"
LAUNCHER_EOF
chmod +x "$APP/Contents/MacOS/webui"

# Main wrapper: starts the daemon and opens the WebUI in the default
# browser. Suitable for double-clicking the .app or for `open ...app`.
cat > "$APP/Contents/MacOS/Clairvoyant-Optics" <<'WRAPPER_EOF'
#!/bin/bash
# Clairvoyant-Optics main launcher.
# Starts the daemon (if not already running) and opens the WebUI in
# the default browser. A small menu-bar indicator is also available
# via the menu_bar launcher.
set -e
BUNDLE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Ensure daemon is up
"$BUNDLE/MacOS/clairvoyantd" || true

# Open WebUI in default browser (host/port from config)
PY_SP="$BUNDLE/Resources/lib/python3.12/site-packages"
export PYTHONPATH="$PY_SP:${PYTHONPATH:-}"

HOST=$("$SYSTEM_PY" -c "
import os, sys
sys.path.insert(0, '$PY_SP')
import yaml
try:
    with open(os.path.expanduser('~/.clairvoyant-optics/config.yaml')) as f:
        cfg = yaml.safe_load(f) or {}
    web = cfg.get('web', {}) or {}
    print(web.get('host', '127.0.0.1') + ':' + str(web.get('port', 8765)))
except Exception:
    print('127.0.0.1:8765')
")

# Give daemon a few seconds to start the web server
for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
  if curl -fsS "http://$HOST/health" >/dev/null 2>&1; then break; fi
  sleep 0.3
done

open "http://$HOST/"
WRAPPER_EOF
chmod +x "$APP/Contents/MacOS/Clairvoyant-Optics"

# ── 9. Clean up __pycache__ inside the bundle ──────────────────────────
echo "==> Cleaning __pycache__ in bundle..."
find "$APP" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
find "$APP" -name '*.pyc' -delete 2>/dev/null || true

# ── 10. Ad-hoc code sign (Gatekeeper) ──────────────────────────────────
echo "==> Ad-hoc signing the bundle..."
# Sign inner binaries first (deep signing), then the bundle
codesign --force --sign - \
  "$APP/Contents/Resources/lib/python3.12/site-packages/rumps" 2>/dev/null || true
codesign --force --sign - \
  "$APP/Contents/Resources/lib/python3.12/site-packages/PyObjCTools" 2>/dev/null || true
# Bundle sign without --deep (deprecated in modern macOS)
codesign --force --sign - "$APP" 2>&1 | head -3 || true

# ── 11. Refresh Finder cache so the new bundle is visible ─────────────
touch "$APP"
echo "==> Done."
echo "    Bundle: $APP"
echo "    Size:   $(du -sh "$APP" | cut -f1)"
echo "    Binary: $APP/Contents/MacOS/Clairvoyant-Optics"
echo
echo "To run:"
echo "    open $APP"
echo
echo "To run the daemon directly:"
echo "    $APP/Contents/MacOS/clairvoyantd"
