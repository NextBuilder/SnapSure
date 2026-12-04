<p align="center">
  <img src=".github/assets/hero.png" alt="SnapSure: tool-change health for the Snapmaker U1, shown in Safari on a Mac and on an iPhone" width="100%">
</p>

<p align="center">
  <a href="https://github.com/NextBuilder/SnapSure/actions/workflows/ci.yml"><img src="https://github.com/NextBuilder/SnapSure/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/Snapmaker-U1-1F6FFF" alt="Snapmaker U1">
  <img src="https://img.shields.io/badge/python-3.10%2B-0E1525" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/license-all%20rights%20reserved-5E6672" alt="All rights reserved">
</p>

<p align="center">
  <a href="https://nextbuilder.github.io/SnapSure/"><b>Live demo</b></a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#overview">Overview</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#features">Features</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#getting-started">Getting started</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#how-it-works">How it works</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#roadmap">Roadmap</a>
</p>

<br>

## Overview

**SnapSure** keeps an eye on the four toolheads of your **Snapmaker U1**. It watches every tool change, gives each toolhead a health score, warns you before one fails, and walks you through getting a paused print going again.

The U1's toolchanger is what makes it special, and a single bad swap can end a 20-hour print. The printer already notices a failed swap and retries it. What it can't tell you is that a toolhead is **getting worse**, which one it is, why, or what to fix. SnapSure answers all four.

Nothing is flashed or modified. SnapSure reads the information your U1 already shares on your network, and the app works on any phone or computer.

<br>

## Features

### Health for every toolhead

<img src=".github/assets/phone.png" alt="SnapSure on iPhone: the device view, a toolhead's details and the guided recovery checklist" width="100%">

Each toolhead gets a score from 0 to 100, built from five things the U1 reports:

| Signal | What it means |
|---|---|
| **Latch time** | How long the toolhead takes to lock on, compared with its own healthy baseline |
| **Retries** | Swaps the printer had to try again |
| **Failed swaps** | Swaps that stopped the print |
| **Contact drops** | Moments the toolhead lost its electrical contact while printing |
| **Wear** | Swaps since the last maintenance, against Snapmaker's interval |

Scores are grouped as **Healthy** (85+), **Watch** (65–84) and **Service** (below 65). SnapSure also forecasts how many printing hours are left before each toolhead needs care.

### Fixes in plain language

<img src=".github/assets/fixes.png" alt="SnapSure in Safari on a Mac: a fix explaining that the latch is getting weaker, with four steps and a Snapmaker Wiki link" width="100%">

When something is wrong, SnapSure names the likely cause and gives you the steps, from cleaning the pogo pins to re-greasing the steel balls, with a link to the matching guide on the Snapmaker Wiki.

### Guided recovery

When a swap fails and the print pauses, SnapSure shows a live checklist of every toolhead. **Resume safely** only unlocks once each one is back on its dock or latched to the carriage, and the printer checks again before it resumes.

### And more

| Feature | What it does |
|---|---|
| **Works with any U1** | Reads Moonraker, so there is nothing to install on the printer |
| **Feels native on Apple devices** | Add it to your iPhone Home Screen or the Mac Dock and it opens like an app, full screen and clear of the Dynamic Island |
| **Remembers each toolhead** | Learned baselines survive restarts |
| **Digital twin** | A simulated U1 for trying SnapSure, and testing it, without a printer |
| **Safe by design** | SnapSure never moves the printer. Recovery is gated by checks on both sides |

<br>

## Getting started

You need Python 3.10 or newer, and your U1 on the same network.

```bash
git clone https://github.com/NextBuilder/SnapSure.git
cd SnapSure
pip install .
```

**Connect your U1**

```bash
snapsure run --printer 192.168.1.50
```

Use your U1's IP address, then open `http://<this-computer>:7130` on any phone or computer on your network.

To use it like an app, tap **Share → Add to Home Screen** in Safari on iPhone, or choose **File → Add to Dock** in Safari on a Mac.

**No printer? Try the digital twin**

```bash
snapsure twin --speed 50
snapsure run --printer 127.0.0.1:7125
```

This plays a 13-hour, four-colour print in which one toolhead's latch slowly weakens, another starts losing contact and a third nears its maintenance interval.

**Optional: recovery macros**

[`klipper/snapsure.cfg`](klipper/snapsure.cfg) adds two macros. `SNAPSURE_CHECK` reports whether every toolhead is seated, and `SNAPSURE_SAFE_RESUME` resumes a paused print only when they are. They power the **Resume safely** button; everything else in SnapSure works without them.

> [!NOTE]
> The macros are tested against the digital twin and Klipper's template engine, and real-U1 validation is next on the [roadmap](#roadmap). Adding them needs access to the U1's Klipper configuration, which usually means community firmware. Damage caused by third-party firmware isn't covered by the U1 warranty, so read Snapmaker's [third-party firmware notice](https://forum.snapmaker.com/t/third-party-firmware-risk-and-important-notice/40526) first.

<br>

## How it works

<img src=".github/assets/how.png" alt="The Snapmaker U1 sends dock signals to SnapSure Core, which tracks swaps, scores each toolhead and names the fix, then shows live health in the SnapSure App" width="100%">

Every U1 toolhead reports whether it is on its dock or on the carriage, through three sensor pins, plus lifetime counts of swaps, retries and errors. SnapSure measures how long each toolhead takes to settle during every swap, learns that toolhead's own normal, and watches for drift, retries and contact drops. The full model, every threshold and where each number comes from are in [How SnapSure works](docs/how-it-works.md).

| Part | What it is |
|---|---|
| `snapsure/tracker.py` | Turns the printer's status updates into swaps, contact drops and faults |
| `snapsure/health.py` | Per-toolhead score, latch baseline and forecast |
| `snapsure/diagnose.py` | Causes, step-by-step fixes and Snapmaker Wiki links |
| `snapsure/engine.py` | Brings it together and keeps the timeline |
| `snapsure/moonraker.py` | Connects to the U1 and follows its updates |
| `snapsure/server.py` | Serves the app and its live connection |
| `snapsure/twin.py` | The U1 digital twin and its failure scenarios |
| `snapsure/web` | The SnapSure app |
| `klipper` | Optional macros for the printer |
| `docs` | How it works, the digital twin and DockSense |
| `tests` | Unit, end-to-end and in-browser tests |

<br>

## Tests

```bash
pip install -e ".[dev,browser]"
python -m playwright install chromium webkit
pytest
```

80 tests run on every change, across Python 3.10, 3.12 and 3.13:

| Area | What is checked |
|---|---|
| Health and diagnosis | Scoring, baselines, forecasts and every fix rule |
| Tracker | Swaps, retries, contact drops, faults and recovery |
| Scenarios | A healthy U1 stays quiet; a weakening toolhead is flagged more than 5 hours before it fails |
| Recovery | End to end over the network: resume is refused until every toolhead is seated, then the print recovers |
| Macros | `SNAPSURE_SAFE_RESUME` rendered with Klipper's template engine for every dock state |
| App | Runs in Chromium: tabs, toolhead details, fixes, recovery, phone layout and live mode against the twin |
| Safari | Runs in WebKit, the engine behind Safari: iPhone 15 Pro in portrait and landscape, Dynamic Island and Home indicator spacing, Mac Safari and Home Screen app setup |

<br>

## Roadmap

- [x] Tool-change tracker, health score, forecast and diagnosis
- [x] SnapSure app for phone and desktop
- [x] U1 digital twin and end-to-end tests
- [x] Guided recovery with safe-resume macros
- [ ] Validate on a real U1 and tune scores with measured data
- [ ] DockSense: an optional board with a sensor at each dock for millisecond swap timing ([design notes](docs/docksense.md))
- [ ] Automatic pick-and-park calibration

<br>

## Credits

SnapSure reads data published by Snapmaker's open-source U1 firmware ([u1-klipper](https://github.com/Snapmaker/u1-klipper), [u1-moonraker](https://github.com/Snapmaker/u1-moonraker)) and links fixes to the [Snapmaker Wiki](https://wiki.snapmaker.com/en/snapmaker_u1). Snapmaker U1 product images in `snapsure/web/assets` and `.github/assets` are © Snapmaker and used with permission.

SnapSure is an independent project. It is not made, affiliated with or endorsed by Snapmaker.

<br>

## License

SnapSure is published so you can read and review it, but all rights are reserved. Copying, modifying or redistributing any part of it needs written permission. See [LICENSE](LICENSE).

Found a security problem? Please report it privately, as described in the [security policy](SECURITY.md).

<br>

<p align="center">
  <sub>© 2026 Kishan Pratap Singh. All rights reserved. Designed by <b>Next Design</b>.</sub>
</p>
