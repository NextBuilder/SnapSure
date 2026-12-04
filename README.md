<div align="center">

# SnapSure

[![Tests](https://github.com/NextBuilder/SnapSure/actions/workflows/tests.yml/badge.svg)](https://github.com/NextBuilder/SnapSure/actions/workflows/tests.yml)

**Tool-change health for the Snapmaker U1.**
SnapSure watches every tool change, tells you which toolhead is starting to fail, and helps you recover a paused print safely.

[Live demo](https://nextbuilder.github.io/SnapSure/) · [How it works](docs/how-it-works.md) · [Digital twin](docs/digital-twin.md) · [DockSense hardware](docs/docksense.md)

</div>

---

## Why

The U1's four toolheads are its superpower, and a single bad swap can end a 20-hour print. U1 owners regularly report toolheads that don't latch, toolheads dropped mid-print, and layer shifts after a clunky change. The U1 already detects a failed swap and retries it, but it can't tell you that a toolhead is *getting worse*, why, or what to fix.

SnapSure turns the signals the U1 already reports into a health score for each toolhead, a forecast, and a plain-language fix.

| | Stock U1 | With SnapSure |
|---|---|---|
| Failed swap | Retries, then pauses | Same, plus the cause and the fix |
| Slowly weakening latch | Not visible | Flagged hours before it fails |
| Pogo-pin contact drops | Not visible | Counted per printing hour |
| Maintenance | One counter | Per-toolhead forecast in printing hours |
| Resuming after a pause | Manual | Live check that every toolhead is seated |

## What it does

- **Health score per toolhead (0–100)** from latch time, retries, failed swaps, contact drops and wear.
- **Forecast** of when each toolhead will need service, in printing hours.
- **Diagnosis** that names the likely cause and links the matching Snapmaker Wiki guide.
- **Guided recovery**: when a print pauses on a failed swap, SnapSure shows which toolhead is not seated and only enables *Resume safely* when all four are.
- **Works without flashing anything**: SnapSure reads the U1's standard Moonraker API.

## How it works

```mermaid
flowchart LR
  U1["Snapmaker U1<br/>Klipper + Moonraker"] -- "status updates<br/>(dock pins, swap counters)" --> Core
  subgraph Core["SnapSure Core"]
    T[Tracker] --> H[Health model] --> D[Diagnosis]
  end
  Core -- "live state" --> App["SnapSure App<br/>(phone or desktop)"]
  App -- "Resume safely" --> Core -- "SNAPSURE_SAFE_RESUME" --> U1
  DS["DockSense<br/>(optional hardware)"] -. "independent dock check" .-> Core
```

Each U1 toolhead reports its dock state (`PARKED`, `ACTIVATE`, `UNKNOWN`), three detector pins and lifetime swap, retry and error counters. SnapSure measures how long each toolhead takes to seat during every swap, learns that toolhead's own baseline, and watches for drift, retries and contact drops. The full model, its parameters and their sources are in [docs/how-it-works.md](docs/how-it-works.md).

## Quick start

Requires Python 3.10 or newer.

```bash
git clone https://github.com/NextBuilder/SnapSure.git
cd SnapSure
pip install .
```

**Try it without a printer** using the U1 digital twin:

```bash
snapsure twin --speed 50
snapsure run --printer 127.0.0.1:7125
```

Open http://localhost:7130 and watch a 13-hour four-colour print play out.

**Connect your U1** (on the same network):

```bash
snapsure run --printer <U1-IP-address>
```

Open `http://<this-computer>:7130` on any phone or computer on your network. SnapSure keeps its learned baselines in `~/.snapsure/state.json`.

### Optional: recovery macros

[`klipper/snapsure.cfg`](klipper/snapsure.cfg) adds `SNAPSURE_CHECK` and `SNAPSURE_SAFE_RESUME`. Installing them needs access to the U1's Klipper config (for example through community extended firmware). Without them SnapSure still monitors and diagnoses; only the *Resume safely* button needs the macro.

> [!WARNING]
> SnapSure is unofficial and not affiliated with Snapmaker. The macros are experimental and have not yet been validated on U1 hardware. Changing printer configuration may void your warranty.

## Project status

| Part | Status |
|---|---|
| Core (tracker, health model, diagnosis, API) | Working, tested against the digital twin |
| App (live and demo modes, phone and desktop) | Working |
| Digital twin (simulated U1 Moonraker) | Working |
| Recovery macros | Written, needs U1 validation |
| Validation on a real U1 | Planned: SnapSure is entered in the Snapmaker U1 Innovation Fund hardware sponsorship track |
| DockSense hardware | In design |

## Project layout

```
snapsure/            Python package
  tracker.py         turns Moonraker status updates into swaps, glitches and faults
  health.py          per-toolhead score, drift and forecast
  diagnose.py        causes, fixes and Snapmaker Wiki links
  engine.py          ties it together and builds the app state
  moonraker.py       Moonraker websocket client
  server.py          HTTP and websocket API that serves the app
  twin.py            U1 digital twin simulator and failure scenarios
  twin_server.py     the twin as a fake Moonraker server
  web/               the SnapSure App (assets/ holds Snapmaker's product images)
klipper/             optional U1 macros
docs/                how it works, digital twin, DockSense
tests/               unit, scenario and end-to-end tests
```

## Development

```bash
pip install -e ".[dev]"
pytest
snapsure record          # re-record the demo from the twin
```

## Credits

SnapSure reads data exposed by Snapmaker's open-source U1 firmware ([u1-klipper](https://github.com/Snapmaker/u1-klipper), [u1-moonraker](https://github.com/Snapmaker/u1-moonraker)). Fixes link to the [Snapmaker Wiki](https://wiki.snapmaker.com/en/snapmaker_u1). Built with [aiohttp](https://github.com/aio-libs/aiohttp). Snapmaker U1 product images in `snapsure/web/assets` are © Snapmaker and used with permission; they are not covered by this project's MIT license.

## License

[MIT](LICENSE) © 2026 Kishan Pratap Singh

<div align="center">
<sub>Designed by <b>Next Design</b></sub>
</div>
