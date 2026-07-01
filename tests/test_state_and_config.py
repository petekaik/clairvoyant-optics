#!/usr/bin/env python3
"""Clairvoyant-Optics v5.6.3 — FP-4: State machine + Config mapping regressiosuojaus.

Estää 5.3.1-tyyppisen "11 EXTRA bugia" -toiston: property-based testit
config mappingille ja state machine -transitioille.

Jos joku tulevaisuudessa lisää uuden config-kentän (esim. uusi MQTT-kenttä)
tai muuttaa state machine -transitiota, nämä testit pakottavat regression
huomaamaan ennen releasea.
"""

import importlib
import importlib.util
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC = REPO_ROOT / "src"


# ── Moduulien lataus (testattava koodi) ────────────────────────────────

def _load_settings_module():
    """Lataa src.desktop.settings ilman IPC:tä."""
    if "src.desktop.settings" in sys.modules:
        return sys.modules["src.desktop.settings"]
    # Estä daemon-importit
    sys.path.insert(0, str(SRC.parent))
    # Patcheroidaan IPC heti
    with patch("src.desktop.settings._ipc", None):
        with patch("src.desktop.settings._ipc_call", return_value=None):
            spec = importlib.util.spec_from_file_location(
                "src.desktop.settings", SRC / "desktop" / "settings.py"
            )
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
    sys.modules["src.desktop.settings"] = mod
    return mod


def _load_orchestrator_module():
    """Lataa src.service.orchestrator ilman ConfigStorea."""
    spec = importlib.util.spec_from_file_location(
        "src.service.orchestrator", SRC / "service" / "orchestrator.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def settings():
    return _load_settings_module()


@pytest.fixture(scope="module")
def orch_mod():
    return _load_orchestrator_module()


# ═══════════════════════════════════════════════════════════════════════
# 1. STATE MACHINE — Transition säännöt
# ═══════════════════════════════════════════════════════════════════════

class TestStateMachine:
    """State machine -transitioiden validointi.

    Sallitut transitiot:
      idle       → starting
      starting   → running | error | idle
      running    → stopping | error
      stopping   → idle | error
      error      → idle

    Kielletyt transitiot (esim. idle → running suoraan) ESTETÄÄN.
    """

    def test_valid_transitions_table_is_complete(self, orch_mod):
        """Kaikki tilat ovat transition-taulukossa."""
        for state in [
            orch_mod.STATE_IDLE,
            orch_mod.STATE_STARTING,
            orch_mod.STATE_RUNNING,
            orch_mod.STATE_STOPPING,
            orch_mod.STATE_ERROR,
        ]:
            assert state in orch_mod.VALID_TRANSITIONS, f"Tila {state} puuttuu taulukosta"

    def test_idle_can_only_go_to_starting(self, orch_mod):
        """idle-tilasta voi siirtyä vain starting-tilaan."""
        assert orch_mod.VALID_TRANSITIONS[orch_mod.STATE_IDLE] == {orch_mod.STATE_STARTING}

    def test_starting_can_go_to_running_or_error_or_back_to_idle(self, orch_mod):
        """starting-tilasta voi edetä running-tilaan, epäonnistua error-tilaan,
        tai peruuntua takaisin idle-tilaan."""
        targets = orch_mod.VALID_TRANSITIONS[orch_mod.STATE_STARTING]
        assert orch_mod.STATE_RUNNING in targets
        assert orch_mod.STATE_ERROR in targets
        assert orch_mod.STATE_IDLE in targets

    def test_running_can_stop_or_error(self, orch_mod):
        """running-tilasta voi pysähtyä tai kaatua."""
        targets = orch_mod.VALID_TRANSITIONS[orch_mod.STATE_RUNNING]
        assert orch_mod.STATE_STOPPING in targets
        assert orch_mod.STATE_ERROR in targets
        # Ei saa palata suoraan idleen ilman stopping-vaihetta
        assert orch_mod.STATE_IDLE not in targets

    def test_stopping_returns_to_idle(self, orch_mod):
        """stopping-tilasta palataan aina idle-tilaan (tai virheeseen)."""
        targets = orch_mod.VALID_TRANSITIONS[orch_mod.STATE_STOPPING]
        assert orch_mod.STATE_IDLE in targets
        assert orch_mod.STATE_ERROR in targets

    def test_error_can_recover_to_idle(self, orch_mod):
        """error-tilasta voidaan palata idle-tilaan ja yrittää uudelleen."""
        targets = orch_mod.VALID_TRANSITIONS[orch_mod.STATE_ERROR]
        assert orch_mod.STATE_IDLE in targets

    def test_no_self_transitions(self, orch_mod):
        """Tila ei voi transitioida itseensä (esim. running → running)."""
        for state, targets in orch_mod.VALID_TRANSITIONS.items():
            assert state not in targets, f"Itse-transitio kielletty: {state} → {state}"

    def test_no_transitions_to_starting_except_from_idle(self, orch_mod):
        """Vain idle-tilasta voi siirtyä starting-tilaan."""
        for state, targets in orch_mod.VALID_TRANSITIONS.items():
            if state != orch_mod.STATE_IDLE:
                assert orch_mod.STATE_STARTING not in targets, (
                    f"{state} → starting ei sallittu (vain idle voi startata)"
                )

    def test_state_machine_thread_safety(self, orch_mod):
        """Orchestrator.state-property on thread-safe (lukkoa käytetään)."""
        # Rakenna orchestrator mockatulla config_storella
        mock_store = MagicMock()
        mock_store.config = MagicMock()
        # Estä todellisten komponenttien luonti patchaamalla __init__
        with patch.object(orch_mod, "BatteryManager", MagicMock(), create=True):
            orch = orch_mod.Orchestrator.__new__(orch_mod.Orchestrator)
            orch._config_store = mock_store
            orch._lock = threading.RLock()
            orch._state = orch_mod.PipelineState()
            orch.camera_manager = None
            orch.ml_manager = None
            orch.notification_bus = None
            orch.battery_manager = MagicMock()

            states_seen = []
            def reader():
                for _ in range(100):
                    states_seen.append(orch.state)
                    time.sleep(0.001)
            threads = [threading.Thread(target=reader) for _ in range(5)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            # Kaikki lukukerrat palauttivat "idle" (initial state)
            assert all(s == "idle" for s in states_seen), f"Race: {set(states_seen)}"
            assert len(states_seen) == 500


# ═══════════════════════════════════════════════════════════════════════
# 2. CONFIG MAPPING — _key_to_section ja _key_to_ipc_key
# ═══════════════════════════════════════════════════════════════════════

class TestKeyToSection:
    """settings._key_to_section() -funktion regressiosuojaus.

    5.3.1-bugi: Uudet kentät (MQTT, Battery) eivät olleet mappingissa
    → kirjoittuivat YAML-juureen → arvot hävisivät restartissa.
    """

    def test_log_level_maps_to_general(self, settings):
        assert settings._key_to_section("log_level") == "general"

    def test_launch_at_login_maps_to_general(self, settings):
        assert settings._key_to_section("launch_at_login") == "general"

    def test_auto_update_maps_to_telemetry(self, settings):
        """5.3.1-bugiluokka: telemetry, ei advanced."""
        assert settings._key_to_section("auto_update") == "telemetry"

    def test_error_reporting_maps_to_telemetry(self, settings):
        assert settings._key_to_section("error_reporting") == "telemetry"

    def test_pause_on_battery_maps_to_battery(self, settings):
        assert settings._key_to_section("pause_on_battery") == "battery"

    def test_pause_when_away_maps_to_battery(self, settings):
        assert settings._key_to_section("pause_when_away") == "battery"

    def test_home_ssids_maps_to_battery(self, settings):
        """5.3.1-bugi: home_ssids piti mapata 'battery' ei 'advanced'."""
        assert settings._key_to_section("home_ssids") == "battery"

    def test_api_host_maps_to_web(self, settings):
        assert settings._key_to_section("api_host") == "web"

    def test_api_port_maps_to_web(self, settings):
        assert settings._key_to_section("api_port") == "web"

    def test_api_enabled_maps_to_web(self, settings):
        assert settings._key_to_section("api_enabled") == "web"

    def test_notifications_enabled_maps_to_notifications(self, settings):
        assert settings._key_to_section("notifications_enabled") == "notifications"

    def test_notification_dnd_maps_to_notifications(self, settings):
        for k in ("notification_dnd_start", "notification_dnd_end"):
            assert settings._key_to_section(k) == "notifications", f"{k} väärässä osiossa"

    def test_mqtt_keys_map_to_mqtt(self, settings):
        """Kaikki MQTT-kentät menevät omaan osioon (v5.6.0 lisätty)."""
        mqtt_keys = [
            "mqtt_enabled", "mqtt_broker", "mqtt_port",
            "mqtt_username", "mqtt_password", "mqtt_topic_prefix",
        ]
        for k in mqtt_keys:
            assert settings._key_to_section(k) == "mqtt", f"{k} ei mqtt-osiossa"

    def test_detection_keys_map_to_detection(self, settings):
        """Detection-asetukset (v5.6.0) omaan osioon."""
        detection_keys = [
            "person_confidence", "face_confidence",
            "recognition_threshold", "frame_interval", "debounce_seconds",
        ]
        for k in detection_keys:
            assert settings._key_to_section(k) == "detection", f"{k} ei detection-osiossa"

    def test_unknown_key_defaults_to_general(self, settings):
        """Tuntematon avain menee general-otsikon alle (turvallinen fallback)."""
        assert settings._key_to_section("totally_unknown_key_xyz") == "general"

    def test_no_key_maps_to_empty_string(self, settings):
        """Tyhjä section = bugi. Ei saa palauttaa ''."""
        # Vaikka kaikki nykyiset menevät johonkin osioon, tämä varmistaa
        # ettei mapping palauta tyhjää arvoa.
        for key in [
            "log_level", "home_ssids", "api_port", "mqtt_enabled",
            "person_confidence", "auto_update", "notification_dnd_start",
        ]:
            section = settings._key_to_section(key)
            assert section and isinstance(section, str), (
                f"key={key} palautti tyhjän/väärän section: {section!r}"
            )


class TestKeyToIpcKey:
    """settings._key_to_ipc_key() -funktion regressiosuojaus.

    5.3.1-bugi: api_host mäpätti väärin → IPC-viestit eivät toimineet.
    """

    def test_notifications_renames(self, settings):
        assert settings._key_to_ipc_key("notifications_enabled") == "enabled"
        assert settings._key_to_ipc_key("notification_dnd_start") == "dnd_start"
        assert settings._key_to_ipc_key("notification_dnd_end") == "dnd_end"
        assert settings._key_to_ipc_key("notification_sound_family") == "sound_family"
        assert settings._key_to_ipc_key("notification_sound_alert") == "sound_alert"

    def test_web_renames(self, settings):
        assert settings._key_to_ipc_key("api_host") == "host"
        assert settings._key_to_ipc_key("api_port") == "port"
        assert settings._key_to_ipc_key("api_enabled") == "enabled"

    def test_passthrough_keys(self, settings):
        """Useimmat avaimet menevät läpi sellaisenaan."""
        for k in [
            "log_level", "launch_at_login", "auto_update", "error_reporting",
            "pause_on_battery", "pause_when_away", "home_ssids",
        ]:
            assert settings._key_to_ipc_key(k) == k, f"{k} ei mene läpi"

    def test_unknown_key_passthrough(self, settings):
        """Tuntematon avain menee sellaisenaan (graceful)."""
        assert settings._key_to_ipc_key("foo_bar_baz") == "foo_bar_baz"


# ═══════════════════════════════════════════════════════════════════════
# 3. TYPE COERCION — home_ssids, port
# ═══════════════════════════════════════════════════════════════════════

class TestTypeCoercion:
    """settings._settings_key_to_daemon() type coercion regressiosuojaus."""

    def test_home_ssids_string_to_list(self, settings):
        """'wifi1, wifi2' → ['wifi1', 'wifi2']."""
        section, key, value = settings._settings_key_to_daemon("home_ssids", "wifi1, wifi2,home")
        assert section == "battery"
        assert key == "home_ssids"
        assert value == ["wifi1", "wifi2", "home"]

    def test_home_ssids_empty_string_to_empty_list(self, settings):
        section, key, value = settings._settings_key_to_daemon("home_ssids", "")
        assert value == []

    def test_home_ssids_already_list_passthrough(self, settings):
        """Jos annetaan jo lista, ei muuteta."""
        section, key, value = settings._settings_key_to_daemon("home_ssids", ["a", "b"])
        assert value == ["a", "b"]

    def test_api_port_string_to_int(self, settings):
        section, key, value = settings._settings_key_to_daemon("api_port", "8765")
        assert value == 8765
        assert isinstance(value, int)

    def test_api_port_invalid_string_passthrough(self, settings):
        """Virheellinen arvo menee läpi (validoidaan myöhemmin)."""
        section, key, value = settings._settings_key_to_daemon("api_port", "not_a_number")
        assert value == "not_a_number"

    def test_api_port_int_passthrough(self, settings):
        section, key, value = settings._settings_key_to_daemon("api_port", 8765)
        assert value == 8765


# ═══════════════════════════════════════════════════════════════════════
# 4. PROPERTY-BASED: round-trip key <-> section <-> ipc_key
# ═══════════════════════════════════════════════════════════════════════

class TestPropertyRoundTrip:
    """Property-based testit: pyöriikö mapping molempiin suuntiin."""

    def test_all_known_keys_have_a_section(self, settings):
        """Jokainen tunnettu avain kuuluu johonkin osioon (ei tyhjää)."""
        known_keys = [
            "log_level", "launch_at_login",
            "auto_update", "error_reporting",
            "pause_on_battery", "pause_when_away", "home_ssids", "battery_poll_interval",
            "api_host", "api_port", "api_enabled",
            "notifications_enabled", "notify_on_family", "notify_on_unknown",
            "notification_sound_family", "notification_sound_alert",
            "notification_dnd_start", "notification_dnd_end",
            "mqtt_enabled", "mqtt_broker", "mqtt_port",
            "mqtt_username", "mqtt_password", "mqtt_topic_prefix",
            "person_confidence", "face_confidence", "recognition_threshold",
            "frame_interval", "debounce_seconds",
        ]
        sections_seen = set()
        for key in known_keys:
            section = settings._key_to_section(key)
            sections_seen.add(section)
            # Jokainen section on jokin tunnetuista
            assert section in {
                "general", "battery", "web", "notifications",
                "mqtt", "detection", "models", "telemetry",
            }, f"key={key} → odottamaton section={section}"
        # Varmuuden vuoksi: useampi kuin yksi section on käytössä
        assert len(sections_seen) >= 5, f"Lian vähän sectioneja: {sections_seen}"

    def test_ipc_key_consistency(self, settings):
        """Avaimen section ja ipc_key ovat konsistentteja."""
        # notification_*-avaimet kaikki notifications-osioon
        notif_keys = [
            "notification_dnd_start", "notification_dnd_end",
            "notification_sound_family", "notification_sound_alert",
            "notify_on_family", "notify_on_unknown", "notifications_enabled",
        ]
        for k in notif_keys:
            assert settings._key_to_section(k) == "notifications"
            ipc = settings._key_to_ipc_key(k)
            # IPC-avain ei saa olla tyhjä
            assert ipc and isinstance(ipc, str)

    def test_daemon_value_round_trip(self, settings):
        """Daemon-arvon konversio pyörii: list→string→list."""
        original = ["koti", "toimisto", "kahvila"]
        flat = settings._daemon_to_settings_value("battery", "home_ssids", original)
        assert flat == "koti, toimisto, kahvila"
        # Ja takaisin
        section, key, back = settings._settings_key_to_daemon("home_ssids", flat)
        assert back == original
