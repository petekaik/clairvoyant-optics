#!/bin/bash
set -e

PKG="/Users/petekaik/projects/Clairvoyant-Optics/src/macos/ClairvoyantSettings"

echo "==> Building SwiftUI Settings..."
swift build -c release --package-path "$PKG"

APP="/Users/petekaik/projects/Clairvoyant-Optics/dist/Clairvoyant-Settings.app"
echo "==> Creating .app bundle: $APP"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

cp "$PKG/.build/arm64-apple-macosx/release/ClairvoyantSettings" "$APP/Contents/MacOS/"

cat > "$APP/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key>
  <string>ClairvoyantSettings</string>
  <key>CFBundleIdentifier</key>
  <string>com.nousresearch.clairvoyant.settings</string>
  <key>CFBundleName</key>
  <string>Clairvoyant Settings</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>5.6.4</string>
  <key>CFBundleVersion</key>
  <string>50604</string>
  <key>LSMinimumSystemVersion</key>
  <string>13.0</string>
  <key>LSUIElement</key>
  <false/>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSRequiresAquaSystemAppearance</key>
  <false/>
</dict>
</plist>
EOF

ICON_SRC="/Users/petekaik/projects/Clairvoyant-Optics/icon.icns"
if [ -f "$ICON_SRC" ]; then
    cp "$ICON_SRC" "$APP/Contents/Resources/AppIcon.icns"
fi

echo "==> Installing to /Applications..."
rm -rf "/Applications/Clairvoyant-Settings.app"
cp -R "$APP" "/Applications/"
echo "✅ Installed: /Applications/Clairvoyant-Settings.app"
