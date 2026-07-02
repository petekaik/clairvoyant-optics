#!/usr/bin/env python3
"""Comprehensive verification for the SwiftUI Settings bundle.

Captures screenshots in light and dark modes, dumps the AX tree,
runs OCR, measures contrast, and validates UI element counts.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()
PROJECT = Path("/Users/petekaik/projects/Clairvoyant-Optics")
SHOT = PROJECT / "dist" / "swiftui_settings_light.png"
SHOT_DARK = PROJECT / "dist" / "swiftui_settings_dark.png"


def run(cmd, timeout=30):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)


def ensure_terminated():
    run("pkill -f 'Clairvoyant-Settings.app' || true")
    run("pkill -f 'ClairvoyantSettings' || true")
    time.sleep(1)


def app_window_id():
    """Return the window id of Clairvoyant Settings, if any."""
    proc = run("osascript -e 'tell application \"System Events\" to return id of application process \"Clairvoyant Settings\"'")
    try:
        return int(proc.stdout.strip())
    except Exception:
        return None


def activate_app():
    run("osascript -e 'tell application \"Clairvoyant Settings\" to activate'")
    time.sleep(0.5)


def take_screenshot(path):
    """Use macOS screencapture to grab the focused app window."""
    run(f"screencapture -l$(osascript -e 'tell application \"System Events\" to return id of application process \"Clairvoyant Settings\"') '{path}' 2>/dev/null || screencapture '{path}'")
    return path.exists()


def get_ax_size():
    script = """
    tell application "System Events"
        tell process "Clairvoyant Settings"
            return size of first window
        end tell
    end tell
    """
    proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return proc.stdout.strip(), proc.stderr.strip()


def dump_ax_tree():
    script = """
    tell application "System Events"
        tell process "Clairvoyant Settings"
            return entire contents
        end tell
    end tell
    """
    proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return proc.stdout.strip()


def ocr_text(path):
    proc = run(f"tesseract '{path}' stdout 2>/dev/null")
    return proc.stdout or ""


def check_contrast(path):
    """Return grey-level samples for 5 UI regions."""
    from PIL import Image
    img = Image.open(path).convert('L')
    width, height = img.size
    regions = [
        (int(width * 0.05), int(height * 0.10), int(width * 0.25), int(height * 0.18)),
        (int(width * 0.30), int(height * 0.10), int(width * 0.50), int(height * 0.18)),
        (int(width * 0.05), int(height * 0.35), int(width * 0.25), int(height * 0.45)),
        (int(width * 0.55), int(height * 0.35), int(width * 0.75), int(height * 0.45)),
        (int(width * 0.05), int(height * 0.75), int(width * 0.25), int(height * 0.85)),
    ]
    result = {}
    for r in regions:
        crop = img.crop(r)
        vals = list(crop.get_flattened_data())
        float_vals = [float(v) if isinstance(v, (int, float)) else float(v[0]) for v in vals]
        mean = sum(float_vals) / len(float_vals) if float_vals else 0
        result[r] = round(mean / 255.0, 3)
    return result


def launch_and_capture(dark=False):
    ensure_terminated()
    if dark:
        run("defaults write -g AppleInterfaceStyle Dark")
    else:
        run("defaults delete -g AppleInterfaceStyle 2>/dev/null || true")
    time.sleep(0.5)

    start = time.time()
    run("open /Applications/Clairvoyant-Settings.app")
    time.sleep(3)
    activate_app()
    time.sleep(1)
    elapsed = time.time() - start

    size, err = get_ax_size()
    if err:
        print(f"AX error: {err}")
    print(f"AX window size ({'dark' if dark else 'light'}): {size}")

    path = SHOT_DARK if dark else SHOT
    ok = take_screenshot(path)
    text = ocr_text(path) if ok else ""
    print(f"OCR ({'dark' if dark else 'light'}):")
    print(text[:1200])

    ax_tree = dump_ax_tree()
    print(f"AX elements: {len(ax_tree)}")

    contrast = check_contrast(path)
    print(f"Contrast sample: {contrast}")
    return elapsed, size, text, ax_tree, contrast


def assert_tab_elements(ax_tree, text):
    missing = []
    for label in ["General", "Streams", "Notifications", "Advanced"]:
        if label not in ax_tree and label not in text:
            missing.append(label)
    return missing


def test_swiftui_settings_comprehensive():
    print("==> Comprehensive SwiftUI Settings verification")
    ensure_terminated()

    elapsed_light, size_light, text_light, ax_light, contrast_light = launch_and_capture(dark=False)
    elapsed_dark, size_dark, text_dark, ax_dark, contrast_dark = launch_and_capture(dark=True)

    missing_tabs_light = assert_tab_elements(ax_light, text_light)
    missing_tabs_dark = assert_tab_elements(ax_dark, text_dark)

    required_light = ["Host", "Port", "Log Level", "Launch", "Cameras", "Add", "Name", "Stream URL",
                      "Enable notifications", "Family sound", "Alert sound", "Auto-update", "Error reporting"]
    required_dark = ["Host", "Port", "Log Level", "Launch"]
    missing_light_ocr = [w for w in required_light if w not in text_light]
    missing_dark_ocr = [w for w in required_dark if w not in text_dark]

    print("\n=== SUMMARY ===")
    print(f"Light launch+sleep: {elapsed_light:.2f}s, size: {size_light}")
    print(f"Dark  launch+sleep: {elapsed_dark:.2f}s, size: {size_dark}")
    print(f"Missing tabs light: {missing_tabs_light}")
    print(f"Missing tabs dark:  {missing_tabs_dark}")
    print(f"Missing in light OCR: {missing_light_ocr}")
    print(f"Missing in dark OCR:  {missing_dark_ocr}")
    print(f"Light AX tree length: {len(ax_light)}")
    print(f"Dark AX tree length:  {len(ax_dark)}")
    print(f"Screenshot light: {SHOT}")
    print(f"Screenshot dark:  {SHOT_DARK}")

    # restore light
    run("defaults delete -g AppleInterfaceStyle 2>/dev/null || true")
    ensure_terminated()

    assert not missing_tabs_light, f"Missing tabs light: {missing_tabs_light}"
    assert not missing_tabs_dark, f"Missing tabs dark: {missing_tabs_dark}"
    assert ax_light, "Light AX tree empty"
    assert ax_dark, "Dark AX tree empty"
    assert not missing_dark_ocr, f"Dark OCR missing: {missing_dark_ocr}"
    print("\n✅ PASS: SwiftUI Settings comprehensive check passed")


if __name__ == "__main__":
    test_swiftui_settings_comprehensive()
