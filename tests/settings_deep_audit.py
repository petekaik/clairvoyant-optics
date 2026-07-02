#!/usr/bin/env python3
"""Settings-ikkunan syvällinen analyysi: fontit, layout, accessibility.

Käyttää macOS Accessibility API:a (atomacos) ja vision OCR:ää
fonttikokojen, spacing:n ja rakenteen mittaamiseen.
"""

import os
import re
import subprocess
import sys
from pathlib import Path
from collections import Counter

import atomacos

try:
    import Vision  # type: ignore
    from Quartz import (  # type: ignore
        CGImageSourceCreateWithURL,
        CGImageSourceCreateImageAtIndex,
        CGImageGetWidth,
        CGImageGetHeight,
    )
    HAS_VISION = True
except ImportError:
    HAS_VISION = False

try:
    from pytesseract import image_to_data, Output  # type: ignore
    import pytesseract
    from PIL import Image
    HAS_TESSERACT = True
except ImportError:
    HAS_TESSERACT = False


def get_settings_window():
    pids = [int(l.split()[0]) for l in os.popen("pgrep -f settings.py").read().strip().split("\n") if l.strip()]
    if not pids:
        return None
    app = atomacos.getAppRefByPid(pids[0])
    if not app or not app.windows():
        return None
    return app.windows()[0]


def dump_accessibility_tree(window, max_depth=8):
    """Käy läpi ikkunan AX-puu ja kerää elementit + koot."""
    elements = []
    def recurse(el, depth=0, role_path=""):
        if depth > max_depth:
            return
        try:
            role = el.AXRole if hasattr(el, "AXRole") else "?"
            role_path_new = f"{role_path}/{role}"
            info = {"role": role, "path": role_path_new, "depth": depth}

            # Sijainti ja koko
            try:
                pos = el.AXPosition
                info["x"] = int(pos.x)
                info["y"] = int(pos.y)
            except Exception:
                info["x"] = None
                info["y"] = None
            try:
                size = el.AXSize
                info["w"] = int(size.width)
                info["h"] = int(size.height)
            except Exception:
                info["w"] = None
                info["h"] = None

            # Teksti ja label
            try:
                title = el.AXTitle
                if title:
                    info["title"] = title[:80]
            except Exception:
                pass
            try:
                value = el.AXValue
                if value is not None:
                    info["value"] = str(value)[:80]
            except Exception:
                pass

            elements.append(info)

            # Lapsi
            try:
                for child in el.AXChildren:
                    recurse(child, depth + 1, role_path_new)
            except Exception:
                pass
        except Exception:
            pass
    recurse(window)
    return elements


def ocr_font_sizes(image_path):
    """OCR + bounding box -analyysi fonttikokojen arviointiin."""
    if not HAS_TESSERACT:
        return None
    try:
        data = image_to_data(Image.open(image_path), output_type=Output.DICT)
        sizes = []
        for i, text in enumerate(data["text"]):
            if not text or not text.strip():
                continue
            h = data["height"][i]
            # Approksimaatio: fonttikoko on noin 0.75x character height
            # Tesseract palauttaa korkeuden pikseleinä
            approx_pt = h * 0.75 / 2  # oletus: 2x retina
            if 6 < approx_pt < 40:
                sizes.append((text[:30], round(approx_pt, 1), h))
        return sizes
    except Exception as e:
        return f"OCR-virhe: {e}"


def main():
    print("=" * 70)
    print("CLAIRVOYANT-OPTICS — SYVÄLLINEN VISUAALINEN ANALYYSI")
    print("=" * 70)
    print()

    win = get_settings_window()
    if not win:
        print("❌ Settings-ikkunaa ei löydy")
        sys.exit(1)

    pos = win.AXPosition
    size = win.AXSize
    print(f"📐 Ikkuna: {int(size.width)}×{int(size.height)} @ ({int(pos.x)},{int(pos.y)})")
    print(f"📝 Title: {win.AXTitle!r}")
    print()

    # Accessibility-puu
    print("=" * 70)
    print("1. ACCESSIBILITY-PUU (AX-tree)")
    print("=" * 70)
    print()
    elements = dump_accessibility_tree(win)
    print(f"Elementtejä yhteensä: {len(elements)}")
    print()

    # Roolijakauma
    roles = Counter(e["role"] for e in elements)
    print("Roolijakauma:")
    for role, count in roles.most_common(15):
        print(f"  {role:<30} {count:>4}")
    print()

    # Interaktiiviset elementit ja niiden koot
    print("=" * 70)
    print("2. INTERAKTIIVISET ELEMENTIT JA KOOT")
    print("=" * 70)
    print()
    interactive_roles = {"AXButton", "AXCheckBox", "AXTextField", "AXComboBox",
                         "AXSlider", "AXPopUpButton", "AXTab", "AXTabGroup",
                         "AXRadioButton", "AXMenu", "AXMenuItem"}
    interactive = [e for e in elements if e.get("role") in interactive_roles]
    print(f"Interaktiivisia elementtejä: {len(interactive)}")
    print()

    # Mittaa korkeudet (touch target -analyysi)
    heights = []
    for e in interactive:
        if e.get("h") and e["h"] > 0:
            heights.append((e.get("title", e.get("value", "?"))[:40], e["h"], e.get("role")))
    heights.sort(key=lambda x: x[1])

    print(f"{'Element':<42} {'Korkeus (px)':<14} {'Touch target':<14} {'Rooli'}")
    print("-" * 100)
    small_targets = 0
    for title, h, role in heights[:30]:
        # 22pt = 44px @ 2x retina, joten tämä on vertailukohta
        target_status = "✅ OK" if h >= 22 else "❌ LIAN PIENI"
        if h < 22:
            small_targets += 1
        print(f"{title:<42} {h:<14} {target_status:<14} {role}")
    print()
    if small_targets:
        print(f"⚠️  {small_targets} interaktiivista elementtiä alle 22px (HIG min)")
    print()

    # Tekstielementit
    print("=" * 70)
    print("3. TEKSTIELEMENTIT")
    print("=" * 70)
    print()
    text_elements = [e for e in elements if e.get("role") in ("AXStaticText", "AXHeading", "AXLabel")]
    print(f"Tekstielementtejä: {len(text_elements)}")
    print()
    if text_elements:
        print(f"{'Teksti':<50} {'Koko (px)':<12} {'Sijainti'}")
        print("-" * 80)
        for e in text_elements[:25]:
            t = e.get("title", e.get("value", "?"))[:48]
            h = e.get("h", 0)
            x = e.get("x", "?")
            y = e.get("y", "?")
            print(f"{t:<50} {h:<12} ({x},{y})")
    print()

    # OCR fonttikoko
    print("=" * 70)
    print("4. OCR FONT-KOKO-ANALYYSI")
    print("=" * 70)
    print()
    img_path = "/tmp/settings-ikkkuna.png"
    if Path(img_path).exists():
        print(f"Kuva: {img_path}")
        if HAS_TESSERACT:
            print("Ajaa Tesseract OCR:ää...")
            result = ocr_font_sizes(img_path)
            if isinstance(result, list) and result:
                # Ryhmittele fonttikoon mukaan
                size_counter = Counter(round(s) for _, s, _ in result)
                print()
                print("Löydetyt fonttikoot (arvio, px):")
                for sz, count in sorted(size_counter.items(), reverse=True):
                    print(f"  ~{sz}px: {count} tekstielementtiä")
                print()
                # Näytä esimerkkejä jokaisesta koosta
                print("Esimerkkejä:")
                seen = set()
                for text, sz, h in sorted(result, key=lambda x: -x[1]):
                    if round(sz) not in seen:
                        seen.add(round(sz))
                        print(f"  ~{round(sz)}px: {text!r}")
                        if len(seen) >= 6:
                            break
            else:
                print(f"OCR ei onnistunut: {result}")
        else:
            print("⚠️  pytesseract ei asennettu — ohitetaan OCR")
    print()

    # Yhteenveto
    print("=" * 70)
    print("5. JOHTOPÄÄTÖS")
    print("=" * 70)
    print()
    print("Tämä analyysi mittaa:")
    print("  ✓ Elementtien koot (touch target -analyysi)")
    print("  ✓ Elementtien lukumäärä ja roolijakauma")
    print("  ✓ Tekstielementtien mitat")
    print("  ✓ OCR-pohjainen fonttikoko-arvio")
    print()
    print("Tämä analyysi EI mittaa:")
    print("  ✗ Visuaalista ilmettä (vaatisi asiantuntijan silmät)")
    print("  ✗ Typografista hierarkiaa (vaatisi font-weight + size -parit)")
    print("  ✗ Käyttäjäkokemusta (vaatisi käyttäjätestausta)")
    print()
    print("Luotettava arvio Apple/Google-normien noudattamisesta")
    print("vaatii IHAN-SILMÄL-LÄPIKÄYNNIN kokeneen UI-suunnittelijan")
    print("toimesta, EI pelkästään automaattimittauksia.")
    print()


if __name__ == "__main__":
    main()
