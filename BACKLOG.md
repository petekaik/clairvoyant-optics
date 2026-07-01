# BACKLOG

## v5.6.3 — In Progress (2026-07-01) — SDLC Bug-Leak Fix

> **WSJF-priorisointi** (kriittisyys / työmäärä / riski-vs-hyöty):
> FP-1 (6.2) → FP-4 (3.0) → FP-2 (4.4) → FP-3 (2.4) → FP-5 (0.75)
>
> **Tila 2026-07-01:** FP-1, FP-2, FP-3, FP-4, FP-5 — KAIKKI DONE. 113 uutta testiä.

### FP-1 — Web dashboard UI -testaus oikealla UI:lla (WSJF 6.2) ✅ DONE
- [x] Jinja2-templaatit (base.html, index.html)
- [x] Staattiset tiedostot (dashboard.css, dashboard.js)
- [x] Template-render FastAPI:hin
- [x] UI-testit (21 testiä)
- [x] Playwright-testit (23 testiä)
- [x] CI-workflow päivitetty
- [x] **Hyväksymiskriteeri:** 44/44 PASS, 3 source-of-truth -tarkistusta

### FP-4 — State machine + IPC + config mapping -regressiosuojaus (WSJF 3.0) ✅ DONE
- [x] 38 testiä: state machine -transitiot, key-to-section mapping,
      key-to-ipc-key, type coercion, property round-trip
- [x] Estää 5.3.1-tyyppisen "11 EXTRA bugia" -toiston

### FP-2 — HIG / accessibility -testit (WSJF 4.4) ✅ DONE
- [x] 20 testiä: Dynamic Type (100% → 300%), WCAG AA kontrasti dark/light,
      prefers-color-scheme, ARIA-labelit, focus-järjestys, reduced motion,
      semanttinen rakenne (banner/main/contentinfo)

### FP-3 — macOS GUI -testit CI:hin (WSJF 2.4) ✅ DONE
- [x] 5 testiä: ikkunan avautumisaika, koko, positio, renderöinti, stabiilius
- [x] CI-workflow: vain macos-latest runnerilla
- [x] atomacos + pyautogui + pyobjc-framework-Quartz -asennus CI:ssä

### FP-5 — Web dashboard real-time stream + per-kamera testinapit (WSJF 0.75) ✅ DONE
- [x] Per-kamera Test-nappi UI:ssa
- [x] POST /api/cameras/<name>/test -endpoint
- [x] IPC-kutsu daemonille (graceful fallback kun ei käynnissä)
- [x] 6 testiä: endpoint, IPC-välitys, UI-napin toiminta

## v5.7.0 — Next (2026-05-19)

- **Data-säiliöt** — Tietokantapohjainen eventtihistoria (SQLite), detektioiden ja tunnistusten tallennus historian katseluun
- **Web dashboard UI-päivitys** — Real-time stream + detektio overlay, per-kamera testipainikkeet (FP-5 kattaa testiautomaation, tämä kattaa itse toteutuksen)
- **MQTT-integraatio** — Home Assistant -yhteensopivuus, `src/integration/` käyttöönotto (UI-valmis)
- **Telemetry** — Käyttöstatistiikka ja virheenseuranta (opt-in)
- **macOS 15 (Sequoia) optimoinnit** — `WindowServer`-viiveet, `LSUIElement`-käyttäytyminen

## Valmiit (Done)

- ✅ **v5.6.1** — Settings-ikkunan hidas avaus (10-15s → ~0.3s) ja tyhjät tabit korjattu. IPC timeout 5→1.5s, PyObjC lazy 2s init window mapped. Canvas width: _content_frame.winfo_width() guard <50→400 (korvaa rikkinäisen winfo_width() Tk 8.6:lla). Nimeäminen: kaikilla ajettavilla komponenteilla `clairvoyant_`-etuliite. macOS GUI-testit atomacos+pyautogui (3/3 PASS). Playwright E2E web dashboardille (7/7 PASS). 17/17 testiä läpi.
- ✅ **v5.6.0** — Camera Manager (OpenCV HLS), ML Manager (YOLOv8+InsightFace), Model download UI, Face enrollment UI, IPC handlerit, FaceDatabase parannukset, puuttuvat config-kentät
- ✅ **v5.5.0** — API Server statusindikaattori, Apple HIG -napit, Settings.app ikoni, clairvoyant_web_dashboard.py bundlessa
- ✅ **v5.4.0** — Web Dashboard hot reload, ConfigStore.on_change, YAML string representer, Home WiFi UX
- ✅ **v5.3.2** — UAT v5.3.1 4 bugia: Sounds, DND YAML, Home WiFi UX, API Server config
- ✅ **v5.3.1** — Config mapping fix (11 EXTRA bugs: IPC key mapping, section-aware YAML, type coercion)
- ✅ **v5.3.0** — Auto-Update / Error Reporting config persistence fix (telemetry section mapping)
- ✅ **v5.2.0** — LaunchAgent plist automation, API Host/Port persistence fix, Test Notification/Alert buttons, live dark mode thread-safety
- ✅ **v5.1.0** — Service-oriented architecture: IPC-daemon, HIG settings, dark mode, camera persist, Launch at Login, API Host/Port hot reload, home_ssids persistenssi
- ✅ **v2.2.0** — Error reporting to GitHub Issues, auto-DevOps loop
- ✅ **v2.1.0** — DMG packaging, auto-update, web dashboard test buttons
- ✅ **v2.0.0** — macOS Photos.app integration, native notifications, menubar app, web dashboard, Home Assistant MQTT
