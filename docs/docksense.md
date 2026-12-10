# DockSense

DockSense is an optional add-on board set that gives SnapSure an independent view of the docks, measured directly at each dock rather than reported by the printer.

The boards, manufacturing files and renders are in [`hardware/docksense`](../hardware/docksense/README.md).

## Why

SnapSure's main signal comes from the U1's own detectors, which Klipper reports every 250 ms. That is enough to see a trend over many swaps, but not to see a single swap in detail. U1 toolheads are held magnetically, so a Hall-effect sensor at each dock can measure the field of the docked toolhead directly:

- **Seating depth**: the field strength shows how fully a toolhead sits on its dock, not just whether it is there.
- **Millisecond timing** of every park and pick.
- **A second opinion**: if the printer and DockSense disagree, something is wrong with a sensor or a toolhead.

## Design

| Part | Choice |
|---|---|
| Controller | DockSense Hub with a Waveshare ESP32-S3-Tiny |
| Sensors | 4 × DockSense Sensor, each with a TI TMAG5273 3-axis Hall sensor, one per dock |
| Bus | One I²C bus over Qwiic (JST-SH) cables; each Sensor uses a TMAG5273 version with its own address |
| Link to SnapSure | Wi-Fi, streaming readings to SnapSure Core |
| Power | 5 V over USB-C, with a fuse, reverse-current diode and TVS |
| PCB | 2-layer, matte black, KiCad 10, manufacturer-neutral fabrication files |

A 3-axis sensor was chosen over a single-axis analog one because it reads the field's direction as well as its strength, so a toolhead that sits tilted on its dock looks different from one that sits shallow.

## How SnapSure uses it

The Hub reports a **park** event each time a toolhead settles on its dock, with how long it took and the field it settled at, and a **pick** event each time one leaves. SnapSure:

- learns each dock's full-seating field as the median of its first 5 to 20 parks, and shows every later park as a percentage of it;
- marks a dock **Watch** below 95% seated, or when parks take more than 1.5 times their early baseline, and **Service** below 88%, or after 3 shallow parks in a row;
- adds a fix for a shallow or slow dock, sends a phone alert the first time a toolhead sits shallow, and notes when it seats fully again;
- keeps each dock's baseline across restarts.

The digital twin plays a Hub on `ws://127.0.0.1:7140/ws`. In its story, T2 sinks gradually to about 85% seated as its latch weakens, and seats fully again after the fix.

## Open questions that need a U1

- Where the toolhead magnets sit relative to the dock bracket, and the field strength there.
- Clearances around the docks for the Sensor boards and cables.
- How large the field change is between a fully seated and a partly seated toolhead.

These set the Sensor bracket design, and confirm or tune the thresholds in the firmware and in SnapSure. They are next on the [DockSense roadmap](../hardware/docksense/README.md#status).
