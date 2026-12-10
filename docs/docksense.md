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

## Open questions that need a U1

- Where the toolhead magnets sit relative to the dock bracket, and the field strength there.
- Clearances around the docks for the Sensor boards and cables.
- How large the field change is between a fully seated and a partly seated toolhead.

These set the Sensor bracket design and the thresholds in the firmware. They are next on the [DockSense roadmap](../hardware/docksense/README.md#status).
