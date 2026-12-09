# U1 digital twin

The digital twin is a simulated U1 that speaks Moonraker's websocket API. SnapSure connects to it exactly as it connects to a real printer, so the whole system can be developed and tested without hardware.

```bash
snapsure twin --scenario story --speed 50
snapsure run --printer 127.0.0.1:7125
```

## What it simulates

- Four toolheads with the same status fields the U1 firmware exposes: `state`, `park_pin`, `active_pin`, `grab_valid_pin`, `switch_count`, `retry_count`, `error_count`, `last_maintenance_count`, `temperature`, `target`.
- `toolhead.extruder`, `print_stats` and `exception_manager`.
- Every swap as a sequence of state changes: the old toolhead travels to its dock and seats, the new toolhead is picked and seats on the carriage.
- Firmware-style retries, contact drops while printing, and a failed swap that pauses the print and waits for `RESUME`.
- `printer.gcode.script` for `SNAPSURE_SAFE_RESUME`, `RESUME` and `RESET_EXTRUDER_MAINTENANCE_COUNT`.
- The G-code of the print it is running, through `server.files.list` and `/server/files/gcodes/<name>`, so the print check works end to end. The file is generated from the twin's own swap sequence, so its tool changes match the print exactly.
- `/printer/info`, so *Find my U1* can find it on the network.

The `--speed` option compresses time: the twin's clock (`eventtime`) advances in printer seconds while it sends updates faster.

## Scenarios

| Scenario | Swaps | What happens |
|---|---|---|
| `healthy` | 1,200 | Four healthy toolheads with rare random retries. SnapSure should stay quiet. |
| `story` | 2,400 (about 13 printing hours) | T1 stays healthy. T2's latch slowly weakens until it fails to latch and the print pauses. T3 starts losing pogo-pin contact. T4 approaches Snapmaker's maintenance interval. |

The recorded demo continues the `story` after the print: the repairs are logged (T2's latch, T3's contacts, a full service on T4), the twin's toolheads are repaired to match, and a 480-swap follow-up print shows each fix being confirmed.

In the `story` scenario SnapSure marks T2 as *needs watching* more than 5 hours before the failure and *needs service* about an hour before it. The tests in [`tests/test_story.py`](../tests/test_story.py) check this on every run.

## Honesty note

The twin's timings (travel about 1 s, seating about 0.33 s) and failure curves are assumptions, chosen to match the U1's advertised 5-second swap. They are not measurements. The first job on a real U1 is to record real swaps and replace these numbers with measured ones.
