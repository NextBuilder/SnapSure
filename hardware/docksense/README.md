<p align="center">
  <img src="images/boards.png" alt="DockSense Hub and Sensor boards, top and bottom, in matte black" width="100%">
</p>

<h1 align="center">DockSense</h1>

<p align="center">
  <b>Every dock. Every swap. Measured.</b><br>
  Dock sensing for the Snapmaker U1, built for SnapSure.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/revision-A-0E1525" alt="Revision A">
  <img src="https://img.shields.io/badge/KiCad-10-314CB0" alt="KiCad 10">
  <img src="https://img.shields.io/badge/layers-2-5E6672" alt="2 layers">
  <img src="https://img.shields.io/badge/status-ready%20to%20order-1F6FFF" alt="Ready to order">
  <img src="https://img.shields.io/badge/license-CERN--OHL--S--2.0-5E6672" alt="License: CERN-OHL-S-2.0">
</p>

<p align="center">
  <a href="#overview">Overview</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#the-boards">The boards</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#wiring">Wiring</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#firmware">Firmware</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#ordering">Ordering</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#files">Files</a>&nbsp;&nbsp;·&nbsp;&nbsp;<a href="#status">Status</a>
</p>

<br>

## Overview

The Snapmaker U1 knows whether a toolhead is on its dock. DockSense knows how well it got there.

DockSense is SnapSure's own hardware. A small Sensor sits beside each of the U1's four docks and reads the toolhead's magnet directly, while a Hub gathers every reading and sends it to [SnapSure](../../README.md) over Wi-Fi. Nothing on the printer is modified.

<table>
  <tr>
    <td width="33%" valign="top"><b>Seating depth</b><br>How fully every toolhead sits on its dock. Not only whether it is there.</td>
    <td width="33%" valign="top"><b>Millisecond timing</b><br>Every park and every pick, timed at the dock itself, where the printer only checks every 250 ms.</td>
    <td width="33%" valign="top"><b>A second opinion</b><br>When the printer and DockSense disagree, you know a sensor or a toolhead needs a look.</td>
  </tr>
</table>

<img src="images/family.png" alt="One DockSense Hub and four DockSense Sensors" width="100%">

<p align="center"><b>One Hub. Four Sensors. One bus.</b></p>

<br>

## The boards

### DockSense Hub

<img src="images/hub-hero.png" alt="DockSense Hub, front three-quarter view" width="100%">

The Hub is the brain. A Waveshare ESP32-S3-Tiny reads all four sensors and sends their readings to SnapSure Core over Wi-Fi.

| | |
|---|---|
| **Size** | 32.5 × 36.5 mm, 2 M2 mounting holes |
| **Controller** | Waveshare ESP32-S3-Tiny (Wi-Fi and Bluetooth LE) |
| **Power** | 5 V over USB-C |
| **Protection** | 750 mA resettable fuse, B5819W reverse-current diode, SMF5.0A TVS on 5 V |
| **Sensor bus** | 2 × Qwiic (JST-SH 4-pin), 2.2 kΩ I²C pull-ups, TPD4E05U06 ESD protection |
| **I²C pins** | SDA on GPIO 8, SCL on GPIO 9 |

<img src="images/hub-top-bottom.png" alt="DockSense Hub, top and bottom" width="100%">

### DockSense Sensor

<img src="images/sensor-hero.png" alt="DockSense Sensor, front three-quarter view" width="100%">

Each Sensor carries a TI TMAG5273 3D Hall-effect sensor and mounts beside one dock. Qwiic ports at both ends, marked **IN** and **OUT**, let the sensors chain from one to the next.

| | |
|---|---|
| **Size** | 12 × 22 mm, 2 M2 mounting holes |
| **Sensor** | TI TMAG5273, 3-axis linear Hall-effect, ±133 / ±266 mT range |
| **Supply** | 3.3 V from the Qwiic bus, 100 nF decoupling |
| **Connectors** | 2 × Qwiic (JST-SH 4-pin), IN and OUT |

<img src="images/sensor-top-bottom.png" alt="DockSense Sensor, top and bottom" width="100%">

### One board, four versions

The TMAG5273 comes in four versions, each with its own factory I²C address. Fitting a different version on each Sensor puts all four on one bus with no address setup in firmware. The board is the same for all four. Only the chip changes.

| Board | Dock | Chip | LCSC | I²C address |
|---|---|---|---|---|
| **T1** | Toolhead 1 | TMAG5273**A2**QDBVR | C3715882 | `0x35` |
| **T2** | Toolhead 2 | TMAG5273**B2**QDBVR | C41935525 | `0x22` |
| **T3** | Toolhead 3 | TMAG5273**C2**QDBVR | C41678904 | `0x78` |
| **T4** | Toolhead 4 | TMAG5273**D2**QDBVR | C41889901 | `0x44` |

Each Sensor has a **T1 | T2 | T3 | T4** box on its silkscreen. Mark the one it was built as.

<br>

## Wiring

```
                 ┌──────────── Qwiic 1 ──► T1 ──► T2
 USB-C 5 V ──► Hub
                 └──────────── Qwiic 2 ──► T3 ──► T4
```

All four Sensors share one I²C bus, so any order works. Plug a cable into a Sensor's **IN** port and continue from its **OUT** port. Both Qwiic ports on the Hub carry the same bus.

| Pin | Qwiic signal |
|---|---|
| 1 | GND |
| 2 | 3.3 V |
| 3 | SDA |
| 4 | SCL |

<br>

## Firmware

The Hub's firmware is in [`firmware`](firmware). It is a [PlatformIO](https://platformio.org) project for the ESP32-S3-Tiny, written with the Arduino framework.

**What it does**

- Reads all four TMAG5273 sensors over I²C at 400 kHz in a tight loop, and reports its read rate to SnapSure.
- Turns each dock's field into **park** and **pick** events. A park is timed from the moment a toolhead's magnet arrives until the field holds steady within 2% for 20 ms. A pick is timed from the moment the field starts to drop until the dock is empty.
- Streams those events, and a snapshot of every dock 10 times a second, to SnapSure over a WebSocket.
- Joins your Wi-Fi through a setup page, appears on the network as `docksense.local`, and updates over the air.

**Flash it for the first time**

The ESP32-S3-Tiny has no USB port of its own on the Hub, so flash it once with Waveshare's USB adapter board and FPC cable (sold together as the ESP32-S3-Tiny-Kit), before or after soldering it on:

```bash
cd hardware/docksense/firmware
pio run -e docksense-hub -t upload
```

**Connect it**

1. Power the Hub from USB-C. It opens a Wi-Fi network called **DockSense-Setup**.
2. Join it from your phone, pick your home Wi-Fi and enter its password.
3. In SnapSure, open **Settings** and type `docksense.local` as the DockSense Hub address. You can also start SnapSure with `snapsure run --docksense docksense.local`.

Later updates go over Wi-Fi: `pio run -e docksense-hub-ota -t upload`.

**What it sends**

Every message is one JSON object over `ws://docksense.local/ws`:

| Message | When | Fields |
|---|---|---|
| `hello` | On connect | `device`, `firmware`, `docks`, `rate_hz` |
| `sample` | 10 times a second | `docks`: `dock`, `ok`, `b` (mT), `x`, `y`, `z`, `state` |
| `event` | Every park and pick | `dock`, `kind` (`park` or `pick`), `ms`, and `b` (mT) for a park |

SnapSure learns each dock's full-seating field over its first parks, then shows every later park as a percentage of it.

<br>

## Ordering

Each board has a ready-to-upload `production` folder. The files are manufacturer-neutral and work with JLCPCB, PCBWay and other fabs.

| File | Use |
|---|---|
| `*-Gerbers.zip` | Gerber and drill files for the bare board |
| `BOM-*.csv` | Bill of materials with LCSC part numbers |
| `CPL-*.csv` | Component placement for SMT assembly |
| `*-Schematic.pdf` | The schematic, for review |

**Fabrication settings**

| Setting | Value |
|---|---|
| Layers | 2 |
| Thickness | 1.6 mm |
| Solder mask | Matte black |
| Silkscreen | White |
| Surface finish | Lead-free HASL or ENIG |

**For one complete set**, order:

- **1 × Hub**, assembled from `BOM-DockSense-Hub.csv`.
- **4 × Sensor**, one assembled from each of `BOM-DockSense-Sensor-T1.csv` to `T4.csv`. All four use the same Gerbers and placement file.
- **1 × Waveshare ESP32-S3-Tiny.** It is not in the Hub BOM. Solder it onto the Hub's castellated pads after assembly.
- **4 × Qwiic cables**, JST-SH 4-pin, 1.0 mm pitch, in the lengths your dock layout needs.

> [!IMPORTANT]
> Use non-magnetic screws for the Sensors: brass, nylon or A2 stainless M2. Steel screws sit right next to the Hall sensor and bend the very field it measures.

<br>

## Files

```
hardware/docksense
├── hub
│   ├── DockSense Hub.kicad_pro     KiCad project
│   ├── DockSense Hub.kicad_sch     Schematic
│   ├── DockSense Hub.kicad_pcb     Board layout
│   ├── libraries                   Project symbols, footprints and 3D models
│   └── production                  Gerbers, BOM, placement, schematic PDF
├── sensor
│   ├── DockSense Sensor.kicad_pro
│   ├── DockSense Sensor.kicad_sch
│   ├── DockSense Sensor.kicad_pcb
│   └── production                  Gerbers, BOMs for T1–T4, placement, schematic PDF
├── firmware                        Hub firmware, PlatformIO project
└── images                          Renders used in this README
```

**Opening the design**

Open either `.kicad_pro` file in **KiCad 10**. The Hub's custom parts live in its `libraries` folder and are referenced relative to the project, so it opens with no extra setup. The Sensor uses only KiCad's standard libraries.

Both boards pass KiCad's electrical rules check and design rules check with 0 errors and 0 unconnected items.

<br>

## Status

DockSense is at **Revision A**. The design is complete and ready to order. Next:

- [x] Schematic, layout and silkscreen for the Hub and Sensor
- [x] Manufacturing files for the Hub and all four Sensor versions
- [x] Firmware for the Hub, streaming readings to SnapSure Core
- [x] DockSense in the SnapSure app and the digital twin
- [ ] Build the first set and bring it up
- [ ] Measure sensor placement and field strength on a real U1
- [ ] 3D-printed brackets that clip each Sensor to its dock

The background and the open questions are in the [DockSense design notes](../../docs/docksense.md).

<br>

## License

DockSense is open hardware. The board designs are licensed under [CERN-OHL-S-2.0](LICENSE): you may build, change and sell them, as long as you share your changed design under the same licence. The Hub firmware is licensed under [AGPL-3.0](../../LICENSE), like the rest of SnapSure. The Snapmaker logo and the SnapSure, DockSense and Next Design marks are not covered. See [NOTICE](../../NOTICE.md).

<br>

<p align="center">
  <sub>© 2026 Kishan Pratap Singh. Designed by <b>Next Design</b>.</sub>
</p>
