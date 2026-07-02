#!/usr/bin/env python3
"""Validate the Notifications tab toggles, pickers, and DND fields."""
import os
import subprocess
import time
from pathlib import Path

PROJECT = Path("/Users/petekaik/projects/Clairvoyant-Optics")


def run(cmd, timeout=30):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)


def ensure_terminated():
    run("pkill -f 'Clairvoyant-Settings.app' || true")
    run("pkill -f 'ClairvoyantSettings' || true")
    time.sleep(1)


def launch_app():
    ensure_terminated()
    run("open /Applications/Clairvoyant-Settings.app")
    time.sleep(3)
    run("osascript -e 'tell application \"Clairvoyant Settings\" to activate'")
    time.sleep(0.5)


def click_tab(tab_name):
    script = f'''
    tell application "System Events"
        tell process "Clairvoyant Settings"
            click radio button "{tab_name}" of toolbar 1 of window 1
        end tell
    end tell
    '''
    subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    time.sleep(1)


def dump_ax_tree():
    script = """
    tell application "System Events"
        tell process "Clairvoyant Settings"
            return entire contents
        end tell
    end tell
    """
    return subprocess.run(["osascript", "-e", script], capture_output=True, text=True).stdout


def take_screenshot(path):
    run(f"screencapture -l$(osascript -e 'tell application \"System Events\" to return id of application process \"Clairvoyant Settings\"') '{path}' 2>/dev/null || screencapture '{path}'")
    return path.exists()


def ocr_text(path):
    return run(f"tesseract '{path}' stdout 2>/dev/null").stdout or ""


def test_notifications_tab():
    launch_app()
    click_tab("Notifications")
    tree = dump_ax_tree()
    path = PROJECT / "dist" / "swiftui_notifications_tab.png"
    take_screenshot(path)
    text = ocr_text(path)

    required = ["Enable notifications", "Notify on family", "Notify on unknown",
                "Family sound", "Alert sound", "Do Not Disturb", "Start", "End"]
    missing = [r for r in required if r not in tree and r not in text]

    checkbox_count = tree.lower().count("checkbox")
    print(f"AX checkbox count: {checkbox_count}")
    print("AX tree sample (first 600 chars):")
    print(tree[:600])
    print("\nOCR sample:")
    print(text[:600])

    ensure_terminated()
    assert not missing, f"Missing Notifications tab elements: {missing}"
    assert checkbox_count >= 3, f"Not enough checkboxes: {checkbox_count}"
    print("\n✅ PASS: Notifications tab elements found")


if __name__ == "__main__":
    test_notifications_tab()
