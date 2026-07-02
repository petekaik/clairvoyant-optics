#!/usr/bin/env python3
"""Automated verification for the SwiftUI Settings bundle.

Captures screenshots, runs OCR, dumps AX tree, and measures contrast.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()
PROJECT = Path("/Users/petekaik/projects/Clairvoyant-Optics")
SHOT = PROJECT / "dist" / "swiftui_settings_screenshot.png"
SHOT_DARK = PROJECT / "dist" / "swiftui_settings_dark.png"


def run(cmd, timeout=30):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)


def ensure_terminated():
    run("pkill -f 'Clairvoyant-Settings.app' || true")
    run("pkill -f 'ClairvoyantSettings' || true")
    time.sleep(1)


def take_screenshot(path):
    import pyautogui
    pyautogui.screenshot(str(path))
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
    from PIL import Image
    img = Image.open(path).convert('L')
    regions = [(70, 80, 150, 110), (380, 150, 420, 170)]
    result = {}
    for r in regions:
        crop = img.crop(r)
        vals = list(crop.getdata())
        result[r] = sum(vals) / len(vals) / 255.0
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
    elapsed = time.time() - start

    size, err = get_ax_size()
    if err:
        print(f"AX error: {err}")
    print(f"AX window size: {size}")

    path = SHOT_DARK if dark else SHOT
    ok = take_screenshot(path)
    text = ocr_text(path) if ok else ""
    print(f"OCR ({'dark' if dark else 'light'}):")
    print(text[:800])

    ax_tree = dump_ax_tree()
    print(f"AX elements: {len(ax_tree)}")

    contrast = check_contrast(path)
    print(f"Contrast sample: {contrast}")
    return elapsed, size, text, ax_tree, contrast


def main():
    print("==> Verifying SwiftUI Settings app")
    ensure_terminated()

    elapsed_light, size_light, text_light, ax_light, contrast_light = launch_and_capture(dark=False)
    required = ["General", "Notifications", "Advanced", "Host", "Log Level", "Launch"]
    missing_light = [w for w in required if w not in text_light]

    ensure_terminated()
    elapsed_dark, size_dark, text_dark, ax_dark, contrast_dark = launch_and_capture(dark=True)
    missing_dark = [w for w in required if w not in text_dark]

    print("\n=== SUMMARY ===")
    print(f"Light launch+sleep: {elapsed_light:.2f}s, size: {size_light}")
    print(f"Dark  launch+sleep: {elapsed_dark:.2f}s, size: {size_dark}")
    print(f"Missing in light OCR: {missing_light}")
    print(f"Missing in dark OCR:  {missing_dark}")
    print(f"Light AX tree length: {len(ax_light)}")
    print(f"Dark AX tree length:  {len(ax_dark)}")
    print(f"Screenshot light: {SHOT}")
    print(f"Screenshot dark:  {SHOT_DARK}")

    # restore light
    run("defaults delete -g AppleInterfaceStyle 2>/dev/null || true")
    ensure_terminated()

    if missing_light or missing_dark or not ax_light or not ax_dark:
        print("\n❌ FAIL: UI content missing or AX tree empty")
        sys.exit(1)
    print("\n✅ PASS: SwiftUI Settings is visible on the desktop")


if __name__ == "__main__":
    main()
