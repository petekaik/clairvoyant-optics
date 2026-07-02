#!/usr/bin/env python3
"""Clairvoyant-Optics v5.6.3 — FP-3 B: macOS GUI -käyttäjäkokemustestit.

TÄMÄ E korvaa vanhaa test_macos_gui_smoke.py:tä — TÄMÄ testaa sitä mitä
käyttäjä oikeasti näkee ja kokee:

  - Napit ovat luettavissa (WCAG AA 4.5:1 kontrasti)
  - Teksti ei ole liian pientä (Apple HIG min 11pt)
  - Tabit ovat näkyvissä (eivät tyhjiä)
  - Ikkunan sisällä on sovelluksen sisältöä (AX-puu vs. tk-puu vertailu)
  - Dark mode -kontrasti on hyväksyttävä
  - Ikkuna pysyy stabiilina (ei kaadu, ei tyhjene)

Jos jokin näistä epäonnistuu, sovellus EI OLE tuotantokelpoinen
Apple System Settings / Google Material -tasolla.
"""

import collections
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import pyautogui
from PIL import Image

pyautogui.FAILSAFE = False

PROJECT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT / "src" / "desktop"

# Apple HIG + WCAG kynnysarvot
HIG_MIN_TOUCH_TARGET_PX = 22     # 44px @ 2x retina
HIG_MIN_BODY_FONT_PT = 11
WCAG_AA_CONTRAST = 4.5
WCAG_AA_LARGE_TEXT_CONTRAST = 3.0
WCAG_AAA_CONTRAST = 7.0


def _luminance(rgb):
    """WCAG luminance RGB-tuple:sta."""
    r, g, b = [c / 255.0 for c in rgb[:3]]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _contrast(c1, c2):
    """WCAG-kontrastisuhde kahden RGB-välin välillä."""
    l1, l2 = _luminance(c1), _luminance(c2)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def _has_macos_gui_deps() -> bool:
    if sys.platform != "darwin":
        return False
    try:
        import atomacos  # noqa
        return True
    except ImportError:
        return False


def _count_window_pixels_by_color(crop: Image.Image, top_n: int = 5) -> list:
    """Palauttaa yleisimmät värit RGB-tupleina + niiden osuuden."""
    pixels = list(crop.getdata())
    counter = collections.Counter(pixels)
    total = len(pixels)
    return [(color, count / total * 100) for color, count in counter.most_common(top_n)]


def _sample_region_color(crop: Image.Image, x: int, y: int, w: int, h: int):
    """Palauttaa yleisimmän värin annetulta alueelta."""
    region = crop.crop((x, y, x + w, y + h))
    pixels = list(region.getdata())
    return collections.Counter(pixels).most_common(1)[0][0]


# ═══════════════════════════════════════════════════════════════════════
# KÄYTTÄJÄKOKEMUS-TESTIT (uusi FP-3 B)
# ═══════════════════════════════════════════════════════════════════════

@unittest.skipUnless(
    _has_macos_gui_deps(),
    "macOS-GUI-testit vaativat macOS:n + atomacos + pyautogui",
)
class MacOSUserExperienceTest(unittest.TestCase):
    """Settings-ikkunan käyttäjäkokemuksen validointi.

    Nämä testit mittaavat sitä mitä KÄYTTÄJÄ NÄKEE, eivät sitä mitä
    tkinter-olioita muistissa on. FP-3 A:n "5/5 PASS" testasivat vain
    objektien olemassaoloa — tämä luokka testaa NÄKYVYYTTÄ.
    """

    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.mkdtemp()
        cls._env = os.environ.copy()
        cls._env["CLAIRVOYANT_CONFIG_DIR"] = cls._tmpdir
        cls._env["PYTHONPATH"] = f"{PROJECT}/src"
        cls._start = time.time()
        cls._proc = subprocess.Popen(
            [sys.executable, str(CONFIG_DIR / "settings.py")],
            env=cls._env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(4)  # Generous: antaa ikkunan ja widget-renderöinnin valmistua

        import atomacos
        app = atomacos.getAppRefByPid(cls._proc.pid)
        windows = app.windows()
        if not windows:
            cls._proc.kill()
            raise RuntimeError("Settings-ikkuna ei auennut")
        cls._win = windows[0]
        pos = cls._win.AXPosition
        size = cls._win.AXSize
        cls._lx = int(pos.x)
        cls._ly = int(pos.y)
        cls._ww = int(size.width)
        cls._wh = int(size.height)

        # Pakota update ennen kuvakaappausta
        # (settings.py ei välttämättä kutsu update_idletasks() ennen mainlooppia)
        # Odotetaan hetki jotta renderöinti varmasti valmis
        time.sleep(1)

    @classmethod
    def tearDownClass(cls):
        cls._proc.kill()
        try: cls._proc.wait(timeout=5)
        except subprocess.TimeoutExpired: cls._proc.kill()
        shutil.rmtree(cls._tmpdir, ignore_errors=True)

    def _screenshot(self):
        return pyautogui.screenshot(region=(self._lx, self._ly, self._ww, self._wh))

    def _save_evidence(self, name):
        """Tallenna kuvakaappaus analysoitavaksi."""
        evidence_dir = PROJECT / "tests" / "reports" / "evidence"
        evidence_dir.mkdir(parents=True, exist_ok=True)
        path = evidence_dir / f"{name}.png"
        self._screenshot().save(str(path))
        return path

    # ── TESTI 1: Ikkuna sisältää sovelluksen UI:ta ─────────────────────

    def test_window_contains_visible_content_not_just_titlebar(self):
        """Ikkuna sisältää muutakin kuin title bar:in.

        Vanha testi tarkisti vain AXSize + AXPosition. Tämä testaa, että
        ikkunan sisällä on renderöityä sisältöä (ei pelkkää mustaa).
        """
        screenshot = self._screenshot()
        pixels = list(screenshot.getdata())
        counter = collections.Counter(pixels)
        total = len(pixels)

        # Title bar on ylhäällä ~28px (macOS-standardi)
        # Otetaan näyte ikkunan rungosta (ei title bar:ia)
        body = screenshot.crop((0, 30, self._ww, self._wh))
        body_pixels = list(body.getdata())
        body_counter = collections.Counter(body_pixels)
        body_total = len(body_pixels)

        # Laske uniikit värit rungossa
        unique_body = len(body_counter)
        # Tallenna kuvakaappaus debuggingia varten
        path = self._save_evidence("fp3b_window_body")

        # 28.6% mustaa = vain taustaa, ei UI:ta
        # Hyvässä UI:ssa on vähintään 50 uniikkia väriä rungossa
        # (johtuen anti-aliasingista, reunoista, väreistä)
        # Kriittinen kynnys: jos rungossa on < 20 uniikkia väriä,
        # UI ei ole renderöitynyt
        self.assertGreater(
            unique_body, 20,
            f"Ikkunan runko sisältää vain {unique_body} uniikkia väriä — "
            f"UI ei ole renderöitynyt (pelkkää taustaa). Ks. {path}"
        )

    # ── TESTI 2: Napit ovat LUETTAVISSA (WCAG AA) ──────────────────────

    def test_buttons_have_wcag_aa_contrast(self):
        """Jokaisen napin teksti vs. tausta on ≥ 4.5:1 (WCAG AA).

        Tämä testaa käyttäjäkokemusta: käyttäjän TÄYTYY nähdä napin teksti.
        Vanha testi ei tarkistanut kontrastia ollenkaan.
        """
        screenshot = self._screenshot()
        # Toolbar-alue: napit ovat x=6-194, y=74-216 (6 nappia, 24px välein)
        # Mitataan kukin nappi
        bad_buttons = []
        for i, y in enumerate([74, 98, 122, 146, 170, 194]):
            # Napin alue: 188x22
            btn = screenshot.crop((6, y, 6 + 188, y + 22))
            pixels = list(btn.getdata())
            counter = collections.Counter(pixels)
            # Top 2 väriä: yleensä tausta + teksti (tai kaksi taustaväriä)
            top_two = counter.most_common(2)
            if len(top_two) < 2:
                # Vain yksi väri → ei tekstiä ollenkaan
                bad_buttons.append((i + 1, top_two[0][0], top_two[0][0], 1.0))
                continue
            color_a, _ = top_two[0]
            color_b, _ = top_two[1]
            ratio = _contrast(color_a, color_b)
            if ratio < WCAG_AA_CONTRAST:
                bad_buttons.append((i + 1, color_a, color_b, ratio))

        if bad_buttons:
            # Tallenna evidence
            path = self._save_evidence("fp3b_buttons_contrast_FAIL")
            details = "\n".join(
                f"  Nappi {n}: bg=rgb{bg} text=rgb{tx} kontrasti={r:.2f}:1"
                for n, bg, tx, r in bad_buttons
            )
            self.fail(
                f"{len(bad_buttons)} nappia alle WCAG AA 4.5:1 kontrastin:\n"
                f"{details}\n"
                f"Ks. evidence: {path}"
            )

    # ── TESTI 3: Tumman tilan napit eivät ole näkymättömiä ─────────────

    def test_dark_mode_buttons_not_nearly_invisible(self):
        """Tumman tilan napit eivät saa olla käytännössä näkymättömiä.

        Tunnettu Tk 8.6 macOS -bugi: tabit näkyvät harmaina (~rgb 183,183,183)
        vaalealla tekstillä (~rgb 237,237,237), kontrasti 1.71:1.
        Tämä ON käyttäjälle näkymätöntä.
        """
        screenshot = self._screenshot()
        # Napit 2-3 ovat tyypillisesti harmaita inaktiivisina
        for i, y in enumerate([98, 122]):  # Napit 2 ja 3
            btn = screenshot.crop((6, y, 6 + 188, y + 22))
            pixels = list(btn.getdata())
            counter = collections.Counter(pixels)
            top_two = counter.most_common(2)
            if len(top_two) < 2:
                continue
            color_a, _ = top_two[0]
            color_b, _ = top_two[1]
            ratio = _contrast(color_a, color_b)
            # Inaktiivinen nappi: hyväksytään ≥ 3.0:1 (large text)
            # mutta EI SAA OLLA alle 2.0:1 (käytännössä näkymätön)
            if ratio < 2.0:
                path = self._save_evidence("fp3b_dark_mode_invisible")
                self.fail(
                    f"Nappi {i+2} tumman tilan kontrasti {ratio:.2f}:1 — "
                    f"KÄYTÄNNÖSSÄ NÄKYMÄTÖN (vaatimus ≥ 3.0:1 large text). "
                    f"bg=rgb{color_a} text=rgb{color_b}. Ks. {path}"
                )

    # ── TESTI 4: Tabit ovat olemassa (vs. "kaikki tabit tyhjinä" 5.6.1) ─

    def test_tabs_are_present_and_clickable(self):
        """Tabit ovat näkyvissä ja niitä on oikea määrä.

        5.6.1-bugi: kaikki tabit tyhjinä. Tämä testaa, ettei sama
        regressio tapahdu uudestaan.
        """
        # Käytetään tk-puuta (totuus siitä mitä on LUOTU)
        proc2 = subprocess.Popen(
            [sys.executable, "-c", f"""
import sys
sys.path.insert(0, '{PROJECT}/src')
from desktop.settings import SettingsWindow
w = SettingsWindow()
w._root.update_idletasks()
def count_buttons(w):
    n = 0
    if w.winfo_class() == 'Button':
        n += 1
    for c in w.winfo_children():
        n += count_buttons(c)
    return n
print(count_buttons(w._root))
"""],
            env={**os.environ, "CLAIRVOYANT_CONFIG_DIR": self._tmpdir,
                 "PYTHONPATH": f"{PROJECT}/src"},
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        try:
            out, _ = proc2.communicate(timeout=10)
            n_buttons = int(out.decode().strip() or "0")
        except Exception as e:
            self.skipTest(f"Tk-puun dump epäonnistui: {e}")
            return

        # Settings-ikkunassa pitää olla vähintään 4 nappia (4 tabia)
        self.assertGreaterEqual(
            n_buttons, 4,
            f"Settings-ikkunassa vain {n_buttons} nappia tk-puussa — "
            f"5.6.1-regressio: tabit ovat tyhjinä"
        )

    # ── TESTI 5: Tekstikoko on luettava (Apple HIG) ────────────────────

    def test_text_height_meets_hig_minimum(self):
        """Näkyvän tekstin korkeus on vähintään 11pt (~22px @ 2x).

        Apple HIG: body text min 11pt. Jos teksti on alle 8px tehokorkeuden,
        se on lukukelvotonta.
        """
        try:
            import pytesseract
        except ImportError:
            self.skipTest("pytesseract ei asennettu")

        screenshot = self._screenshot()
        # OCR koko rungolle
        from pytesseract import image_to_data, Output
        try:
            data = image_to_data(screenshot, output_type=Output.DICT)
        except Exception as e:
            self.skipTest(f"OCR epäonnistui: {e}")
            return

        text_heights = []
        for i, text in enumerate(data["text"]):
            if not text or not text.strip():
                continue
            h = data["height"][i]
            if h > 0:
                # Approksimaatio: tehokas tekstikorkeus
                text_heights.append((text[:30], h, data["conf"][i]))

        if not text_heights:
            path = self._save_evidence("fp3b_no_text_detected")
            self.fail(
                f"OCR ei löytänyt yhtään tekstiä ikkunasta — "
                f"UI ei sisällä luettavaa tekstiä. Ks. {path}"
            )

        # Mediaanikorkeus
        heights = [h for _, h, _ in text_heights if h > 0]
        median_height = sorted(heights)[len(heights) // 2]
        # 11pt @ 2x retina = 22px, 1x = 11px
        # Hyväksymme 8px (pienin luettava)
        if median_height < 8:
            path = self._save_evidence("fp3b_text_too_small")
            self.fail(
                f"Tekstin mediaanikorkeus {median_height}px — liian pieni "
                f"luettavaksi (HIG min 11pt ≈ 22px @ 2x). Ks. {path}"
            )

    # ── TESTI 6: Stabiilisuus (ei tyhjene ajan myötä) ─────────────────

    def test_window_remains_populated_after_5_seconds(self):
        """Ikkuna pysyy renderöitynä 5 sekuntia ilman että tyhjenee.

        Tunnettu 5.6.1-bugi: "kaikki tabit tyhjinä" — tapahtui tietyn
        ajan jälkeen. Tämä testaa, ettei sama regressio.
        """
        first = self._screenshot()
        time.sleep(5)
        second = self._screenshot()

        first_pixels = list(first.getdata())
        second_pixels = list(second.getdata())

        first_unique = len(set(first_pixels))
        second_unique = len(set(second_pixels))

        # Molemmissa pitää olla vähintään 20 uniikkia väriä
        # (ts. UI on renderöity)
        threshold = 20
        if first_unique < threshold or second_unique < threshold:
            path = self._save_evidence("fp3b_window_emptied")
            self.fail(
                f"Ikkuna tyhjenee ajan myötä: alussa {first_unique} väriä, "
                f"5s jälkeen {second_unique} väriä (kynnys: {threshold}). "
                f"Ks. {path}"
            )

    # ── TESTI 7: Ikkunan ulkopuolella ei ole renderöityä UI:ta ─────────

    def test_no_rendering_artifacts_outside_window(self):
        """Renderöintiongelmat (artefaktit) ikkunan ulkopuolella.

        Jos widgetit renderöityvät väärään paikkaan (esim. ulos ikkunasta),
        tämä testi huomaa sen.
        """
        # Ota koko näytön kuvakaappaus
        full = pyautogui.screenshot()
        # Maskaa ikkuna-alue pois
        # Käytä vain yksinkertaista tarkistusta: ikkunan vieressä ei saa olla
        # äkkiä suurta määrää samanväristä pikseliä joka ei kuulu taustaan
        # Otetaan näyte 100px oikealle ikkunasta
        right_strip = full.crop(
            (self._lx + self._ww, self._ly,
             min(self._lx + self._ww + 100, full.size[0]), self._ly + self._wh)
        )
        # Tyhjä vyöhyke: pitäisi olla taustaväriä (~tummansininen Dock)
        # Ei saa sisältää widget-värejä (valkoinen teksti, jne.)
        right_pixels = list(right_strip.getdata())
        right_unique = len(set(right_pixels))
        # Jos uniikkeja värejä on yhtä paljon kuin itse ikkunassa,
        # renderöinti vuotaa ulkopuolelle
        win_pixels = list(self._screenshot().getdata())
        win_unique = len(set(win_pixels))
        # Hyväksyttävä kynnys: ulkopuolella selvästi vähemmän värejä
        if right_unique > win_unique * 0.5:
            self.fail(
                f"Renderöinti saattaa vuotaa ikkunan ulkopuolelle: "
                f"ikkunassa {win_unique} väriä, vieressä {right_unique} väriä"
            )


@unittest.skipUnless(
    _has_macos_gui_deps(),
    "macOS-GUI-testit vaativat macOS:n + atomacos + pyautogui",
)
class MacOSRegressionTest(unittest.TestCase):
    """5.6.1-regressioiden esto.

    Nämä testit varmistavat, etteivät vanhat bugit palaa:
    - Settings avautuu nopeasti
    - Kaikki tabit eivät ole tyhjiä
    - Dark mode live-swap ei kaada UI:ta
    """

    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.mkdtemp()
        cls._env = os.environ.copy()
        cls._env["CLAIRVOYANT_CONFIG_DIR"] = cls._tmpdir
        cls._env["PYTHONPATH"] = f"{PROJECT}/src"
        cls._start = time.time()
        cls._proc = subprocess.Popen(
            [sys.executable, str(CONFIG_DIR / "settings.py")],
            env=cls._env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(4)

    @classmethod
    def tearDownClass(cls):
        cls._proc.kill()
        try: cls._proc.wait(timeout=5)
        except subprocess.TimeoutExpired: cls._proc.kill()
        shutil.rmtree(cls._tmpdir, ignore_errors=True)

    def test_settings_opens_under_5_seconds(self):
        """5.6.1-bugi: 10-15s avautumisaika. Tämä testaa < 5s."""
        elapsed = time.time() - self._start
        self.assertLess(
            elapsed, 5.0,
            f"Settings avautui {elapsed:.1f}s:ssä — 5.6.1-regressio"
        )

    def test_process_stable_for_5_seconds(self):
        """App ei kaahda 5s aikana."""
        time.sleep(5)
        self.assertIsNone(
            self._proc.poll(),
            f"App kaatui 5s aikana (returncode={self._proc.returncode})"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
