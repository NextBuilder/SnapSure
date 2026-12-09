# How SnapSure works

This page explains the core logic, where every parameter comes from, and where the model's limits are.

## 1. What the U1 already reports

Snapmaker's U1 firmware is an extended Klipper. Each toolhead object (`extruder`, `extruder1`, `extruder2`, `extruder3`) is bound to a park detector and exposes these fields through Moonraker (see `get_status` in [`klippy/kinematics/extruder.py`](https://github.com/Snapmaker/u1-klipper/blob/main/klippy/kinematics/extruder.py)):

| Field | Meaning |
|---|---|
| `state` | `PARKED` (on its dock), `ACTIVATE` (latched on the carriage) or `UNKNOWN` |
| `park_pin`, `active_pin`, `grab_valid_pin` | The three detector signals behind `state` |
| `switch_count`, `retry_count`, `error_count` | Lifetime counters kept by the firmware's `ExtruderSwitchRecorder` |
| `last_maintenance_count` | `switch_count` at the last maintenance reset |

SnapSure also subscribes to `toolhead.extruder` (the active toolhead), `print_stats` and `exception_manager.exceptions`.

The firmware already retries a failed swap up to `retry_switch_limit` (3) times before pausing, and recommends maintenance after `individual_maintenance_threshold` (25,100) swaps per toolhead. SnapSure builds on those signals rather than replacing them.

## 2. Turning status updates into events

[`tracker.py`](../snapsure/tracker.py) keeps the merged printer status and watches for the **steady state**: one toolhead `ACTIVATE` (the one named by `toolhead.extruder`) and every other toolhead `PARKED`. While printing, "all toolheads parked" is treated as mid-swap, not steady.

Leaving the steady state opens a transition. While it is open the tracker records, per toolhead:

- **Settle time**: total time spent in `UNKNOWN`. This is the time between a toolhead touching its dock or the carriage and the detectors agreeing it is seated. It is SnapSure's main latch signal.
- **Grip pattern** while `UNKNOWN`, using the same rules as the firmware's `analyze_switch_extruder_error`:
  - `park=0, active=0, grab=1`: pogo pins not connected
  - `park=0, active=0, grab=0`: toolhead detached
- **Collisions**: more than one toolhead `ACTIVATE` at the same moment.

When the steady state returns, the transition closes as one of:

| Event | Rule |
|---|---|
| **Swap** | The active toolhead changed, a switch counter increased, or retries happened |
| **Glitch** | None of the above: the toolhead lost contact for a moment and came back |
| **Fault** | Raised when a transition lasts more than 20 s or the print pauses, and for every new entry in `exception_manager` |

A swap that closes after a fault is recorded as a recovery.

## 3. The health score

[`health.py`](../snapsure/health.py) keeps a model per toolhead. The score starts at 100 and loses points in five areas:

| Area | Signal | Points lost | Cap |
|---|---|---|---|
| Latch | Median of the last 40 settle times vs this toolhead's baseline | 40 × drift (drift 0.25 = 25% slower) | 25 |
| Retries | Retries per 1,000 swaps over the last 500 swaps | 4 × rate | 40 |
| Failed swaps | Errors per 1,000 swaps over the last 500 swaps | 15 × rate | 30 |
| Contact | Glitches per printing hour over the last 10 printing hours | 10 × rate | 35 |
| Wear | Swaps since maintenance ÷ 25,100 | 50 × (wear − 0.7), from 70% wear | 15 |

- **Baseline**: the median settle time of the first 25 swaps SnapSure sees on that toolhead (minimum 0.1 s). It is saved, so it survives restarts.
- **Small samples**: retry and error rates are blended with the firmware's lifetime ratio, weighted as 300 swaps, so one early retry can't crash a score.
- **Grades**: Healthy ≥ 85, Watch ≥ 65, Service < 65. Grade changes use a 3-point hysteresis so a score hovering on a line doesn't flicker.

The weights are a first calibration against the digital twin and will be tuned on real U1 data.

## 4. Forecast

For each toolhead SnapSure takes the smaller of:

- **Trend**: a linear fit of the last 120 scores. If it falls faster than 0.01 points per swap, the swaps left until the score reaches 65.
- **Maintenance**: swaps left until Snapmaker's 25,100-swap interval.

Swaps are converted to printing hours using the machine's observed swap rate and this toolhead's share of swaps.

## 5. Diagnosis

[`diagnose.py`](../snapsure/diagnose.py) maps signals to causes. Each finding carries the evidence, step-by-step fixes and the matching Snapmaker Wiki guide.

| Finding | Trigger | Severity |
|---|---|---|
| Toolhead not seated | Toolhead currently detached | Critical |
| Pogo-pin contact unreliable | ≥ 0.5 contact drops per printing hour, or a pogo-pin exception | Warning, critical at ≥ 3 per hour |
| Latch getting weaker | Latch time ≥ 35% above baseline | Warning, critical at ≥ 100% |
| Swaps need retries | ≥ 2 retries per 1,000 swaps on one toolhead | Warning |
| Machine-wide alignment | ≥ 2 retries per 1,000 swaps on three or more toolheads | Warning |
| Carriage touching another toolhead | Two toolheads `ACTIVATE` during one swap | Warning |
| Maintenance due soon | ≥ 85% of the maintenance interval | Info |

## 6. Guided recovery

When the print is paused after a fault, the app shows a live checklist: at most one toolhead on the carriage, and every other toolhead `PARKED`. *Resume safely* stays disabled until every check passes. It sends `SNAPSURE_SAFE_RESUME`, which repeats the same checks inside Klipper before calling `RESUME`, so the printer refuses an unsafe resume even if the app is out of date.

## 7. Print check

[`preflight.py`](../snapsure/preflight.py) reads a G-code file line by line, so even a 100 MB file never sits in memory. It counts every `T0`–`T3` (and `ACTIVATE_EXTRUDER`) that changes the active toolhead, ignores comments, and picks up the slicer's estimated print time.

For each toolhead it knows two numbers:

- **Picks**: how often the print attaches it.
- **Uses**: picks plus parks, which is how often it takes part in a swap.

It compares them with the toolhead's forecast, in matching units. A trend forecast counts uses; the maintenance interval counts picks, like the firmware does.

| Status | When |
|---|---|
| Service first | The toolhead is graded Service now |
| May not finish | The print needs more swaps than the forecast has left |
| Tight | Graded Watch, or the print uses more than two thirds of what's left |
| Ready | Plenty of margin |
| Not used | The print never picks it |

The worst status decides the verdict: *Ready to print*, *Should finish* or *Service first*. When the U1 starts a print, SnapSure downloads the file from Moonraker and runs the check on its own. In the app, a file you choose is read on your device and only the counts are sent.

## 8. Maintenance that proves itself

When you log a repair, the measurements taken before it no longer describe the toolhead, so SnapSure starts fresh for that symptom:

| You logged | SnapSure resets |
|---|---|
| Cleaned and greased the latch | Recent latch times, the retry window and the trend |
| Cleaned the contacts | Contact drops and the trend |
| Full service | All of the above, and this toolhead's wear |
| Reseated | Nothing; it only records the event |

The learned baseline and the firmware's lifetime counters are kept. Over the next 25 swaps involving that toolhead, SnapSure checks the result: *Fixed* if the score is back to Healthy, *Still below healthy* if not. The U1's own `RESET_EXTRUDER_MAINTENANCE_COUNT` always resets all four toolheads, so a full service on one toolhead is tracked by SnapSure itself.

## 9. Alerts

Alerts go to [ntfy](https://ntfy.sh), a free push service with apps for iPhone and Android, or to your own ntfy server. There are four kinds, and each can be turned off:

- a toolhead drops to Watch or Service;
- a print pauses or resumes;
- the check at print start finds a risk;
- a fix is confirmed, or didn't work.

The same alert isn't repeated within 15 minutes.

## 10. Limits

- **Timing resolution.** Klipper sends subscribed status updates every 250 ms (`SUBSCRIPTION_REFRESH_TIME` in `webhooks.py`), so a single settle time is coarse. SnapSure relies on medians over many swaps, which is why drift only shows after a few dozen swaps.
- **Not yet validated on a U1.** The detector field names and their meanings come from Snapmaker's published firmware source. Exact settle times, healthy retry rates and pin timing on real hardware still need to be measured, and the weights tuned.
- **Counter attribution.** SnapSure attributes a retry or error to the toolhead whose counter changed. It assumes the firmware increments the counter of the toolhead being picked.
- **No motion control.** SnapSure never moves the printer. Recovery is gated by checks; the firmware does the resume.
