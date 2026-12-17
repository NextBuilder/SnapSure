<p align="center">
  <img src=".github/assets/banner.png" alt="SnapSure: know which toolhead fails next. The SnapSure app on a Mac and an iPhone, with the DockSense Hub" width="100%">
</p>

<p align="center">
  <a href="https://github.com/NextBuilder/SnapSure/actions/workflows/ci.yml"><img src="https://github.com/NextBuilder/SnapSure/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/Snapmaker-U1-1F6FFF" alt="Snapmaker U1">
  <img src="https://img.shields.io/badge/python-3.10%2B-0E1525" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/license-AGPL--3.0-1F6FFF" alt="License: AGPL-3.0">
  <img src="https://img.shields.io/badge/hardware-CERN--OHL--S--2.0-5E6672" alt="Hardware: CERN-OHL-S-2.0">
  <a href="https://nextbuilder.github.io/SnapSure/"><img src="https://img.shields.io/badge/live%20demo-open-1DB954" alt="Live demo"></a>
</p>

<p align="center">
  <a href="https://nextbuilder.github.io/SnapSure/"><b>Live demo</b></a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#overview">Overview</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#docksense-hardware">DockSense</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#features">Features</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#getting-started">Getting started</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#how-it-works">How it works</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#roadmap">Roadmap</a>
</p>

<br>

## Overview

**SnapSure** keeps an eye on the four toolheads of your **Snapmaker U1**. It watches every tool change, gives each toolhead a health score, checks each print before it starts, alerts your phone before a toolhead fails, and confirms that your fix actually worked.

The U1's toolchanger is what makes it special, and a single bad swap can end a 20-hour print. The printer already notices a failed swap and retries it. What it can't tell you is that a toolhead is **getting worse**, which one it is, why, or what to fix. SnapSure answers all four.

Nothing is flashed or modified. SnapSure reads the information your U1 already shares on your network, and the app works on any phone or computer.

<table>
  <tr>
    <td width="25%" align="center"><h3>4</h3><sub>toolheads scored live,<br>every swap</sub></td>
    <td width="25%" align="center"><h3>5+ h</h3><sub>early warning before a<br>weakening toolhead fails</sub></td>
    <td width="25%" align="center"><h3>0</h3><sub>changes to your printer.<br>Nothing to flash.</sub></td>
    <td width="25%" align="center"><h3>147</h3><sub>automated tests<br>on every change</sub></td>
  </tr>
</table>

<br>

## DockSense hardware

<img src="hardware/docksense/images/boards.png" alt="DockSense Hub and Sensor boards, top and bottom, in matte black" width="100%">

<h3 align="center">Every dock. Every swap. Measured.</h3>

<p align="center">
  DockSense is SnapSure's own hardware. Four small sensors sit beside the U1's docks and read each toolhead's magnet directly.<br>
  SnapSure no longer just sees that a swap happened. It sees how well it landed.
</p>

<table>
  <tr>
    <td width="33%" valign="top"><b>Seating depth</b><br>How fully every toolhead sits on its dock. Not only whether it is there.</td>
    <td width="33%" valign="top"><b>Millisecond timing</b><br>Every park and every pick, timed at the dock itself.</td>
    <td width="33%" valign="top"><b>A second opinion</b><br>When the printer and DockSense disagree, you know something needs a look.</td>
  </tr>
</table>

<img src="hardware/docksense/images/family.png" alt="One DockSense Hub and four DockSense Sensors" width="100%">

<p align="center"><b>One Hub. Four Sensors. One bus.</b></p>

The **Hub** pairs an ESP32-S3 with USB-C power, a fuse and surge protection, and sends every reading to SnapSure over Wi-Fi. Each **Sensor** carries a TI TMAG5273 3-axis Hall sensor on a board just 12 × 22 mm, and passes the bus on to the next one through a single Qwiic cable. Four versions of the chip give each dock its own address, so the whole set works on one bus with no setup.

In the app, DockSense adds a card for the four docks, the seating depth and park time to each toolhead's details, and a fix when a toolhead starts sitting shallow. Add the Hub's address in **Settings** and it joins in.

Matte black, both sides finished, and ready to order. DockSense is optional, and SnapSure works fully without it. [Explore the DockSense hardware](hardware/docksense/README.md).

<br>

## Features

### Health for every toolhead

<img src=".github/assets/phone.png" alt="SnapSure on iPhone: an alert that T2 needs watching, a print check that says to service T2 first, and a fix confirmed with health 16 to 87" width="100%">

Each toolhead gets a score from 0 to 100, built from five things the U1 reports:

| Signal | What it means |
|---|---|
| **Latch time** | How long the toolhead takes to lock on, compared with its own healthy baseline |
| **Retries** | Swaps the printer had to try again |
| **Failed swaps** | Swaps that stopped the print |
| **Contact drops** | Moments the toolhead lost its electrical contact while printing |
| **Wear** | Swaps since the last maintenance, against Snapmaker's interval |

Scores are grouped as **Healthy** (85+), **Watch** (65–84) and **Service** (below 65). SnapSure also forecasts how many printing hours are left before each toolhead needs care.

### Print check

<img src=".github/assets/check.png" alt="SnapSure in Safari on a Mac: a print check saying to service T2 and T3 before a 480-swap print" width="100%">

Before a long print, choose its G-code file. SnapSure counts every tool change in it and compares each toolhead's share with how many swaps that toolhead has left. You get one clear answer: **Ready to print**, **Should finish**, or **Service T2 first**. The file is read on your device and never uploaded, and when the U1 starts a print, SnapSure checks it by itself.

### Fixes that prove themselves

<img src=".github/assets/fixes.png" alt="SnapSure in Safari on a Mac: a fix explaining that the latch is getting weaker, with four steps and a Snapmaker Wiki link" width="100%">

When something is wrong, SnapSure names the likely cause and gives you the steps, from cleaning the pogo pins to re-greasing the steel balls, with a link to the matching guide on the Snapmaker Wiki. Once you've done it, tap **Log maintenance**. SnapSure measures that toolhead fresh and, within 25 swaps, tells you whether the fix worked: *Fixed. Health 16 → 87*.

### Alerts on your phone

Get a notification when a toolhead needs care, a print pauses, a print check finds a risk, or a fix is confirmed. Alerts go through the free [ntfy](https://ntfy.sh) app for iPhone and Android, with no account needed.

### Guided recovery

When a swap fails and the print pauses, SnapSure shows a live checklist of every toolhead. **Resume safely** only unlocks once each one is back on its dock or latched to the carriage, and the printer checks again before it resumes.

### And more

| Feature | What it does |
|---|---|
| **Works with any U1** | Reads Moonraker, so there is nothing to install on the printer |
| **Set up in the app** | Finds your U1 on the network, and keeps its name, address and alerts in Settings |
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
snapsure run
```

Open `http://<this-computer>:7130` on any phone or computer on your network, tap **Find my U1** (or type its IP address) and SnapSure starts watching. You can also pass the address directly with `snapsure run --printer 192.168.1.50`.

To use it like an app, tap **Share → Add to Home Screen** in Safari on iPhone, or choose **File → Add to Dock** in Safari on a Mac.

**Turn on phone alerts**

Install the ntfy app, open **Settings** in SnapSure, tap **New** to make a private topic, subscribe to it in ntfy, then **Send a test alert**.

**No printer? Try the digital twin**

```bash
snapsure twin --speed 50
snapsure run --printer 127.0.0.1:7125 --docksense 127.0.0.1:7140
```

This plays a 13-hour, four-colour print in which one toolhead's latch slowly weakens, another starts losing contact and a third nears its maintenance interval. The twin also serves the print's G-code, so the print check works too, and plays a DockSense Hub, so you can see each toolhead's seating depth and park timing without the hardware.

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
| `snapsure/preflight.py` | Reads G-code and checks whether each toolhead will make it |
| `snapsure/engine.py` | Brings it together and keeps the timeline |
| `snapsure/moonraker.py` | Connects to the U1 and follows its updates |
| `snapsure/server.py` | Serves the app, its live connection and its API |
| `snapsure/docksense.py` | Seating depth and park timing from the DockSense Hub |
| `snapsure/notify.py` | Phone alerts through ntfy |
| `snapsure/settings.py` | Printer and alert settings, saved next to the data |
| `snapsure/discover.py` | Finds U1 printers on your network |
| `snapsure/twin.py` | The U1 digital twin, its failure scenarios and a DockSense Hub twin |
| `snapsure/web` | The SnapSure app |
| `klipper` | Optional macros for the printer |
| `docs` | How it works, the digital twin and DockSense |
| `hardware/docksense` | DockSense boards: KiCad projects and manufacturing files |
| `tests` | Unit, end-to-end and in-browser tests |

<br>

## Tests

```bash
pip install -e ".[dev,browser]"
python -m playwright install chromium webkit
pytest
```

147 tests run on every change, across Python 3.10, 3.12 and 3.13:

| Area | What is checked |
|---|---|
| Health and diagnosis | Scoring, baselines, forecasts and every fix rule |
| Tracker | Swaps, retries, contact drops, faults and recovery |
| Scenarios | A healthy U1 stays quiet; a weakening toolhead is flagged more than 5 hours before it fails |
| Recovery | End to end over the network: resume is refused until every toolhead is seated, then the print recovers |
| Print check | G-code reading, every status and verdict, and the app's reader matching the engine line for line |
| Maintenance and alerts | Fixes confirmed or called out, wear per toolhead, alerts sent to ntfy without repeats |
| Setup | Finding the twin on the network, connecting from the app and saving settings |
| DockSense | Seating baselines, shallow-seating and slow-park findings, the Hub twin streaming into SnapSure over the network |
| Macros | `SNAPSURE_SAFE_RESUME` rendered with Klipper's template engine for every dock state |
| App | Runs in Chromium: every tab, print check, maintenance log, alerts, settings, recovery, first-run setup and live mode against the twin |
| Safari | Runs in WebKit, the engine behind Safari: iPhone 15 Pro in portrait and landscape, Dynamic Island and Home indicator spacing, Mac Safari and Home Screen app setup |

<br>

## Roadmap

- [x] Tool-change tracker, health score, forecast and diagnosis
- [x] SnapSure app for phone and desktop
- [x] U1 digital twin and end-to-end tests
- [x] Guided recovery with safe-resume macros
- [x] Print check before every print
- [x] Maintenance log that confirms each fix
- [x] Phone alerts through ntfy
- [x] Setup and settings in the app
- [ ] Validate on a real U1 and tune scores with measured data
- [x] DockSense boards designed, Rev A ready to order ([hardware](hardware/docksense/README.md))
- [x] DockSense Hub firmware and DockSense in the app and the digital twin
- [ ] Build DockSense and validate it on a real U1
- [ ] Automatic pick-and-park calibration

<br>

## Credits

SnapSure reads data published by Snapmaker's open-source U1 firmware ([u1-klipper](https://github.com/Snapmaker/u1-klipper), [u1-moonraker](https://github.com/Snapmaker/u1-moonraker)) and links fixes to the [Snapmaker Wiki](https://wiki.snapmaker.com/en/snapmaker_u1). Snapmaker U1 product images in `snapsure/web/assets` and `.github/assets` are © Snapmaker and used with permission.

SnapSure is an independent project. It is not made, affiliated with or endorsed by Snapmaker.

<br>

## License

SnapSure is open source. The software is licensed under [AGPL-3.0](LICENSE) and the DockSense hardware under [CERN-OHL-S-2.0](hardware/docksense/LICENSE). Snapmaker's name, logo and product images are used with permission and are not covered. See [NOTICE](NOTICE.md).

Found a security problem? Please report it privately, as described in the [security policy](SECURITY.md).

<br>

<p align="center">
  <sub>© 2026 Kishan Pratap Singh. Designed by <b>Next Design</b>.</sub>
</p>
