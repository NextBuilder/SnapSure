# Changelog

## Unreleased

- SnapSure is now open source: the software under AGPL-3.0 and the DockSense hardware under CERN-OHL-S-2.0. See NOTICE.md.
- DockSense in SnapSure: a card for the four docks with seating depth and park and pick timing, the same in each toolhead's details, fixes for a shallow or slow dock, and a phone alert when a toolhead sits shallow. Set the Hub's address in Settings or with `snapsure run --docksense`.
- DockSense Hub firmware for the ESP32-S3-Tiny: reads the four TMAG5273 sensors, times every park and pick, and streams them over Wi-Fi.
- The digital twin now plays a DockSense Hub too, and the demo shows T2 sinking on its dock as its latch weakens.
- DockSense Rev A hardware: KiCad 10 projects for the Hub (ESP32-S3) and the Sensor (TMAG5273, four address versions), with Gerbers, BOMs, placement files, schematic PDFs and renders in `hardware/docksense`.

## 0.2.0

- Print check: choose a G-code file, or one on the U1, and see whether every toolhead will make it. Runs by itself when a print starts.
- Maintenance log: log a repair and SnapSure confirms within 25 swaps whether it worked. A full service resets wear for that toolhead only.
- Phone alerts through ntfy when a toolhead needs care, a print pauses or resumes, a check finds a risk, or a fix is confirmed.
- Setup and settings in the app: find the U1 on the network, connect, name it and set up alerts. `snapsure run` no longer needs `--printer`.
- The demo now follows the whole story: a toolhead fails, the fixes are logged and each one is confirmed on the next print.
- 138 automated tests.

## 0.1.0

- SnapSure Core: tool-change tracker, per-toolhead health score, forecast and diagnosis for the Snapmaker U1, over Moonraker.
- SnapSure App: device view with the U1 and its four toolheads, fixes, activity and guided recovery. Works on phone and desktop, and installs to the iPhone Home Screen or the Mac Dock like a native app.
- U1 digital twin: a simulated U1 that speaks Moonraker, with healthy and failure scenarios.
- Klipper macros: `SNAPSURE_CHECK` and `SNAPSURE_SAFE_RESUME` (experimental).
- 80 automated tests, including the app in Chromium and in WebKit, the engine behind Safari.
