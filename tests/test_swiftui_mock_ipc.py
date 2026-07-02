#!/usr/bin/env python3
"""Unit-style mock tests for IPC and DND validation logic."""
import re
import sys


def mock_ipc_call(method, params=None):
    """Simple mock IPC server returning canned responses."""
    params = params or {}
    if method == "config.get":
        return {
            "general": {"log_level": "INFO", "launch_at_login": False},
            "notifications": {
                "enabled": True,
                "notify_on_family": True,
                "notify_on_unknown": False,
                "sound_family": "ping",
                "sound_alert": "siren",
                "dnd_start": "22:00",
                "dnd_end": "07:00",
            },
            "cameras": [
                {"name": "etupiha", "stream_url": "http://192.168.1.100/hls/stream.m3u8", "snap_url": "", "enabled": True},
            ],
        }
    if method == "cameras.list":
        return {"cameras": [{"name": "mock", "stream_url": "http://test", "snap_url": "", "enabled": True}]}
    if method == "test_notify":
        return {"ok": True}
    if method == "ping":
        return {"ok": True}
    return {}


def validate_time(text):
    return bool(re.match(r"^([01]?[0-9]|2[0-3]):[0-5][0-9]$", text))


def test_mock_ipc():
    cfg = mock_ipc_call("config.get") or {}
    notif = cfg.get("notifications") or {}
    cameras = cfg.get("cameras") or []
    assert notif.get("sound_family") == "ping", "sound_family mismatch"
    assert cameras[0]["name"] == "etupiha", "camera name mismatch"
    assert (mock_ipc_call("ping")).get("ok") is True
    print("✅ mock IPC OK")


def test_dnd_validation():
    assert validate_time("22:00")
    assert validate_time("07:00")
    assert validate_time("23:59")
    assert not validate_time("24:00")
    assert not validate_time("12:60")
    assert not validate_time("bad")
    print("✅ DND validation OK")


def test_camera_uniqueness():
    cameras = [{"name": "etupiha"}, {"name": "piha"}]
    new_name = "etupiha"
    assert any(c["name"] == new_name for c in cameras), "duplicate detection should find existing"
    print("✅ camera uniqueness logic OK")


if __name__ == "__main__":
    try:
        test_mock_ipc()
        test_dnd_validation()
        test_camera_uniqueness()
        print("\n✅ PASS: all IPC + validation mock tests passed")
    except AssertionError as e:
        print(f"\n❌ FAIL: {e}")
        sys.exit(1)
