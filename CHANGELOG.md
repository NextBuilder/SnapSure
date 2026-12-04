# Changelog

## 0.1.0

- SnapSure Core: tool-change tracker, per-toolhead health score, forecast and diagnosis for the Snapmaker U1, over Moonraker.
- SnapSure App: device view with the U1 and its four toolheads, fixes, activity and guided recovery. Works on phone and desktop, and installs to the iPhone Home Screen or the Mac Dock like a native app.
- U1 digital twin: a simulated U1 that speaks Moonraker, with healthy and failure scenarios.
- Klipper macros: `SNAPSURE_CHECK` and `SNAPSURE_SAFE_RESUME` (experimental).
- 80 automated tests, including the app in Chromium and in WebKit, the engine behind Safari.
