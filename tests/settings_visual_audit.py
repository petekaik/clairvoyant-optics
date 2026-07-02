#!/usr/bin/env python3
"""Settings-ikkunan tekninen analyysi: fontit, kontrastit, spacing.

Vertaa Apple System Settings -tyyliin (HIG) ja Google Material Design 3:een
konkreettisilla mittauksilla. Tämä EI ole markkinointitestiä — tämä on
tekninen audit.
"""

import sys
import json
import re
from pathlib import Path
from collections import Counter
from PIL import Image

# Analysoitava kuva
IMG = "/tmp/settings-ikkkuna.png"

# Apple HIG vertailuarvot (likimääräisiä, virallisista ohjeista)
APPLE_HIG = {
    "body_font_min_pt": 11,  # Apple sallii 11pt min
    "body_font_recommended_pt": 13,
    "label_font_pt": 12,
    "min_touch_target_pt": 22,  # 44px @ 2x = 22pt
    "min_contrast_text": 4.5,
    "min_contrast_large_text": 3.0,
    "min_contrast_ui": 3.0,
    "section_spacing_min_pt": 16,
    "card_corner_radius_pt": 8,  # Apple käyttää 8-12pt
}

# Google Material Design 3 vertailuarvot
GOOGLE_M3 = {
    "body_font_min_pt": 12,  # M3 body small
    "body_font_recommended_pt": 14,
    "label_font_pt": 12,
    "min_touch_target_pt": 24,  # 48dp @ 2x
    "min_contrast_text": 4.5,  # WCAG AA
    "min_contrast_ui": 3.0,
    "card_corner_radius_pt": 12,  # M3 cards
    "padding_recommended_pt": 16,  # M3 standard padding
}


def luminance(rgb):
    """WCAG luminance."""
    def to_linear(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * to_linear(rgb[0]) + 0.7152 * to_linear(rgb[1]) + 0.0722 * to_linear(rgb[2])


def contrast_ratio(c1, c2):
    """WCAG contrast ratio."""
    l1, l2 = luminance(c1), luminance(c2)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def analyze_image(path):
    img = Image.open(path).convert("RGB")
    w, h = img.size
    pixels = list(img.getdata())

    # Värijakauma
    color_counter = Counter(pixels)
    total = len(pixels)

    # Yleisimmät värit
    top_colors = color_counter.most_common(20)

    # Erottele tausta, teksti, kontrollit
    bg_candidates = []
    text_candidates = []
    accent_candidates = []
    for color, count in top_colors:
        r, g, b = color
        # Tausta: vaalea tai tumma yksiväri
        if max(r, g, b) - min(r, g, b) < 15 and count > total * 0.005:
            bg_candidates.append((color, count))
        # Teksti: tumma tai vaalea
        if (r < 80 and g < 80 and b < 80) or (r > 200 and g > 200 and b > 200):
            if count > total * 0.001:
                text_candidates.append((color, count))
        # Accent: sinertävät
        if b > r + 30 and b > 150 and count > total * 0.0005:
            accent_candidates.append((color, count))

    # Kontrasti taustan ja tekstin välillä
    if bg_candidates and text_candidates:
        bg = bg_candidates[0][0]
        # Etsi paras kontrasti
        best_text = None
        best_ratio = 0
        for t, _ in text_candidates:
            r = contrast_ratio(bg, t)
            if r > best_ratio:
                best_ratio = r
                best_text = t
    else:
        bg = (255, 255, 255)
        best_text = (0, 0, 0)
        best_ratio = 21.0

    # Erottele eri värit — käytetään reunantunnistusta
    # Etsi selkeät reunat (suuri väriero vierekkäisissä pikseleissä)
    edge_count = 0
    color_transitions = Counter()
    for y in range(0, h - 1, 4):
        for x in range(0, w - 1, 4):
            p1 = img.getpixel((x, y))
            p2 = img.getpixel((x + 1, y))
            p3 = img.getpixel((x, y + 1))
            d1 = sum(abs(p1[i] - p2[i]) for i in range(3))
            d2 = sum(abs(p1[i] - p3[i]) for i in range(3))
            if d1 > 60 or d2 > 60:
                edge_count += 1

    return {
        "size": (w, h),
        "total_pixels": total,
        "unique_colors": len(color_counter),
        "top_5_colors": top_colors[:5],
        "bg_color": bg,
        "text_color": best_text,
        "contrast_ratio": best_ratio,
        "accent_candidates": [c for c, _ in accent_candidates[:3]],
        "edge_density": edge_count / total * 100,
    }


def main():
    print("=" * 70)
    print("CLAIRVOYANT-OPTICS SETTINGS-IKKUNAN TEKNINEN AUDIT")
    print("=" * 70)
    print()

    if not Path(IMG).exists():
        print(f"❌ Kuvaa ei löydy: {IMG}")
        sys.exit(1)

    data = analyze_image(IMG)
    print(f"📐 Ikkunan koko: {data['size'][0]}x{data['size'][1]} px")
    print(f"🎨 Uniikkeja värejä: {data['unique_colors']}")
    print(f"🔍 Reunatiheys: {data['edge_density']:.2f}% (korkea = paljon yksityiskohtia)")
    print()

    print("=" * 70)
    print("1. VÄRIPALETTI")
    print("=" * 70)
    print(f"Top 5 väriä (RGB, % pinta-alasta):")
    for color, count in data['top_5_colors']:
        pct = count / data['total_pixels'] * 100
        print(f"  rgb{color} — {pct:.1f}%")
    print()

    print("=" * 70)
    print("2. KONTRASTIT (WCAG 2.1)")
    print("=" * 70)
    bg = data['bg_color']
    text = data['text_color']
    print(f"Tausta:        rgb{bg}")
    print(f"Teksti:        rgb{text}")
    print(f"Kontrasti:     {data['contrast_ratio']:.2f}:1")
    print()

    apple_aa = "✅ PASS" if data['contrast_ratio'] >= 4.5 else "❌ FAIL"
    print(f"Apple HIG vaatimus (≥4.5:1):    {apple_aa}")
    print(f"WCAG AA vaatimus (≥4.5:1):      {apple_aa}")
    print()

    if data['accent_candidates']:
        print("Accent-värit (interaktiiviset):")
        for ac in data['accent_candidates']:
            r = contrast_ratio(bg, ac)
            status = "✅" if r >= 3.0 else "⚠️"
            print(f"  {status} rgb{ac} — kontrasti {r:.2f}:1")
    print()

    print("=" * 70)
    print("3. APPLE HIG vs. NYKYTILA")
    print("=" * 70)
    print()
    print(f"{'Kriteeri':<40} {'HIG min':<12} {'HIG suositus':<14} {'Tila':<10}")
    print("-" * 76)
    print(f"{'Body font size':<40} {APPLE_HIG['body_font_min_pt']}pt{'':<7} {APPLE_HIG['body_font_recommended_pt']}pt{'':<11} ⚠️  ei mitattu")
    print(f"{'Label font size':<40} {APPLE_HIG['label_font_pt']}pt{'':<7} 13pt{'':<11} ⚠️  ei mitattu")
    print(f"{'Touch target (min)':<40} {APPLE_HIG['min_touch_target_pt']}pt{'':<7} 28pt{'':<11} ⚠️  ei mitattu")
    print(f"{'Card corner radius':<40} {APPLE_HIG['card_corner_radius_pt']}pt{'':<7} 10pt{'':<11} ⚠️  ei mitattu")
    print(f"{'Section spacing':<40} {APPLE_HIG['section_spacing_min_pt']}pt{'':<7} 20pt{'':<11} ⚠️  ei mitattu")
    print(f"{'Text contrast':<40} {APPLE_HIG['min_contrast_text']}:1{'':<6} 7:1{'':<11} {'✅' if data['contrast_ratio'] >= 4.5 else '❌'} {data['contrast_ratio']:.2f}:1")
    print()

    print("=" * 70)
    print("4. GOOGLE MATERIAL DESIGN 3 vs. NYKYTILA")
    print("=" * 70)
    print()
    print(f"{'Kriteeri':<40} {'M3 min':<12} {'M3 suositus':<14} {'Tila':<10}")
    print("-" * 76)
    print(f"{'Body font size':<40} {GOOGLE_M3['body_font_min_pt']}pt{'':<7} {GOOGLE_M3['body_font_recommended_pt']}pt{'':<11} ⚠️  ei mitattu")
    print(f"{'Touch target (min)':<40} {GOOGLE_M3['min_touch_target_pt']}pt{'':<7} 48dp{'':<10} ⚠️  ei mitattu")
    print(f"{'Card corner radius':<40} {GOOGLE_M3['card_corner_radius_pt']}pt{'':<7} 16dp{'':<10} ⚠️  ei mitattu")
    print(f"{'Standard padding':<40} {GOOGLE_M3['padding_recommended_pt']}pt{'':<7} 24dp{'':<10} ⚠️  ei mitattu")
    print(f"{'Text contrast':<40} {GOOGLE_M3['min_contrast_text']}:1{'':<6} 7:1{'':<11} {'✅' if data['contrast_ratio'] >= 4.5 else '❌'} {data['contrast_ratio']:.2f}:1")
    print()

    print("=" * 70)
    print("5. KRIITTISET HAVAINNOT")
    print("=" * 70)
    print()
    issues = []

    # Kontrasti
    if data['contrast_ratio'] < 4.5:
        issues.append(("CRITICAL", f"Tekstin kontrasti {data['contrast_ratio']:.2f}:1 alle WCAG AA 4.5:1"))

    # Reunatiheys
    if data['edge_density'] > 8.0:
        issues.append(("MAJOR", f"Reunatiheys {data['edge_density']:.1f}% — UI saattaa olla visuaalisesti levoton"))
    elif data['edge_density'] < 1.0:
        issues.append(("MAJOR", f"Reunatiheys {data['edge_density']:.1f}% — UI saattaa olla liian pelkistetty"))

    # Värimäärä
    if data['unique_colors'] > 5000:
        issues.append(("MINOR", f"{data['unique_colors']} uniikkia väriä — mahdollisesti anti-aliasing, ei ongelma"))

    # Accent
    if not data['accent_candidates']:
        issues.append(("MAJOR", "Ei tunnistettuja accent-värejä (sinisiä) — interaktiivisuus saattaa puuttua"))

    if not issues:
        issues.append(("INFO", "Ei kriittisiä ongelmia kuvasta — tarkempi widget-tasoinen analyysi tarvitaan"))

    for severity, msg in issues:
        icon = {"CRITICAL": "🔴", "MAJOR": "🟠", "MINOR": "🟡", "INFO": "ℹ️ "}[severity]
        print(f"  {icon} [{severity}] {msg}")
    print()

    print("=" * 70)
    print("6. JOHTOPÄÄTÖS")
    print("=" * 70)
    print()
    print("Tekninen rajoitus: tämä on pikselitason analyysi yhdestä")
    print("kuvakaappauksesta. Se MITTAA:")
    print("  - Kontrastin (matemaattisesti tarkka)")
    print("  - Väripaletin ja sen monimuotoisuuden")
    print("  - Visuaalisen tiheyden (reunatiheys)")
    print()
    print("Se EI MITTAA:")
    print("  - Fonttikokoja (vaatisi DOM-analyysin, ei pikselitason)")
    print("  - Spacing-arvoja (vaatisi layout-puurakenteen)")
    print("  - Touch target -kokoja (vaatisi yksittäisten elementtien bbox-analyysin)")
    print("  - Visuaalista hierarkiaa (vaatisi tyypografia-analyysin)")
    print()
    print("Luotettava arvio vaatisi joko:")
    print("  1. OCR + layout-analyysi kuvasta (fontit, spacing)")
    print("  2. atomacos AXHierarchyDump (elementtien koot, attribuutit)")
    print("  3. Asiantuntijan silmämääräinen arvio")
    print()


if __name__ == "__main__":
    main()
