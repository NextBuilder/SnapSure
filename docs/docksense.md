# DockSense

DockSense is an optional add-on board that gives SnapSure an independent view of the docks, measured directly at each dock rather than reported by the printer.

## Why

SnapSure's main signal comes from the U1's own detectors, which Klipper reports every 250 ms. That is enough to see a trend over many swaps, but not to see a single swap in detail. U1 toolheads are held magnetically, so a Hall-effect sensor at each dock can measure the field of the docked toolhead directly:

- **Seating depth**: the field strength shows how fully a toolhead sits on its dock, not just whether it is there.
- **Millisecond timing** of every park and pick.
- **A second opinion**: if the printer and DockSense disagree, something is wrong with a sensor or a toolhead.

## Planned design

| Part | Choice |
|---|---|
| Controller | Waveshare ESP32-S3-Zero |
| Sensors | 4 × analog ratiometric Hall sensor (TI DRV5055 family), one per dock |
| Sensor boards | Small boards clipped to each dock bracket, joined by JST-SH cables |
| Link to SnapSure | Wi-Fi, streaming readings to SnapSure Core |
| Power | USB-C |
| Enclosure | 3D-printed clips and housing, glue-free |
| PCB | 2-layer, KiCad, manufacturer-neutral fabrication files |

## Open questions that need a U1

- Where the toolhead magnets sit relative to the dock bracket, and the field strength there.
- Clearances around the docks for sensor boards and cables.
- How large the field change is between a fully seated and a partly seated toolhead.

DockSense is in design. The PCB and enclosure will be published in `hardware/docksense/` once the sensor placement has been measured on a real U1.
